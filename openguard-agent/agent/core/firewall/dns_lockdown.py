"""Khóa cổng DNS 53 chiều đi, tắt DoH trình duyệt qua Registry và chuyển upstream sang DoH."""

from __future__ import annotations

import sys
from typing import Any

from agent.core.dns_proxy.doh_upstream import DoHUpstreamClient
from agent.core.firewall.rule_manager import FirewallRuleManager, FirewallRuleSpec
from agent.core.logger import get_logger
from agent.core.network_constants import DOH_UPSTREAM_HOST, DOH_UPSTREAM_PORT, HTTPS_API_PORT

logger = get_logger("firewall.dns_lockdown")

# Đường dẫn Registry HKLM cấu hình chính sách tắt DoH trên trình duyệt Google Chrome.
CHROME_POLICY_REG_PATH = r"SOFTWARE\Policies\Google\Chrome"
# Đường dẫn Registry HKLM cấu hình chính sách tắt DoH trên trình duyệt Microsoft Edge.
EDGE_POLICY_REG_PATH = r"SOFTWARE\Policies\Microsoft\Edge"


# Các bước:
# 1. Tạo danh sách rule Firewall cho phép DoH tới `trusted_doh_ip` (TCP/443) và chặn toàn bộ UDP/TCP cổng 53 chiều đi.
# 2. Nếu có `trusted_server_ip`, chèn thêm rule cho phép TCP/`HTTPS_API_PORT` tới Server ở đầu danh sách.
def build_dns_lockdown_specs(
    trusted_doh_ip: str = DOH_UPSTREAM_HOST,
    trusted_server_ip: str | None = None,
) -> list[FirewallRuleSpec]:
    """Tạo danh sách rule Firewall chặn UDP/TCP 53 chiều đi và cho phép Trusted DoH/Server.

    Lưu ý: Vì ``netsh`` ưu tiên Explicit Block hơn Explicit Allow trên bộ lọc trùng nhau,
    lưu lượng UDP/TCP 53 ra ngoài bị chặn toàn cục trong khi Agent phân giải qua
    ``DoHUpstreamClient`` (TLS/443 tới ``trusted_doh_ip``).

    Ví dụ Input: trusted_doh_ip="94.140.14.14", trusted_server_ip="192.168.1.10"
    Ví dụ Output: [FirewallRuleSpec(name="AllowTrustedServer_TCP8443", ...), ...]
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


# Các bước:
# 1. Xác định module Registry (`winreg` trên Windows nếu `reg_module` chưa truyền vào).
# 2. Mở/tạo khóa HKLM cho Chrome và Edge, ghi `DnsOverHttpsMode="off"` khi `disable_doh=True` hoặc xóa giá trị khi `False`.
def configure_browser_doh_policies(
    disable_doh: bool = True,
    reg_module: Any = None,
) -> dict[str, bool]:
    """Thiết lập hoặc gỡ giá trị ``DnsOverHttpsMode='off'`` trong Registry HKLM cho Chrome/Edge.

    Ví dụ Input: disable_doh=True
    Ví dụ Output: {"chrome": True, "edge": True}
    """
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
    """Áp dụng khóa cổng DNS 53 trên Firewall và chuyển upstream DNS Proxy sang DoH RFC 8484."""

    # Các bước:
    # 1. Gán `FirewallRuleManager`, `resolver` và khởi tạo `DoHUpstreamClient` trỏ tới `trusted_doh_ip`.
    # 2. Lưu cấu hình `trusted_doh_ip`, `trusted_server_ip`, `apply_browser_policies` và các cờ trạng thái ban đầu.
    def __init__(
        self,
        manager: FirewallRuleManager | None = None,
        resolver: Any = None,
        doh_client: DoHUpstreamClient | None = None,
        trusted_doh_ip: str = DOH_UPSTREAM_HOST,
        trusted_server_ip: str | None = None,
        apply_browser_policies: bool = True,
    ) -> None:
        """Khởi tạo bộ khóa DNS với trình quản lý Firewall, resolver và cấu hình DoH tin cậy.

        Ví dụ Input: trusted_doh_ip="94.140.14.14", apply_browser_policies=True
        Ví dụ Output: DNSLockdown(trusted_doh_ip="94.140.14.14", ...)
        """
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

    # Các bước:
    # 1. Dựng danh sách rule khóa DNS 53 và áp dụng qua `self._mgr.apply(specs)`.
    # 2. Nếu thành công, gắn `self.doh_client` vào `self.resolver` (nếu chưa có) và tắt DoH trình duyệt qua Registry nếu được bật.
    def enable(self) -> bool:
        """Áp dụng các rule khóa DNS 53, gắn DoH client cho resolver và tắt DoH trình duyệt.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: True (nếu áp dụng rule thành công)
        """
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

    # Các bước:
    # 1. Duyệt các rule khóa DNS 53 đã tạo và xóa từng rule khỏi Firewall.
    # 2. Gỡ `doh_client` khỏi `self.resolver` (nếu đã gắn trước đó), khôi phục Registry trình duyệt và tắt cờ `_active`.
    def disable(self) -> None:
        """Gỡ các rule khóa DNS 53, xóa cấu hình DoH trình duyệt và tách DoH client khỏi resolver.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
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
