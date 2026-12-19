"""Rule Firewall chặn DoT (TCP/853) và các IP khởi tạo DoH công cộng (TCP/UDP 443) (OGK-104)."""

from __future__ import annotations

from agent.core.firewall.rule_manager import FirewallRuleManager, FirewallRuleSpec
from agent.core.network_constants import DOH_UPSTREAM_HOST

# Cổng mạng chuẩn của giao thức DNS-over-TLS (DoT).
DOT_PORT = "853"
# Cổng HTTPS/QUIC dùng cho giao thức DNS-over-HTTPS (DoH).
DOH_PORT = "443"

# Các IP phân giải DNS thuần túy của máy chủ DoH công cộng (không chặn nhầm CDN hay trang tìm kiếm).
DOH_BOOTSTRAP_IPV4: tuple[str, ...] = (
    "8.8.8.8",
    "8.8.4.4",
    "1.1.1.1",
    "1.0.0.1",
    "9.9.9.9",
    "149.112.112.112",
)

# Các địa chỉ IPv6 của máy chủ DoH công cộng cần chặn ở TCP/UDP 443 để chống vượt rào DNS.
DOH_BOOTSTRAP_IPV6: tuple[str, ...] = (
    "2001:4860:4860::8888",
    "2001:4860:4860::8844",
    "2606:4700:4700::1111",
    "2606:4700:4700::1001",
    "2620:fe::fe",
    "2620:fe::9",
)


# Các bước:
# 1. Lọc `DOH_BOOTSTRAP_IPV4` loại trừ `trusted_doh_ip` và tạo rule chặn DoT (TCP/853) cùng rule chặn TCP/UDP 443 IPv4.
# 2. Nếu `include_ipv6=True`, lọc `DOH_BOOTSTRAP_IPV6` và bổ sung thêm rule chặn TCP/UDP 443 IPv6.
def build_doh_dot_block_specs(
    trusted_doh_ip: str = DOH_UPSTREAM_HOST,
    include_ipv6: bool = True,
) -> list[FirewallRuleSpec]:
    """Tạo danh sách rule chặn DoT (TCP/853) và IP bootstrap DoH (TCP/UDP 443).

    Ví dụ Input: trusted_doh_ip="94.140.14.14", include_ipv6=True
    Ví dụ Output: [FirewallRuleSpec(name="BlockDoT_TCP853_Outbound", ...), ...] (5 rule)
    """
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
    """Áp dụng và gỡ bỏ các rule Windows Firewall chống vượt rào qua DoT/DoH."""

    # Các bước:
    # 1. Lưu `FirewallRuleManager`, `trusted_doh_ip`, `include_ipv6` và đặt `_active = False`.
    def __init__(
        self,
        manager: FirewallRuleManager | None = None,
        trusted_doh_ip: str = DOH_UPSTREAM_HOST,
        include_ipv6: bool = True,
    ) -> None:
        """Khởi tạo DoHDoTBlocker với trình quản lý rule, IP DoH tin cậy và tùy chọn IPv6.

        Ví dụ Input: trusted_doh_ip="94.140.14.14", include_ipv6=True
        Ví dụ Output: DoHDoTBlocker(trusted_doh_ip="94.140.14.14", include_ipv6=True)
        """
        self._mgr = manager or FirewallRuleManager()
        self.trusted_doh_ip = trusted_doh_ip
        self.include_ipv6 = include_ipv6
        self._active = False

    # Các bước:
    # 1. Tạo danh sách rule chặn DoT/DoH qua `build_doh_dot_block_specs` và áp dụng bằng `self._mgr.apply(...)`.
    # 2. Cập nhật `self._active` theo kết quả áp dụng và trả về giá trị bool đó.
    def enable(self) -> bool:
        """Bật toàn bộ các rule chặn DoT/DoH trên Windows Firewall.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: True (nếu áp dụng thành công)
        """
        ok = self._mgr.apply(
            build_doh_dot_block_specs(
                trusted_doh_ip=self.trusted_doh_ip,
                include_ipv6=self.include_ipv6,
            )
        )
        self._active = ok
        return ok

    # Các bước:
    # 1. Duyệt toàn bộ rule từ `build_doh_dot_block_specs` và gọi `self._mgr.delete_rule(spec.full_name)`.
    # 2. Đặt lại `self._active = False`.
    def disable(self) -> None:
        """Gỡ toàn bộ các rule chặn DoT/DoH đã tạo khỏi Windows Firewall.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        for spec in build_doh_dot_block_specs(
            trusted_doh_ip=self.trusted_doh_ip,
            include_ipv6=self.include_ipv6,
        ):
            self._mgr.delete_rule(spec.full_name)
        self._active = False
