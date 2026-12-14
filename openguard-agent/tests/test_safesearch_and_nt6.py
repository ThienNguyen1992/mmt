"""Tests for OGK-066 (SafeSearch CNAME+A & AAAA/HTTPS NODATA) and OGK-067 (NT6 priority)."""

from __future__ import annotations

import socket
from pathlib import Path

import pytest

from agent.core import config as cfg
from agent.core import local_store, notifier
from agent.core.dns_proxy.dns_packet import (
    QTYPE_A,
    QTYPE_AAAA,
    QTYPE_CNAME,
    QTYPE_HTTPS,
    RCODE_NOERROR,
    RCODE_NXDOMAIN,
    build_a_response,
    build_query,
    decode_domain_name,
    parse_full_message,
    parse_query,
)
from agent.core.dns_proxy.safesearch import build_safesearch_response
from agent.core.dns_proxy.server import DNSProxyServer
from agent.core.dns_proxy.upstream_resolver import UpstreamResolver


def test_safesearch_google_youtube_bing_duckduckgo_cname_and_nodata() -> None:
    cases = [
        ("www.google.com", "forcesafesearch.google.com", "216.239.38.120"),
        ("google.com.vn", "forcesafesearch.google.com", "216.239.38.120"),
        ("www.youtube.com", "restrictmoderate.youtube.com", "216.239.38.119"),
        ("www.bing.com", "strict.bing.com", "204.79.197.220"),
        ("duckduckgo.com", "safe.duckduckgo.com", "52.142.124.215"),
    ]
    for domain, expected_cname, expected_ip in cases:
        raw_a = build_safesearch_response(parse_query(build_query(domain, qtype=QTYPE_A)))
        assert raw_a is not None
        parsed_a = parse_full_message(raw_a)
        assert parsed_a.rcode == RCODE_NOERROR
        assert len(parsed_a.answers) == 2
        assert parsed_a.answers[0].rtype == QTYPE_CNAME
        cname, _ = decode_domain_name(parsed_a.answers[0].rdata, 0)
        assert cname == expected_cname
        assert parsed_a.answers[1].rtype == QTYPE_A
        assert socket.inet_ntoa(parsed_a.answers[1].rdata) == expected_ip

        # AAAA & HTTPS must return NODATA (0 answers) so browser falls back to SafeSearch IPv4
        for bypass_qtype in (QTYPE_AAAA, QTYPE_HTTPS):
            raw_bypass = build_safesearch_response(
                parse_query(build_query(domain, qtype=bypass_qtype))
            )
            assert raw_bypass is not None
            parsed_bypass = parse_full_message(raw_bypass)
            assert parsed_bypass.rcode == RCODE_NOERROR
            assert len(parsed_bypass.answers) == 0


def test_non_safesearch_domain_returns_none() -> None:
    assert build_safesearch_response(parse_query(build_query("khanacademy.org"))) is None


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
    def forward(self, query_bytes: bytes) -> bytes | None:
        msg = parse_query(query_bytes)
        return build_a_response(msg, ["103.1.2.3"], ttl=60)


def test_nt6_emergency_domains_resolve_even_when_locked_or_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    notifier.pop_pending_notifications()

    bridge = _BridgeStub(
        locked=True,
        policy={
            "fail_mode_active": True,
            "domain_rules": {"blocked_categories": ["entertainment", "social_media"]},
        },
    )
    server = DNSProxyServer(
        host="127.0.0.1",
        port=0,
        resolver=_StubUpstream(),
        policy_bridge=bridge,
    )
    server.start()
    try:
        assert server.bound_port is not None
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as cli:
            cli.settimeout(2.0)
            # NT6 domain MUST resolve via live UDP socket even when device is locked!
            cli.sendto(
                build_query("tongdai111.vn", txn_id=0x7777), ("127.0.0.1", server.bound_port)
            )
            raw_nt6, _ = cli.recvfrom(4096)
            msg_nt6 = parse_full_message(raw_nt6)
            assert msg_nt6.rcode == RCODE_NOERROR
            assert len(msg_nt6.answers) == 1

            # Non-NT6 domain MUST be NXDOMAIN while locked
            cli.sendto(build_query("youtube.com", txn_id=0x8888), ("127.0.0.1", server.bound_port))
            raw_blk, _ = cli.recvfrom(4096)
            assert parse_full_message(raw_blk).rcode == RCODE_NXDOMAIN
    finally:
        server.stop()

    assert "tongdai111.vn" in bridge.allowed_queries
    assert "youtube.com" in bridge.blocked_queries


def test_udp_server_survives_closed_client_connreset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Đóng socket client trước khi server trả lời không làm sập DNSProxyServer."""
    import time

    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    notifier.pop_pending_notifications()

    bridge = _BridgeStub(
        locked=False,
        policy={"domain_rules": {"custom_blocked_domains": ["dotabuff.com"]}},
    )
    server = DNSProxyServer(
        host="127.0.0.1",
        port=0,
        resolver=_StubUpstream(),
        policy_bridge=bridge,
    )
    server.start()
    try:
        assert server.bound_port is not None
        # Client 1 gửi query rồi đóng socket ngay (gây ICMP Port Unreachable / WinError 10054)
        cli1 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        cli1.sendto(build_query("google.com", txn_id=0x1111), ("127.0.0.1", server.bound_port))
        cli1.close()
        time.sleep(0.05)

        # Client 2 gửi tiếp truy vấn chặn dotabuff.com phải vẫn nhận NXDOMAIN
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as cli2:
            cli2.settimeout(2.0)
            cli2.sendto(
                build_query("dotabuff.com", txn_id=0x2222), ("127.0.0.1", server.bound_port)
            )
            raw_resp, _ = cli2.recvfrom(4096)
            assert parse_full_message(raw_resp).rcode == RCODE_NXDOMAIN
    finally:
        server.stop()
