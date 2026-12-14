"""Hồi quy lỗi demo: thêm "dotabuff" / "dotabuff.com" vào luật nhưng trang vẫn vào được."""

from __future__ import annotations

import socket

import pytest

from agent.core.dns_proxy import netsh_config
from agent.core.dns_proxy.dns_packet import RCODE_NXDOMAIN, build_query, parse_full_message
from agent.core.dns_proxy.domain_matcher import domain_matches, normalize_rule_domain
from agent.core.dns_proxy.server import DNSProxyServer
from agent.core.dns_proxy.worker import DNSProxyWorker


class _Runtime:
    def __init__(self, blocked: list[str]):
        self.policy = {"domain_rules": {"custom_blocked_domains": blocked}}
        self.locked = False

    def is_locked(self) -> bool:
        return self.locked

    def get_effective_policy(self) -> dict:
        return self.policy


class _StubUpstream:
    doh_client = None

    def get_cached(self, *_a):
        return None

    def forward(self, raw: bytes) -> bytes:
        return raw[:2] + b"\x81\x80" + raw[4:]

    def store_cache(self, *_a):
        pass


@pytest.mark.parametrize(
    ("qname", "rule", "expected"),
    [
        ("dotabuff.com", "dotabuff", True),
        ("www.dotabuff.com", "dotabuff", True),
        ("dotabuff.net", "dotabuff", True),
        ("notdotabuff.com", "dotabuff", False),
        ("dotabuff.com", "https://www.Dotabuff.com/heroes", True),
        ("api.dotabuff.com", "*.dotabuff.com", True),
        ("dotabuff.com", "www.dotabuff.com", True),
        ("evil-dotabuff.com", "dotabuff.com", False),
        ("com.vn", "vn", False),
    ],
)
def test_domain_rule_matching(qname, rule, expected):
    assert domain_matches(qname, rule) is expected


def test_normalize_rule_domain_keeps_bare_keyword():
    assert normalize_rule_domain(" DotaBuff ") == "dotabuff"
    assert normalize_rule_domain("http://user@dotabuff.com:443/x?y=1") == "dotabuff.com"


@pytest.mark.parametrize("rule", ["dotabuff", "dotabuff.com", "https://www.dotabuff.com/"])
def test_dns_proxy_sinkholes_dotabuff_for_each_rule_form(rule):
    srv = DNSProxyServer(resolver=_StubUpstream(), policy_bridge=_Runtime([rule]), category_map={})
    for qname in ("dotabuff.com", "www.dotabuff.com"):
        resp = srv.resolve(build_query(qname, txn_id=0x1111))
        assert parse_full_message(resp).rcode == RCODE_NXDOMAIN, (rule, qname)


def test_worker_flushes_windows_dns_cache_when_rules_or_lock_change():
    flushes: list[int] = []
    rt = _Runtime([])
    worker = DNSProxyWorker(
        runtime=rt,
        port=0,
        configure_os_dns=False,
        resolver=_StubUpstream(),
        flush_fn=lambda: flushes.append(1) or True,
    )
    assert worker.check_rules_changed() is False  # lần đầu chỉ ghi nhận trạng thái
    assert worker.check_rules_changed() is False
    rt.policy = {"domain_rules": {"custom_blocked_domains": ["dotabuff.com"]}}
    assert worker.check_rules_changed() is True
    rt.locked = True
    assert worker.check_rules_changed() is True
    assert worker.check_rules_changed() is False
    assert len(flushes) == 2


def test_worker_listens_on_ipv6_loopback_with_same_rules():
    if not socket.has_ipv6:
        pytest.skip("Máy không hỗ trợ IPv6")
    worker = DNSProxyWorker(
        runtime=_Runtime(["dotabuff"]),
        port=0,
        configure_os_dns=False,
        listen_ipv6=True,
        resolver=_StubUpstream(),
    )
    worker.start()
    try:
        if worker.server_v6 is None:
            pytest.skip("Không bind được [::1]")
        with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as cli:
            cli.settimeout(2.0)
            cli.sendto(
                build_query("dotabuff.com", txn_id=0x2222), ("::1", worker.server_v6.bound_port)
            )
            resp, _ = cli.recvfrom(4096)
        assert parse_full_message(resp).rcode == RCODE_NXDOMAIN
    finally:
        worker.stop()


def test_flush_os_dns_cache_handles_missing_ipconfig(monkeypatch):
    def boom(*_a, **_k):
        raise FileNotFoundError("ipconfig")

    monkeypatch.setattr(netsh_config.subprocess, "run", boom)
    assert netsh_config.flush_os_dns_cache() is False
