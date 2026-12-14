"""Miễn chặn vĩnh viễn: tổng đài 111, cổng trường học, cứu hộ và app gọi điện khẩn cấp."""

from __future__ import annotations

from agent.core import config as cfg
from agent.core import local_store, notifier
from agent.core.app_controller import RunningApp, evaluate_app
from agent.core.dns_proxy.dns_packet import (
    RCODE_NOERROR,
    RCODE_NXDOMAIN,
    build_a_response,
    build_query,
    parse_full_message,
    parse_query,
)
from agent.core.dns_proxy.server import DNSProxyServer
from agent.core.dns_proxy.upstream_resolver import UpstreamResolver
from agent.core.safety_allowlist import (
    is_always_allowed_app,
    is_always_allowed_domain,
)
from agent.tray.kid_text import summarize_policy_change


def test_domains_of_hotline_school_and_emergency_are_always_allowed() -> None:
    for domain in (
        "tongdai111.vn",
        "hotro.tongdai111.vn.",
        "c1.vnedu.vn",
        "portal.hcmus.edu.vn",
        "hocmai.vn",
        "classroom.google.com",
        "chinhphu.vn",
        "redcross.org.vn",
    ):
        assert is_always_allowed_domain(domain) is True, domain
    for domain in ("notgov.vn", "gaming.com", "dotabuff.com", ""):
        assert is_always_allowed_domain(domain) is False, domain


def test_emergency_call_and_lock_screen_apps_are_always_allowed() -> None:
    assert is_always_allowed_app("PhoneExperienceHost.exe") is True
    assert is_always_allowed_app("LogonUI.exe") is True
    assert is_always_allowed_app("osk.exe") is True
    assert is_always_allowed_app("roblox.exe") is False


def test_parent_block_rule_cannot_block_safety_apps() -> None:
    rules_cfg = {
        "mode": "whitelist",
        "rules": [
            {
                "match_type": "name",
                "value": "phoneexperiencehost.exe",
                "action": "block",
                "group": "entertainment",
            }
        ],
    }
    action, group, reason = evaluate_app(
        RunningApp(pid=7777, name="PhoneExperienceHost.exe", exe_path=None), rules_cfg
    )
    assert (action, group, reason) == ("allow", None, "safety_allowlist")

    action, _, _ = evaluate_app(
        RunningApp(pid=8888, name="roblox.exe", exe_path=r"C:\Games\roblox.exe"),
        rules_cfg,
    )
    assert action == "block"


class _BridgeStub:
    def __init__(self, locked: bool, policy: dict) -> None:
        self._locked = locked
        self._policy = policy
        self.allowed_queries: list[str] = []
        self.blocked_queries: list[str] = []

    def is_locked(self) -> bool:
        return self._locked

    def get_effective_policy(self) -> dict:
        return self._policy

    def record_domain_query(self, domain: str) -> None:
        self.allowed_queries.append(domain)

    def record_blocked_domain(self, domain: str) -> None:
        self.blocked_queries.append(domain)


class _StubUpstream(UpstreamResolver):
    def forward(self, query_bytes: bytes):
        return build_a_response(parse_query(query_bytes), ["103.1.2.3"], ttl=60)


def test_dns_allows_school_portal_despite_parent_blacklist_and_lock(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    notifier.pop_pending_notifications()

    bridge = _BridgeStub(
        locked=True,
        policy={
            "domain_rules": {
                "blocked_categories": ["education", "entertainment", "uncategorized"],
                "custom_blocked_domains": ["vnedu.vn", "hocmai.vn"],
            }
        },
    )
    server = DNSProxyServer(resolver=_StubUpstream(), policy_bridge=bridge)

    allowed = parse_full_message(server.resolve(build_query("portal.vnedu.vn", txn_id=0x1001)))
    assert allowed.rcode == RCODE_NOERROR
    assert len(allowed.answers) == 1
    assert "vnedu.vn" in bridge.allowed_queries

    blocked = parse_full_message(server.resolve(build_query("dotabuff.com", txn_id=0x1002)))
    assert blocked.rcode == RCODE_NXDOMAIN


def test_policy_summary_lists_safety_domain_removal_as_allow() -> None:
    changes = summarize_policy_change(
        old={},
        new={"domain_rules": {"custom_blocked_domains": ["tongdai111.vn"]}},
    )
    text = " ".join(text for _, text in changes)
    assert "tongdai111.vn" in text
