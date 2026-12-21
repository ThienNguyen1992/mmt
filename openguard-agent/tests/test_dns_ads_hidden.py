"""Quảng cáo/theo dõi do trang tự gọi bị chặn im lặng; CDN cho qua nhưng không vào báo cáo."""

from __future__ import annotations

import pytest

from agent.core.dns_proxy import sinkhole as sinkhole_mod
from agent.core.dns_proxy.dns_packet import RCODE_NXDOMAIN, build_query, parse_full_message
from agent.core.dns_proxy.server import DNSProxyServer
from agent.shared_utils.tracking_domains import (
    is_ad_tracker_domain,
    is_hidden_from_reports,
    is_infra_domain,
)


class _Bridge:
    def __init__(self, domain_rules: dict | None = None, locked: bool = False) -> None:
        self.policy = {"domain_rules": domain_rules or {}}
        self.locked = locked
        self.allowed: list[str] = []
        self.blocked: list[str] = []

    def is_locked(self) -> bool:
        return self.locked

    def get_effective_policy(self) -> dict:
        return self.policy

    def record_domain_query(self, domain: str) -> bool:
        self.allowed.append(domain)
        return True

    def record_blocked_domain(self, domain: str) -> bool:
        self.blocked.append(domain)
        return True


class _Upstream:
    doh_client = None

    def __init__(self) -> None:
        self.forwarded = 0

    def get_cached(self, *_a):
        return None

    def forward(self, raw: bytes) -> bytes:
        self.forwarded += 1
        return raw[:2] + b"\x81\x80" + raw[4:]  # NOERROR

    def store_cache(self, *_a):
        pass


@pytest.fixture()
def popups(monkeypatch):
    sent: list[tuple] = []
    monkeypatch.setattr(sinkhole_mod, "push_notification", lambda *a, **k: sent.append(a))
    return sent


def _rcode(srv: DNSProxyServer, qname: str) -> int:
    return parse_full_message(srv.resolve(build_query(qname, txn_id=0x2222))).rcode


def test_shared_lists_match_by_suffix() -> None:
    assert is_ad_tracker_domain("ads.deepintent.com")
    assert is_ad_tracker_domain("SDK.Smaato.NET.")
    assert is_ad_tracker_domain("bid.rtb.mx")
    assert is_infra_domain("s1.vnecdn.net")
    assert is_infra_domain("vnexpress.map.fastly-edge.com")
    assert is_hidden_from_reports("fastly-edge.com")
    assert not is_ad_tracker_domain("notdeepintent.com")
    assert not is_hidden_from_reports("vnexpress.net")
    assert not is_hidden_from_reports("elearning.vn")


def test_vnexpress_page_only_reports_the_site_itself(popups) -> None:
    bridge, upstream = _Bridge(), _Upstream()
    srv = DNSProxyServer(resolver=upstream, policy_bridge=bridge, category_map={})

    assert _rcode(srv, "vnexpress.net") == 0
    assert _rcode(srv, "s1.vnecdn.net") == 0  # CDN vẫn tải được
    ads = ("ads.deepintent.com", "sdk.smaato.net", "bid.rtb.mx", "pagead2.googlesyndication.com")
    for ad in ads:
        assert _rcode(srv, ad) == RCODE_NXDOMAIN

    assert bridge.allowed == ["vnexpress.net"]
    assert bridge.blocked == []
    assert popups == []  # quảng cáo bị chặn im lặng, không làm phiền trẻ
    assert upstream.forwarded == 2


def test_parent_can_allow_an_ad_domain_explicitly(popups) -> None:
    bridge = _Bridge({"custom_allowed_domains": ["smaato.net"]})
    srv = DNSProxyServer(resolver=_Upstream(), policy_bridge=bridge, category_map={})
    assert _rcode(srv, "sdk.smaato.net") == 0
    assert bridge.allowed == []  # vẫn không đưa vào báo cáo


def test_locked_device_does_not_popup_for_ads_or_cdn(popups) -> None:
    bridge = _Bridge(locked=True)
    srv = DNSProxyServer(resolver=_Upstream(), policy_bridge=bridge, category_map={})
    assert _rcode(srv, "bid.rtb.mx") == RCODE_NXDOMAIN
    assert _rcode(srv, "s1.vnecdn.net") == RCODE_NXDOMAIN
    assert popups == [] and bridge.blocked == []
    assert _rcode(srv, "facebook.com") == RCODE_NXDOMAIN
    assert bridge.blocked == ["facebook.com"] and len(popups) == 1
