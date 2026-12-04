"""Tests for DoT/DoH Firewall blocking, DoH domain hook, and hosts guard (OGK-104)."""

from agent.core.dns_proxy.blocklist_loader import DOH_BOOTSTRAP_DOMAINS
from agent.core.dns_proxy.dns_packet import RCODE_NXDOMAIN, build_query, parse_full_message
from agent.core.dns_proxy.server import DNSProxyServer
from agent.core.dns_proxy.upstream_resolver import UpstreamResolver
from agent.core.firewall.doh_domain_hook import (
    inject_doh_domain_blocks,
    is_doh_bootstrap_domain,
)
from agent.core.firewall.doh_dot_block import (
    DOH_BOOTSTRAP_IPV4,
    DoHDoTBlocker,
    build_doh_dot_block_specs,
)
from agent.core.firewall.hosts_guard import (
    HostsGuard,
    compute_hosts_hash,
    scan_hosts_overrides,
)
from agent.core.firewall.rule_manager import FirewallRuleManager


def _make_fake_runner():
    applied: dict[str, list[str]] = {}

    def runner(args: list[str]) -> tuple[int, str, str]:
        if args[:4] == ["advfirewall", "firewall", "show", "rule"]:
            name = next((a.split("=", 1)[1] for a in args if a.startswith("name=")), "")
            return (0, "", "") if name in applied else (1, "", "not found")
        if args[:4] == ["advfirewall", "firewall", "add", "rule"]:
            name = next(a.split("=", 1)[1] for a in args if a.startswith("name="))
            applied[name] = args
            return 0, "Ok.", ""
        if args[:4] == ["advfirewall", "firewall", "delete", "rule"]:
            name = next(a.split("=", 1)[1] for a in args if a.startswith("name="))
            applied.pop(name, None)
            return 0, "Deleted.", ""
        return 1, "", "err"

    return runner, applied


def test_doh_dot_block_specs_cover_dot_853_and_all_bootstrap_ips():
    specs = build_doh_dot_block_specs()
    by_name = {s.name: s for s in specs}

    assert by_name["BlockDoT_TCP853_Outbound"].protocol == "TCP"
    assert by_name["BlockDoT_TCP853_Outbound"].remote_port == "853"
    assert by_name["BlockDoT_TCP853_Outbound"].action == "block"

    for ip in DOH_BOOTSTRAP_IPV4:
        assert ip in (by_name["BlockDoH_TCP443_BootstrapV4"].remote_ip or "")
        assert ip in (by_name["BlockDoH_UDP443_BootstrapV4"].remote_ip or "")

    assert "94.140.14.14" not in (by_name["BlockDoH_TCP443_BootstrapV4"].remote_ip or "")

    runner, applied = _make_fake_runner()
    blocker = DoHDoTBlocker(manager=FirewallRuleManager(runner=runner))
    assert blocker.enable() is True
    assert len(applied) == 5
    blocker.disable()
    assert applied == {}


def test_doh_domain_hook_blocks_all_5_bootstrap_endpoints_in_dns_proxy():
    for dom in DOH_BOOTSTRAP_DOMAINS:
        assert is_doh_bootstrap_domain(dom) is True
        assert is_doh_bootstrap_domain(f"sub.{dom}") is True
    assert is_doh_bootstrap_domain("wikipedia.org") is False

    injected = inject_doh_domain_blocks({"blocked_categories": ["inappropriate"]})
    assert "doh" in injected["blocked_categories"]
    for dom in DOH_BOOTSTRAP_DOMAINS:
        assert dom in injected["custom_blocked_domains"]

    proxy = DNSProxyServer(resolver=UpstreamResolver(servers=["127.0.0.1"], upstream_port=59996))
    for dom in DOH_BOOTSTRAP_DOMAINS:
        resp = parse_full_message(proxy.resolve(build_query(dom)))
        assert resp.rcode == RCODE_NXDOMAIN


def test_hosts_guard_detects_non_localhost_overrides_and_hash_tamper(tmp_path):
    hosts_file = tmp_path / "hosts"
    hosts_file.write_text("127.0.0.1 localhost\n::1 localhost\n", encoding="utf-8")

    guard = HostsGuard(path=str(hosts_file))
    assert compute_hosts_hash(str(hosts_file)) is not None
    assert scan_hosts_overrides(str(hosts_file)) == []
    assert guard.check_integrity()["tampered"] is False

    hosts_file.write_text(
        "127.0.0.1 localhost\n157.240.1.35 facebook.com\n",
        encoding="utf-8",
    )
    findings = scan_hosts_overrides(str(hosts_file))
    assert len(findings) == 1
    assert findings[0].domain == "facebook.com"
    assert findings[0].ip == "157.240.1.35"

    integrity = guard.check_integrity()
    assert integrity["tampered"] is True
    assert integrity["hash_changed"] is True
