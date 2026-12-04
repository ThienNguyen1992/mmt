"""DNS port 53 outbound lockdown + browser DoH Registry policy & DoH upstream switch (OGK-103)."""

from __future__ import annotations

import sys
from typing import Any

from shared.network_constants import DOH_UPSTREAM_HOST, DOH_UPSTREAM_PORT, HTTPS_API_PORT

from agent.core.dns_proxy.doh_upstream import DoHUpstreamClient
from agent.core.firewall.rule_manager import FirewallRuleManager, FirewallRuleSpec
from agent.core.logger import get_logger

logger = get_logger("firewall.dns_lockdown")

CHROME_POLICY_REG_PATH = r"SOFTWARE\Policies\Google\Chrome"
EDGE_POLICY_REG_PATH = r"SOFTWARE\Policies\Microsoft\Edge"


def build_dns_lockdown_specs(
    trusted_doh_ip: str = DOH_UPSTREAM_HOST,
    trusted_server_ip: str | None = None,
) -> list[FirewallRuleSpec]:
    """Build outbound DNS block specs (v4+v6) plus explicit Trusted DoH/Server allow rules.

    Note: Because Windows ``netsh`` Explicit Block overrides Explicit Allow on overlapping
    filters, outbound UDP/TCP 53 is blocked globally while the Agent resolves upstream via
    ``DoHUpstreamClient`` over TLS/443 to ``trusted_doh_ip``.
    """
    specs = [
        FirewallRuleSpec(
            name="AllowTrustedDoH_TCP443",
            direction="out",
            action="allow",
            protocol="TCP",
            remote_port=str(DOH_UPSTREAM_PORT),
            remote_ip=trusted_doh_ip,
            description="Cho phep Agent DoH RFC 8484 toi Trusted DoH Upstream",
        ),
        FirewallRuleSpec(
            name="BlockDNS_UDP53_Outbound",
            direction="out",
            action="block",
            protocol="UDP",
            remote_port="53",
            description="Chan moi DNS UDP/53 ra ngoai (ep qua 127.0.0.1:53)",
        ),
        FirewallRuleSpec(
            name="BlockDNS_TCP53_Outbound",
            direction="out",
            action="block",
            protocol="TCP",
            remote_port="53",
            description="Chan moi DNS TCP/53 ra ngoai (ep qua 127.0.0.1:53)",
        ),
    ]
    if trusted_server_ip:
        specs.insert(
            0,
            FirewallRuleSpec(
                name="AllowTrustedServer_TCP8443",
                direction="out",
                action="allow",
                protocol="TCP",
                remote_port=str(HTTPS_API_PORT),
                remote_ip=trusted_server_ip,
                description="Cho phep Agent giao tiep Server TLS 1.2+ 8443",
            ),
        )
    return specs


def configure_browser_doh_policies(
    disable_doh: bool = True,
    reg_module: Any = None,
) -> dict[str, bool]:
    """Set or clear ``DnsOverHttpsMode='off'`` for Chrome/Edge under HKLM Policies."""
    results = {"chrome": False, "edge": False}
    if reg_module is None:
        if sys.platform != "win32":
            return results
        import winreg

        reg_module = winreg

    targets = (("chrome", CHROME_POLICY_REG_PATH), ("edge", EDGE_POLICY_REG_PATH))
    for label, subkey in targets:
        try:
            key = reg_module.CreateKeyEx(
                reg_module.HKEY_LOCAL_MACHINE,
                subkey,
                0,
                reg_module.KEY_SET_VALUE,
            )
            with key:
                if disable_doh:
                    reg_module.SetValueEx(key, "DnsOverHttpsMode", 0, reg_module.REG_SZ, "off")
                else:
                    try:
                        reg_module.DeleteValue(key, "DnsOverHttpsMode")
                    except FileNotFoundError:
                        pass
            results[label] = True
        except OSError as exc:
            logger.debug("Khong the cap nhat policy DoH cho %s: %s", label, exc)
            results[label] = False
    return results


class DNSLockdown:
    """Enforces DNS port 53 lockdown and switches DNS Proxy upstream to RFC 8484 DoH."""

    def __init__(
        self,
        manager: FirewallRuleManager | None = None,
        resolver: Any = None,
        doh_client: DoHUpstreamClient | None = None,
        trusted_doh_ip: str = DOH_UPSTREAM_HOST,
        trusted_server_ip: str | None = None,
        apply_browser_policies: bool = True,
    ) -> None:
        self._mgr = manager or FirewallRuleManager()
        self.resolver = resolver
        self.doh_client = doh_client or DoHUpstreamClient(
            endpoint_url=f"https://{trusted_doh_ip}/dns-query"
        )
        self.trusted_doh_ip = trusted_doh_ip
        self.trusted_server_ip = trusted_server_ip
        self.apply_browser_policies = apply_browser_policies
        self._active = False
        self._attached_doh = False

    def enable(self) -> bool:
        """Apply DNS lockdown firewall rules and attach DoH client to UpstreamResolver."""
        specs = build_dns_lockdown_specs(
            trusted_doh_ip=self.trusted_doh_ip,
            trusted_server_ip=self.trusted_server_ip,
        )
        ok = self._mgr.apply(specs)
        self._active = ok
        if ok:
            if self.resolver is not None and getattr(self.resolver, "doh_client", None) is None:
                self.resolver.doh_client = self.doh_client
                self._attached_doh = True
            if self.apply_browser_policies:
                configure_browser_doh_policies(disable_doh=True)
        return ok

    def disable(self) -> None:
        """Remove lockdown rules, clear browser DoH overrides, and detach DoH client."""
        for spec in build_dns_lockdown_specs(
            trusted_doh_ip=self.trusted_doh_ip,
            trusted_server_ip=self.trusted_server_ip,
        ):
            self._mgr.delete_rule(spec.full_name)
        if self._attached_doh and self.resolver is not None:
            self.resolver.doh_client = None
            self._attached_doh = False
        if self.apply_browser_policies:
            configure_browser_doh_policies(disable_doh=False)
        self._active = False
