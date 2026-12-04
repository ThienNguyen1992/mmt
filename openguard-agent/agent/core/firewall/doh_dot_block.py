"""Firewall rules blocking DoT (TCP/853) and public DoH bootstrap IPs (TCP/UDP 443) (OGK-104)."""

from __future__ import annotations

from shared.network_constants import DOH_UPSTREAM_HOST

from agent.core.firewall.rule_manager import FirewallRuleManager, FirewallRuleSpec

DOT_PORT = "853"
DOH_PORT = "443"

# Pure DNS resolver IPs for public DoH endpoints (does not block CDN/search websites).
DOH_BOOTSTRAP_IPV4: tuple[str, ...] = (
    "8.8.8.8",
    "8.8.4.4",
    "1.1.1.1",
    "1.0.0.1",
    "9.9.9.9",
    "149.112.112.112",
)

DOH_BOOTSTRAP_IPV6: tuple[str, ...] = (
    "2001:4860:4860::8888",
    "2001:4860:4860::8844",
    "2606:4700:4700::1111",
    "2606:4700:4700::1001",
    "2620:fe::fe",
    "2620:fe::9",
)


def build_doh_dot_block_specs(
    trusted_doh_ip: str = DOH_UPSTREAM_HOST,
    include_ipv6: bool = True,
) -> list[FirewallRuleSpec]:
    """Build outbound block rules for DoT (TCP/853) and DoH bootstrap IPs (TCP/UDP 443)."""
    ipv4_targets = [ip for ip in DOH_BOOTSTRAP_IPV4 if ip != trusted_doh_ip]
    ipv4_csv = ",".join(ipv4_targets)

    specs: list[FirewallRuleSpec] = [
        FirewallRuleSpec(
            name="BlockDoT_TCP853_Outbound",
            direction="out",
            action="block",
            protocol="TCP",
            remote_port=DOT_PORT,
            description="Chan DNS-over-TLS (DoT TCP/853) toan cuc",
        ),
        FirewallRuleSpec(
            name="BlockDoH_TCP443_BootstrapV4",
            direction="out",
            action="block",
            protocol="TCP",
            remote_port=DOH_PORT,
            remote_ip=ipv4_csv,
            description="Chan DoH bootstrap IPs (TCP/443 IPv4)",
        ),
        FirewallRuleSpec(
            name="BlockDoH_UDP443_BootstrapV4",
            direction="out",
            action="block",
            protocol="UDP",
            remote_port=DOH_PORT,
            remote_ip=ipv4_csv,
            description="Chan DoH QUIC/HTTP3 bootstrap IPs (UDP/443 IPv4)",
        ),
    ]

    if include_ipv6:
        ipv6_targets = [ip for ip in DOH_BOOTSTRAP_IPV6 if ip != trusted_doh_ip]
        ipv6_csv = ",".join(ipv6_targets)
        specs.extend(
            [
                FirewallRuleSpec(
                    name="BlockDoH_TCP443_BootstrapV6",
                    direction="out",
                    action="block",
                    protocol="TCP",
                    remote_port=DOH_PORT,
                    remote_ip=ipv6_csv,
                    description="Chan DoH bootstrap IPs (TCP/443 IPv6)",
                ),
                FirewallRuleSpec(
                    name="BlockDoH_UDP443_BootstrapV6",
                    direction="out",
                    action="block",
                    protocol="UDP",
                    remote_port=DOH_PORT,
                    remote_ip=ipv6_csv,
                    description="Chan DoH QUIC/HTTP3 bootstrap IPs (UDP/443 IPv6)",
                ),
            ]
        )

    return specs


class DoHDoTBlocker:
    """Applies and tears down DoT/DoH anti-bypass Windows Firewall rules."""

    def __init__(
        self,
        manager: FirewallRuleManager | None = None,
        trusted_doh_ip: str = DOH_UPSTREAM_HOST,
        include_ipv6: bool = True,
    ) -> None:
        self._mgr = manager or FirewallRuleManager()
        self.trusted_doh_ip = trusted_doh_ip
        self.include_ipv6 = include_ipv6
        self._active = False

    def enable(self) -> bool:
        ok = self._mgr.apply(
            build_doh_dot_block_specs(
                trusted_doh_ip=self.trusted_doh_ip,
                include_ipv6=self.include_ipv6,
            )
        )
        self._active = ok
        return ok

    def disable(self) -> None:
        for spec in build_doh_dot_block_specs(
            trusted_doh_ip=self.trusted_doh_ip,
            include_ipv6=self.include_ipv6,
        ):
            self._mgr.delete_rule(spec.full_name)
        self._active = False
