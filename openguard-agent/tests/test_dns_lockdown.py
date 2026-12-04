"""Tests for DNS port 53 lockdown, Browser DoH Registry lock, and DoH integration (OGK-103)."""

from unittest.mock import MagicMock

from agent.core.dns_proxy.upstream_resolver import UpstreamResolver
from agent.core.firewall.dns_lockdown import (
    CHROME_POLICY_REG_PATH,
    EDGE_POLICY_REG_PATH,
    DNSLockdown,
    build_dns_lockdown_specs,
    configure_browser_doh_policies,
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


def test_build_dns_lockdown_specs_blocks_udp_and_tcp_53():
    specs = build_dns_lockdown_specs(trusted_server_ip="10.0.0.5")
    names = {s.name: s for s in specs}

    assert names["BlockDNS_UDP53_Outbound"].action == "block"
    assert names["BlockDNS_UDP53_Outbound"].protocol == "UDP"
    assert names["BlockDNS_UDP53_Outbound"].remote_port == "53"

    assert names["BlockDNS_TCP53_Outbound"].action == "block"
    assert names["BlockDNS_TCP53_Outbound"].protocol == "TCP"
    assert names["BlockDNS_TCP53_Outbound"].remote_port == "53"

    assert names["AllowTrustedDoH_TCP443"].action == "allow"
    assert names["AllowTrustedDoH_TCP443"].remote_port == "443"
    assert names["AllowTrustedServer_TCP8443"].remote_ip == "10.0.0.5"


def test_dns_lockdown_attaches_and_detaches_doh_client_on_resolver():
    runner, applied = _make_fake_runner()
    mgr = FirewallRuleManager(runner=runner)
    resolver = UpstreamResolver(servers=["8.8.8.8"])

    lockdown = DNSLockdown(manager=mgr, resolver=resolver, apply_browser_policies=False)
    assert lockdown.enable() is True
    assert resolver.doh_client is not None
    assert "OpenGuardKids_BlockDNS_UDP53_Outbound" in applied

    lockdown.disable()
    assert resolver.doh_client is None
    assert applied == {}


def test_configure_browser_doh_policies_sets_off_and_handles_permission_error():
    fake_key = MagicMock()
    fake_key.__enter__ = MagicMock(return_value=fake_key)
    fake_key.__exit__ = MagicMock(return_value=False)

    fake_reg = MagicMock()
    fake_reg.HKEY_LOCAL_MACHINE = "HKLM"
    fake_reg.KEY_SET_VALUE = 2
    fake_reg.REG_SZ = 1
    fake_reg.CreateKeyEx.return_value = fake_key

    res = configure_browser_doh_policies(disable_doh=True, reg_module=fake_reg)
    assert res == {"chrome": True, "edge": True}
    fake_reg.CreateKeyEx.assert_any_call("HKLM", CHROME_POLICY_REG_PATH, 0, 2)
    fake_reg.CreateKeyEx.assert_any_call("HKLM", EDGE_POLICY_REG_PATH, 0, 2)
    fake_reg.SetValueEx.assert_any_call(fake_key, "DnsOverHttpsMode", 0, 1, "off")

    # PermissionError without admin rights must not crash
    fake_reg.CreateKeyEx.side_effect = PermissionError("Access denied")
    res_denied = configure_browser_doh_policies(disable_doh=True, reg_module=fake_reg)
    assert res_denied == {"chrome": False, "edge": False}
