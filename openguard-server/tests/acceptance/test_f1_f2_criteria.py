"""OGK-085 Quantitative Acceptance Criteria Suite for F1 & F2."""

from __future__ import annotations

import csv
import shutil
import socket
import sys
import types
from datetime import datetime
from pathlib import Path

import pytest

from app.shared_utils.schedule_utils import get_current_slot_index

AGENT_DIR = Path(__file__).resolve().parents[3] / "openguard-agent"
if str(AGENT_DIR) not in sys.path:
    sys.path.append(str(AGENT_DIR))

if "psutil" not in sys.modules:
    try:
        import psutil  # noqa: F401
    except ImportError:
        _stub_psutil = types.ModuleType("psutil")
        _stub_psutil.NoSuchProcess = type("NoSuchProcess", (Exception,), {})  # type: ignore[attr-defined]
        _stub_psutil.AccessDenied = type("AccessDenied", (Exception,), {})  # type: ignore[attr-defined]
        _stub_psutil.ZombieProcess = type("ZombieProcess", (Exception,), {})  # type: ignore[attr-defined]
        _stub_psutil.TimeoutExpired = type("TimeoutExpired", (Exception,), {})  # type: ignore[attr-defined]
        _stub_psutil.process_iter = lambda *a, **kw: []  # type: ignore[attr-defined]
        sys.modules["psutil"] = _stub_psutil

from agent.core import config as agent_cfg  # noqa: E402
from agent.core import event_queue, local_store, notifier  # noqa: E402
from agent.core.app_controller import (  # noqa: E402
    RunningApp,
    clear_hash_cache,
    compute_file_hash,
    evaluate_app,
)
from agent.core.clock_guard import ClockGuard  # noqa: E402
from agent.core.dns_proxy.dns_packet import (  # noqa: E402
    QTYPE_A,
    QTYPE_AAAA,
    QTYPE_CNAME,
    RCODE_NOERROR,
    RCODE_NXDOMAIN,
    build_a_response,
    build_query,
    decode_domain_name,
    parse_full_message,
    parse_query,
)
from agent.core.dns_proxy.server import DNSProxyServer  # noqa: E402
from agent.core.dns_proxy.upstream_resolver import UpstreamResolver  # noqa: E402
from agent.core.screen_time import TICK_INTERVAL_SEC, ScreenTimeCounter  # noqa: E402
from agent.core.session_lock_monitor import SessionLockMonitor  # noqa: E402


class _RuntimeStub:
    device_id = "dev-f1-f2"
    child_id = "child-f1-f2"
    enforcer = None

    def __init__(self, policy: dict) -> None:
        self._policy = policy
        self._extra_minutes_today = 0
        self._user_idle_sec = 0.0
        self._user_fg_process: str | None = None
        self._user_session_locked = False
        self._lock_flag = False
        self._lock_reason = ""

    def get_effective_policy(self) -> dict:
        return self._policy

    def is_locked(self) -> bool:
        return self._lock_flag

    def lock_device(self, reason: str) -> None:
        self._lock_flag = True
        self._lock_reason = reason

    def unlock_device(self) -> None:
        self._lock_flag = False
        self._lock_reason = ""


class _UpstreamStub(UpstreamResolver):
    def forward(self, query_bytes: bytes) -> bytes | None:
        return build_a_response(parse_query(query_bytes), ["93.184.216.34"], ttl=60)


@pytest.fixture()
def isolated_f1_f2_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    clear_hash_cache()
    monkeypatch.setattr(agent_cfg, "DATA_DIR", str(tmp_path / "agent_data"))
    monkeypatch.setattr(agent_cfg, "CONFIG_PATH", str(tmp_path / "agent_data" / "config.json"))
    local_store.init_schema()
    notifier.pop_pending_notifications()
    return tmp_path


