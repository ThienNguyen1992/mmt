"""Worker quản lý vòng đời DNSProxyServer và chuyển hướng/khôi phục DNS hệ điều hành an toàn."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from typing import Any

from agent.core.dns_proxy.netsh_config import (
    LOCALHOST_DNS_V6,
    flush_os_dns_cache,
    get_active_interface_name,
    recover_dns_from_backup_if_needed,
    restore_dns,
    set_dns_to_localhost,
)
from agent.core.dns_proxy.policy_bridge import DNSPolicyBridge
from agent.core.dns_proxy.server import DNSProxyServer
from agent.core.dns_proxy.upstream_resolver import UpstreamResolver
from agent.core.logger import get_logger

logger = get_logger("dns.worker")

# Chu kỳ (giây) kiểm tra luật chặn/khóa máy có thay đổi để xóa cache DNS của Windows.
RULE_WATCH_INTERVAL_SEC = 2.0


class DNSProxyWorker:
    """Điều phối khởi chạy/dừng DNSProxyServer và trỏ/khôi phục DNS của card mạng Windows."""

    # Các bước thực hiện:
    # 1. Lưu runtime, host, port, configure_os_dns, tạo DNSPolicyBridge và DNSProxyServer cho IPv4.
    # 2. Nếu listen_ipv6 bật (mặc định theo configure_os_dns), tạo thêm DNSProxyServer cho ::1 dùng chung resolver/sinkhole/policy_bridge.
    # 3. Khởi tạo các hàm callback (_flush_fn, _browser_policy_fn) và biến theo dõi card mạng/luồng theo dõi luật.
    def __init__(
        self,
        runtime: Any,
        host: str = "127.0.0.1",
        port: int = 53,
        configure_os_dns: bool = True,
        resolver: UpstreamResolver | None = None,
        listen_ipv6: bool | None = None,
        flush_fn: Callable[[], bool] | None = None,
        browser_policy_fn: Callable[[bool], Any] | None = None,
    ) -> None:
        """Khởi tạo DNSProxyWorker với runtime, địa chỉ lắng nghe và cờ cấu hình DNS hệ thống.

        Ví dụ Input: runtime=agent_runtime, host="127.0.0.1", port=53, configure_os_dns=True
        Ví dụ Output: DNSProxyWorker(host="127.0.0.1", port=53, ...)
        """
        self.runtime = runtime
        self.host = host
        self.port = int(port)
        self.configure_os_dns = configure_os_dns
        self.bridge = DNSPolicyBridge(runtime=runtime)
        server_domain = (getattr(runtime, "config", None) or {}).get("server_host")
        self.server = DNSProxyServer(
            host=self.host,
            port=self.port,
            resolver=resolver,
            policy_bridge=self.bridge,
            server_domain=server_domain,
        )
        # Windows được trỏ DNS IPv6 về ::1, nên proxy phải nghe cả [::1]:53 (dùng chung
        # resolver/sinkhole) để truy vấn qua IPv6 cũng bị lọc thay vì bị lỗi hoặc né proxy.
        if listen_ipv6 is None:
            listen_ipv6 = configure_os_dns
        self.server_v6: DNSProxyServer | None = (
            DNSProxyServer(
                host=LOCALHOST_DNS_V6,
                port=self.port,
                resolver=self.server.resolver,
                sinkhole=self.server.sinkhole,
                policy_bridge=self.bridge,
                category_map=self.server._category_map,
                server_domain=server_domain,
            )
            if listen_ipv6
            else None
        )
        self._flush_fn = flush_fn or flush_os_dns_cache
        self._browser_policy_fn = browser_policy_fn
        self._iface_name: str | None = None
        self._original_servers: list[str] = []
        self._watch_stop = threading.Event()
        self._watch_thread: threading.Thread | None = None
        self._last_rules_key: str | None = None

    # Các bước thực hiện:
    # 1. Nếu configure_os_dns=True, thử khôi phục backup DNS từ phiên chạy trước nếu còn sót.
    # 2. Khởi chạy listener IPv4 và thử khởi chạy listener IPv6 (bỏ qua server_v6 nếu bind lỗi).
    # 3. Nếu configure_os_dns=True, tìm card mạng đang hoạt động để trỏ DNS về loopback, tắt DoH trình duyệt, xóa cache DNS Windows và bật luồng theo dõi luật.
    def start(self) -> None:
        """Khôi phục backup DNS cũ (nếu có), bật DNSProxyServer và trỏ DNS card mạng về loopback.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        if self.configure_os_dns:
            try:
                recover_dns_from_backup_if_needed()
            except Exception as exc:
                logger.warning("Khôi phục backup DNS cũ thất bại: %s", exc)

        self.server.start()
        if self.server_v6 is not None:
            try:
                self.server_v6.start()
            except RuntimeError as exc:
                logger.warning("Không nghe được DNS IPv6 [::1]:%s: %s", self.port, exc)
                self.server_v6 = None

        if self.configure_os_dns:
            try:
                iface = get_active_interface_name()
                if iface:
                    self._iface_name = iface
                    self._original_servers = set_dns_to_localhost(iface)
                else:
                    logger.error("Không tìm thấy card mạng có gateway để trỏ DNS về proxy")
            except Exception as exc:
                self._stop_servers()
                raise RuntimeError(f"Không thể cấu hình DNS sang loopback: {exc}") from exc
            self._set_browser_doh(disabled=True)
            # Xóa các bản ghi Windows đã cache từ trước khi Agent chạy (vẫn còn hạn TTL)
            self._flush_fn()
            self._start_rule_watcher()

    # Các bước thực hiện:
    # 1. Chọn hàm cấu hình DoH trình duyệt (_browser_policy_fn hoặc mặc định configure_browser_doh_policies).
    # 2. Gọi hàm với tham số disabled và ghi warning nếu phát sinh ngoại lệ.
    def _set_browser_doh(self, disabled: bool) -> None:
        """Tắt/bật lại DoH (Secure DNS) của Chrome/Edge để trình duyệt không né DNS Proxy.

        Ví dụ Input: disabled=True
        Ví dụ Output: None (ghi DnsOverHttpsMode="off" vào HKLM Policies)
        """
        try:
            fn = self._browser_policy_fn
            if fn is None:
                from agent.core.firewall.dns_lockdown import configure_browser_doh_policies

                fn = configure_browser_doh_policies
            fn(disabled)
        except Exception as exc:
            logger.warning("Không cập nhật được policy DoH của trình duyệt: %s", exc)

    # Các bước thực hiện:
    # 1. Lấy domain_rules, cờ fail_mode từ server và trạng thái khóa máy từ bridge.
    # 2. Tuần tự hóa thành chuỗi JSON đã sắp xếp khóa để so sánh thay đổi.
    def _rules_key(self) -> str:
        """Tạo khóa đại diện cho luật lọc tên miền và trạng thái khóa máy hiện tại.

        Ví dụ Input: Không có tham số
        Ví dụ Output: '[{"custom_blocked_domains": ["dotabuff.com"], ...}, false, false]'
        """
        rules, fail_mode = self.server._get_domain_rules()
        return json.dumps([rules, bool(fail_mode), self.bridge.is_locked()], sort_keys=True)

    # Các bước thực hiện:
    # 1. Lấy khóa luật hiện tại qua _rules_key (trả về False nếu lỗi).
    # 2. Nếu là lần đầu (_last_rules_key is None) thì lưu mốc và trả về False; nếu giống mốc cũ thì trả về False.
    # 3. Cập nhật _last_rules_key, gọi _flush_fn() xóa cache DNS Windows và trả về True.
    def check_rules_changed(self) -> bool:
        """Xóa cache DNS Windows khi luật chặn, Fail-Mode hoặc trạng thái khóa máy thay đổi.

        Ví dụ Input: Không có tham số (phụ huynh vừa thêm "dotabuff.com")
        Ví dụ Output: True (đã gọi ``ipconfig /flushdns``)
        """
        try:
            key = self._rules_key()
        except Exception as exc:
            logger.debug("Không đọc được luật DNS hiện tại: %s", exc)
            return False
        if self._last_rules_key is None:
            self._last_rules_key = key
            return False
        if key == self._last_rules_key:
            return False
        self._last_rules_key = key
        logger.info("Luật DNS/khóa máy vừa thay đổi -> xóa cache DNS Windows")
        self._flush_fn()
        return True

    # Các bước thực hiện:
    # 1. Xóa cờ dừng _watch_stop và gọi check_rules_changed() để ghi nhận mốc luật ban đầu.
    # 2. Khởi chạy luồng nền daemon _loop định kỳ gọi check_rules_changed() mỗi RULE_WATCH_INTERVAL_SEC giây.
    def _start_rule_watcher(self) -> None:
        """Chạy luồng nền theo dõi thay đổi luật chặn để xóa cache DNS ngay khi cần.

        Ví dụ Input: Không có tham số
        Ví dụ Output: None
        """
        self._watch_stop.clear()
        self.check_rules_changed()

        # Các bước thực hiện:
        # 1. Chờ theo chu kỳ RULE_WATCH_INTERVAL_SEC và gọi check_rules_changed() cho đến khi _watch_stop được bật.
        def _loop() -> None:
            while not self._watch_stop.wait(RULE_WATCH_INTERVAL_SEC):
                self.check_rules_changed()

        self._watch_thread = threading.Thread(target=_loop, name="dns-rule-watch", daemon=True)
        self._watch_thread.start()

    # Các bước thực hiện:
    # 1. Gọi stop() trên listener IPv4 và trên listener IPv6 (nếu có).
    def _stop_servers(self) -> None:
        """Dừng cả listener IPv4 và IPv6 của DNS Proxy.

        Ví dụ Input: Không có tham số
        Ví dụ Output: None
        """
        self.server.stop()
        if self.server_v6 is not None:
            self.server_v6.stop()

    # Các bước thực hiện:
    # 1. Dừng luồng theo dõi luật (_watch_stop, join _watch_thread) và tắt các máy chủ DNS qua _stop_servers.
    # 2. Nếu configure_os_dns=True, khôi phục DNS gốc cho card mạng (hoặc từ backup), bật lại DoH trình duyệt và xóa cache DNS Windows.
    def stop(self) -> None:
        """Dừng DNSProxyServer và khôi phục lại máy chủ DNS gốc cho card mạng Windows.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        self._watch_stop.set()
        if self._watch_thread is not None:
            self._watch_thread.join(timeout=3.0)
            self._watch_thread = None
        self._stop_servers()
        if self.configure_os_dns:
            try:
                if self._iface_name:
                    restore_dns(self._iface_name, self._original_servers)
                    self._iface_name = None
                else:
                    recover_dns_from_backup_if_needed()
            except Exception as exc:
                logger.warning("Khôi phục DNS gốc khi dừng thất bại: %s", exc)
            self._set_browser_doh(disabled=False)
            self._flush_fn()
