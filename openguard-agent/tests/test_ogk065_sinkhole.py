"""Tests for OGK-065: NXDOMAIN sinkhole and 15s-debounced NT4 domain_blocked alert."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent.core import config as cfg
from agent.core import local_store, notifier
from agent.core.dns_proxy.dns_packet import (
    RCODE_NXDOMAIN,
    build_query,
    parse_full_message,
    parse_query,
)
from agent.core.dns_proxy.sinkhole import NOTIFY_DEBOUNCE_SEC, DomainSinkhole


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    notifier.pop_pending_notifications()
    return tmp_path / "ogk_agent.db"


def test_sinkhole_returns_nxdomain_and_debounces_15s_per_domain(isolated_env: Path) -> None:
    assert NOTIFY_DEBOUNCE_SEC == 15.0
    now = 100.0
    sink = DomainSinkhole(mono_fn=lambda: now)

    q1 = parse_query(build_query("static.cdn.tiktok.com", txn_id=0x1001))
    raw1 = sink.build_response_and_notify(q1, "social_media", "category_blocked")
    parsed1 = parse_full_message(raw1)
    assert parsed1.rcode == RCODE_NXDOMAIN
    assert len(parsed1.answers) == 0

    # Immediate burst of subdomains of tiktok.com within 5s -> suppressed by 15s debounce
    now += 5.0
    q2 = parse_query(build_query("api.tiktok.com", txn_id=0x1002))
    sink.build_response_and_notify(q2, "social_media", "category_blocked")

    notifs = notifier.pop_pending_notifications()
    assert len(notifs) == 1
    assert notifs[0]["type"] == "domain_blocked"
    assert notifs[0]["domain"] == "tiktok.com"
    assert notifs[0]["rule_owner"] == "Phụ huynh"
    assert notifs[0]["report_mistake_allowed"] is True
    assert "Luật do Phụ huynh cài đặt" in notifs[0]["message"]

    # After >= 15s, next attempt pushes a fresh notification
    now += 11.0
    sink.build_response_and_notify(q2, "social_media", "category_blocked")
    notifs_after = notifier.pop_pending_notifications()
    assert len(notifs_after) == 1
