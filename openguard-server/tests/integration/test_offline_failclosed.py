"""OGK-082 Integration Test: Offline <3d vs >=3d Fail-Closed (NT6) & ClockGuard 3h Rollback."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

AGENT_DIR = Path(__file__).resolve().parents[3] / "openguard-agent"
if str(AGENT_DIR) not in sys.path:
    sys.path.append(str(AGENT_DIR))

from agent.core import config as agent_cfg  # noqa: E402
from agent.core import event_queue, local_store  # noqa: E402
from agent.core.clock_guard import ClockGuard  # noqa: E402
from agent.core.fail_mode import (  # noqa: E402
    EMERGENCY_ALLOWLIST,
    FailModeEvaluator,
    is_emergency_domain,
)
from agent.core.offline_tracker import OfflineTracker  # noqa: E402


@pytest.fixture()
def agent_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(agent_cfg, "DATA_DIR", str(tmp_path / "agent_data"))
    monkeypatch.setattr(agent_cfg, "CONFIG_PATH", str(tmp_path / "agent_data" / "config.json"))
    local_store.init_schema()
    return tmp_path / "agent_data" / "ogk_agent.db"


def test_offline_under_3d_vs_fail_closed_with_nt6_emergency_allowlist(agent_db: Path) -> None:
    tracker = OfflineTracker(failure_threshold=1)
    t0 = datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc)
    tracker.record_failure(now=t0)

    evaluator = FailModeEvaluator(tracker, grace_days=3)
    cached_policy = {
        "quota_weekday_min": 100,
        "quota_weekend_min": 140,
        "domain_rules": {
            "blocked_categories": ["social_media", "inappropriate"],
            "custom_allowed_domains": [],
        },
    }

    # Day 2 (48h offline < 3d): full policy applies cleanly
    day2 = evaluator.evaluate(cached_policy, now=t0 + timedelta(days=2))
    assert day2["fail_mode_active"] is False
    assert day2["quota_weekday_min"] == 100

    # Day 4 (>= 3d offline): Fail-Closed cuts quota 50%, locks non-education, keeps NT6 open!
    day4 = evaluator.evaluate(cached_policy, now=t0 + timedelta(days=4))
    assert day4["fail_mode_active"] is True
    assert day4["education_only"] is True
    assert day4["quota_weekday_min"] == 50
    for em in EMERGENCY_ALLOWLIST:
        assert em in day4["domain_rules"]["custom_allowed_domains"]
        assert is_emergency_domain(em) is True


def test_clock_rollback_3h_does_not_add_quota_and_records_tamper_event(agent_db: Path) -> None:
    fake_wall = datetime(2026, 6, 1, 14, 0).timestamp()
    fake_uptime = 5000.0
    tampers: list[dict] = []

    def _on_tamper(info: dict) -> None:
        tampers.append(info)
        event_queue.enqueue_event(
            event_type="clock_tamper_detected",
            subject=f"drift:{int(info['drift_sec'])}s",
            device_id="dev-082",
            child_id="child-082",
        )

    guard = ClockGuard(
        wall_fn=lambda: fake_wall,
        uptime_fn=lambda: fake_uptime,
        on_tamper_event=_on_tamper,
    )

    # Child rewinds OS clock by 3 hours while monotonic uptime keeps ticking +10s
    expected_safe_ts = fake_wall + 10.0
    fake_wall -= 3 * 3600
    fake_uptime += 10.0

    assert guard.check() is True
    assert len(tampers) == 1
    assert guard.get_safe_now().timestamp() == pytest.approx(expected_safe_ts, abs=0.5)

    events = [e for e in event_queue.get_pending_batch(20) if e["type"] == "clock_tamper_detected"]
    assert len(events) == 1