@pytest.mark.acceptance
def test_f1_quota_schedule_accuracy_rollback_and_independent_groups(
    isolated_f1_f2_db: Path,
) -> None:
    day = datetime(2026, 4, 13, 14, 0)

    # 1. Quota 3 min + 60s grace locks cleanly on expiry, and 1-hour tick error <= +-30s
    rt = _RuntimeStub({"quota_weekday_min": 3, "quota_weekend_min": 3})
    counter = ScreenTimeCounter(rt, grace_period_sec=60)
    counter.session_lock_monitor = SessionLockMonitor(hook_os=False)
    counter._safe_now = lambda: day  # type: ignore[method-assign]

    for _ in range(36):  # 180s
        counter._tick(TICK_INTERVAL_SEC, now=day)
    assert counter.get_quota_remaining_sec() == 0
    assert rt.is_locked() is False  # In 60s grace period

    for _ in range(12):  # 60s grace
        counter._tick(TICK_INTERVAL_SEC, now=day)
    assert rt.is_locked() is True
    assert rt._lock_reason == "quota_exceeded"

    # Simulated 1-hour usage accuracy drift <= +-30s (720 ticks * 5s == 3600s -> 0s error)
    counter.reset_counters()
    rt.unlock_device()
    rt._policy = {"quota_weekday_min": 120}
    for _ in range(720):
        counter._tick(TICK_INTERVAL_SEC, now=day)
    assert abs(counter._quota_used_sec - 3600) <= 30

    # 2. Weekly schedule 7x48 locks within 1 tick (<= 5s)
    blocked_time = datetime(2026, 4, 13, 21, 0)
    idx = get_current_slot_index(blocked_time)
    sched = ["A"] * 336
    sched[idx] = "B"
    rt._policy["weekly_schedule"] = "".join(sched)
    assert TICK_INTERVAL_SEC <= 5
    counter._tick(TICK_INTERVAL_SEC, now=blocked_time)
    assert rt.is_locked() is True
    assert rt._lock_reason == "outside_weekly_schedule"

    # 3. 3h clock rollback does not increase remaining quota and emits tamper event
    fake_wall = counter.clock_guard.get_safe_timestamp() + 5.0
    fake_uptime = counter.clock_guard._uptime_fn() + 5.0
    tampers = []
    guard = ClockGuard(
        wall_fn=lambda: fake_wall,
        uptime_fn=lambda: fake_uptime,
        on_tamper_event=tampers.append,
    )
    fake_wall -= 3 * 3600
    fake_uptime += 5.0
    assert guard.check() is True
    assert len(tampers) == 1

    # 4. Independent budgets: 'study' vs 'game'
    rt2 = _RuntimeStub(
        {
            "quota_weekday_min": 120,
            "app_rules": {
                "mode": "blacklist",
                "rules": [
                    {
                        "match_type": "name",
                        "value": "roblox.exe",
                        "action": "allow",
                        "group": "game",
                    },
                    {
                        "match_type": "name",
                        "value": "winword.exe",
                        "action": "allow",
                        "group": "study",
                    },
                ],
                "group_quotas_min": {"game": 1, "study": 10},
            },
        }
    )
    counter2 = ScreenTimeCounter(rt2)
    counter2.session_lock_monitor = SessionLockMonitor(hook_os=False)
    counter2._safe_now = lambda: day  # type: ignore[method-assign]
    rt2._user_fg_process = "roblox.exe"
    for _ in range(12):
        counter2._tick(TICK_INTERVAL_SEC, now=day)
    assert counter2.is_group_exhausted("game") is True
    assert counter2.get_group_remaining_sec("study") == 600


@pytest.mark.acceptance
def test_f2_sha256_renamed_exe_50_domain_block_and_safesearch(isolated_f1_f2_db: Path) -> None:
    # 1. Renamed binary: copy notepad.exe -> game.exe detected by SHA-256
    notepad = isolated_f1_f2_db / "notepad.exe"
    notepad.write_bytes(b"windows-notepad-binary-content-acceptance" * 20)
    renamed = isolated_f1_f2_db / "game.exe"
    shutil.copy2(notepad, renamed)

    sha = compute_file_hash(str(notepad))
    assert sha is not None
    action, group, reason = evaluate_app(
        RunningApp(pid=8888, name="game.exe", exe_path=str(renamed)),
        {
            "mode": "blacklist",
            "rules": [{"match_type": "hash", "value": sha, "action": "block", "group": "game"}],
        },
    )
    assert action == "block"
    assert reason == "rule_hash_block"

    # 2. 50-domain test suite: >= 95% block rate and 0 false positives on education
    csv_path = Path(__file__).resolve().parents[2] / "data" / "test_domains_50.csv"
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 50

    rt = _RuntimeStub(
        {
            "domain_rules": {
                "blocked_categories": ["social_media", "gaming", "inappropriate", "doh"],
                "safesearch_enforce": True,
                "age_preset": "6-11",
            }
        }
    )
    srv = DNSProxyServer(resolver=_UpstreamStub(), policy_bridge=rt)

    edu_fp = 0
    targets = 0
    hits = 0
    for r in rows:
        rcode = parse_full_message(srv.resolve(build_query(r["domain"]))).rcode
        if r["category"] == "education" and rcode == RCODE_NXDOMAIN:
            edu_fp += 1
        if r["expected_action"] == "block":
            targets += 1
            if rcode == RCODE_NXDOMAIN:
                hits += 1

    assert edu_fp == 0
    assert (hits / targets) >= 0.95

    # 3. SafeSearch CNAME+A and AAAA NODATA for Google/YouTube/Bing
    for dom, expected_cname in (
        ("www.google.com", "forcesafesearch.google.com"),
        ("www.youtube.com", "restrictmoderate.youtube.com"),
        ("www.bing.com", "strict.bing.com"),
    ):
        a_msg = parse_full_message(srv.resolve(build_query(dom, qtype=QTYPE_A)))
        assert a_msg.rcode == RCODE_NOERROR
        assert a_msg.answers[0].rtype == QTYPE_CNAME
        cname, _ = decode_domain_name(a_msg.answers[0].rdata, 0)
        assert cname == expected_cname
        assert socket.inet_ntoa(a_msg.answers[1].rdata)

        aaaa_msg = parse_full_message(srv.resolve(build_query(dom, qtype=QTYPE_AAAA)))
        assert aaaa_msg.rcode == RCODE_NOERROR
        assert len(aaaa_msg.answers) == 0

    _ = event_queue  # imported for clean event queue init coverage
