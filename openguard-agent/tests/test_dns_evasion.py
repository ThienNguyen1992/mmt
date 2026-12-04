"""End-to-end DNS & Firewall anti-evasion verification suite (OGK-107)."""

from __future__ import annotations

from unittest.mock import MagicMock

from agent.core.dns_proxy.blocklist_loader import DOH_BOOTSTRAP_DOMAINS
from agent.core.dns_proxy.dns_packet import (
    RCODE_NOERROR,
    RCODE_NXDOMAIN,
    build_a_response,
    build_query,
    parse_full_message,
)
from agent.core.dns_proxy.server import DNSProxyServer
from agent.core.dns_proxy.upstream_resolver import UpstreamResolver
from agent.core.firewall.dns_lockdown import DNSLockdown, configure_browser_doh_policies
from agent.core.firewall.doh_dot_block import DOH_BOOTSTRAP_IPV4, DoHDoTBlocker
from agent.core.firewall.hosts_guard import HostsGuard, scan_hosts_overrides
from agent.core.firewall.rule_manager import RULE_PREFIX, FirewallRuleManager
from agent.core.firewall.vpn_proxy_detect import (
    BypassFinding,
    VpnProxyMonitor,
    read_recent_dropped_dns_logs,
)


def _fake_advfirewall():
    rules: dict[str, str] = {}

    def runner(args: list[str]) -> tuple[int, str, str]:
        if args[:4] == ["advfirewall", "firewall", "show", "rule"]:
            target = next((a.split("=", 1)[1] for a in args if a.startswith("name=")), "")
            if target == "all":
                return 0, "\n".join(f"Rule Name: {n}" for n in rules), ""
            return (0, f"Rule Name: {target}\n", "") if target in rules else (1, "", "missing")
        if args[:4] == ["advfirewall", "firewall", "add", "rule"]:
            name = next(a.split("=", 1)[1] for a in args if a.startswith("name="))
            rules[name] = " ".join(args)
            return 0, "Ok.", ""
        if args[:4] == ["advfirewall", "firewall", "delete", "rule"]:
            name = next(a.split("=", 1)[1] for a in args if a.startswith("name="))
            rules.pop(name, None)
            return 0, "Deleted.", ""
        return 1, "", "unsupported"

    return runner, rules


def test_evasion_direct_dns_blocked_while_doh_upstream_keeps_dns_proxy_alive():
    runner, rules = _fake_advfirewall()
    mgr = FirewallRuleManager(runner=runner)

    sample_query = build_query("khanacademy.org", txn_id=0x1010)
    sample_reply = build_a_response(parse_full_message(sample_query), ["104.16.2.3"], ttl=60)
    fake_doh = MagicMock()
    fake_doh.resolve.return_value = sample_reply

    resolver = UpstreamResolver(servers=["8.8.8.8", "1.1.1.1"], doh_client=None)
    lockdown = DNSLockdown(
        manager=mgr,
        resolver=resolver,
        doh_client=fake_doh,
        trusted_server_ip="192.168.1.10",
        apply_browser_policies=False,
    )
    assert lockdown.enable() is True

    # Outbound UDP/53 & TCP/53 are blocked globally -> direct nslookup to 8.8.8.8 is dropped
    for token in ("action=block", "protocol=UDP", "remoteport=53"):
        assert token in rules["OpenGuardKids_BlockDNS_UDP53_Outbound"]
    for token in ("action=block", "protocol=TCP", "remoteport=53"):
        assert token in rules["OpenGuardKids_BlockDNS_TCP53_Outbound"]
    assert "remoteip=94.140.14.14" in rules["OpenGuardKids_AllowTrustedDoH_TCP443"]

    # Meanwhile DNS Proxy resolves legitimate sites seamlessly over RFC 8484 DoH
    proxy = DNSProxyServer(resolver=resolver)
    raw_reply = proxy.resolve(sample_query)
    parsed = parse_full_message(raw_reply)
    assert parsed.rcode == RCODE_NOERROR
    assert parsed.answers[0].rdata == b"\x68\x10\x02\x03"

    # Teardown removes 100% of OpenGuardKids_* rules
    assert mgr.delete_all_ogk_rules() >= 4
    assert not any(k.startswith(RULE_PREFIX) for k in rules)


def test_evasion_blocks_all_5_doh_endpoints_at_dns_and_bootstrap_ip_layers():
    runner, rules = _fake_advfirewall()
    mgr = FirewallRuleManager(runner=runner)
    blocker = DoHDoTBlocker(manager=mgr)
    assert blocker.enable() is True

    tcp443_rule = rules["OpenGuardKids_BlockDoH_TCP443_BootstrapV4"]
    udp443_rule = rules["OpenGuardKids_BlockDoH_UDP443_BootstrapV4"]
    for ip in DOH_BOOTSTRAP_IPV4:
        assert ip in tcp443_rule
        assert ip in udp443_rule
    assert "remoteport=853" in rules["OpenGuardKids_BlockDoT_TCP853_Outbound"]

    proxy = DNSProxyServer(resolver=UpstreamResolver(servers=["127.0.0.1"], upstream_port=59995))
    for endpoint in DOH_BOOTSTRAP_DOMAINS:
        resp = parse_full_message(proxy.resolve(build_query(endpoint)))
        assert resp.rcode == RCODE_NXDOMAIN


def test_evasion_detects_hosts_tampering_nonadmin_registry_and_vpn_pfirewall_drop(tmp_path):
    # 1. Forged hosts file override
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n", encoding="utf-8")
    guard = HostsGuard(path=str(hosts))
    hosts.write_text("127.0.0.1 localhost\n1.2.3.4 blocked.example\n", encoding="utf-8")
    overrides = scan_hosts_overrides(str(hosts))
    assert [(o.ip, o.domain) for o in overrides] == [("1.2.3.4", "blocked.example")]
    assert guard.check_integrity()["tampered"] is True

    # 2. Non-admin Registry permission denial does not crash lockdown
    denied_reg = MagicMock()
    denied_reg.HKEY_LOCAL_MACHINE = "HKLM"
    denied_reg.KEY_SET_VALUE = 2
    denied_reg.CreateKeyEx.side_effect = PermissionError("Standard user blocked")
    assert configure_browser_doh_policies(disable_doh=True, reg_module=denied_reg) == {
        "chrome": False,
        "edge": False,
    }

    # 3. VPN/Proxy detection + pfirewall.log DROP proof
    alerts: list[list[BypassFinding]] = []
    mon = VpnProxyMonitor(
        on_detect=alerts.append,
        scanner=lambda: [BypassFinding(kind="vpn_adapter", name="Wintun Tunnel")],
    )
    mon.scan_once()
    assert len(alerts) == 1 and alerts[0][0].name == "Wintun Tunnel"

    pfirewall = tmp_path / "pfirewall.log"
    pfirewall.write_text(
        "2026-12-04 19:10:00 DROP UDP 192.168.1.50 8.8.8.8 55100 53 60 - - - - - - - SEND\n",
        encoding="utf-8",
    )
    dropped = read_recent_dropped_dns_logs(str(pfirewall))
    assert len(dropped) == 1 and dropped[0]["dst_ip"] == "8.8.8.8"
