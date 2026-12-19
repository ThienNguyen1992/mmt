"""Tests for OGK-068: DNSPolicyBridge (FailMode, 7x48 schedule, eTLD+1 60s debounce)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from agent.core import config as cfg
from agent.core import event_queue, local_store
from agent.core.dns_proxy.dns_packet import (
    RCODE_NOERROR,
    RCODE_NXDOMAIN,
    build_a_response,
    build_query,
    parse_full_message,
    parse_query,
)
from agent.core.dns_proxy.policy_bridge import QUERY_DEBOUNCE_SEC, DNSPolicyBridge
from agent.core.dns_proxy.server import DNSProxyServer
from agent.core.dns_proxy.upstream_resolver import UpstreamResolver
from agent.core.fail_mode import FailModeEvaluator
from agent.core.offline_tracker import OfflineTracker
from agent.shared_utils.schedule_utils import get_current_slot_index


class _FakeEnforcer:
    def get_current_policy_id(self) -> str:
        return "pol-68"


class _FakeRuntime:
    def __init__(self, fail_mode: FailModeEvaluator, base_policy: dict) -> None:
        self.device_id = "dev-68"
        self.child_id = "child-68"
        self.enforcer = _FakeEnforcer()
        self._fail_mode = fail_mode
        self._base_policy = base_policy
        self._locked = False
        self._now = datetime.now(timezone.utc)

    def is_locked(self) -> bool:
        return self._locked

    def get_effective_policy(self) -> dict:
        return self._fail_mode.evaluate(self._base_policy, now=self._now)


class _FakeUpstream(UpstreamResolver):
    def forward(self, query_bytes: bytes) -> bytes | None:
        return build_a_response(parse_query(query_bytes), ["1.2.3.4"], ttl=60)


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    return tmp_path / "ogk_agent.db"


def test_query_debounce_60s_and_etld_plus_one_normalization(isolated_env: Path) -> None:
    assert QUERY_DEBOUNCE_SEC == 60.0
    now_mono = 500.0
    tracker = OfflineTracker()
    rt = _FakeRuntime(FailModeEvaluator(tracker), {"domain_rules": {"age_preset": "6-11"}})
    bridge = DNSPolicyBridge(rt, mono_fn=lambda: now_mono)

    assert bridge.record_domain_query("docs.google.com") is True
    # Different subdomain same eTLD+1 within 30s -> debounced!
    now_mono += 30.0
    assert bridge.record_domain_query("drive.google.com") is False
    # After 60s window passes -> logged again
    now_mono += 31.0
    assert bridge.record_domain_query("mail.google.com") is True

    events = [e for e in event_queue.get_pending_batch(50) if e["type"] == "domain_query"]
    assert [e["subject"] for e in events] == ["google.com", "google.com"]


def test_fail_mode_after_3_days_offline_enforces_education_only_and_allows_nt6(
    isolated_env: Path,
) -> None:
    tracker = OfflineTracker(failure_threshold=1)
    t0 = datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc)
    tracker.record_failure(now=t0)

    rt = _FakeRuntime(
        FailModeEvaluator(tracker, grace_days=3),
        {"domain_rules": {"blocked_categories": ["social_media", "inappropriate"]}},
    )
    rt._now = t0 + timedelta(days=4)

    bridge = DNSPolicyBridge(rt)
    srv = DNSProxyServer(resolver=_FakeUpstream(), policy_bridge=bridge)

    # youtube.com (entertainment) must be blocked in Fail-Closed (>3d offline)
    assert parse_full_message(srv.resolve(build_query("www.youtube.com"))).rcode == RCODE_NXDOMAIN
    # khanacademy.org (education) still allowed
    assert parse_full_message(srv.resolve(build_query("khanacademy.org"))).rcode == RCODE_NOERROR
    # tongdai111.vn (NT6 emergency) still allowed
    assert parse_full_message(srv.resolve(build_query("tongdai111.vn"))).rcode == RCODE_NOERROR


def test_weekly_schedule_slot_b_locks_dns_queries(isolated_env: Path) -> None:
    blocked_time = datetime(2026, 4, 13, 22, 0)
    idx = get_current_slot_index(blocked_time)
    sched = ["A"] * 336
    sched[idx] = "B"

    tracker = OfflineTracker()
    rt = _FakeRuntime(FailModeEvaluator(tracker), {"weekly_schedule": "".join(sched)})
    bridge = DNSPolicyBridge(rt, now_fn=lambda: blocked_time)
    assert bridge.is_locked() is True
