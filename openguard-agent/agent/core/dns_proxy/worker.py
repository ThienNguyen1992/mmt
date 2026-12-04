"""DNSProxyWorker orchestrating DNSProxyServer lifecycle and crash-safe OS DNS hijack."""

from __future__ import annotations

from typing import Any

from agent.core.dns_proxy.netsh_config import (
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


class DNSProxyWorker:
    """Manages DNSProxyServer startup/shutdown and Windows NIC DNS redirect/restore."""

    def __init__(
        self,
        runtime: Any,
        host: str = "127.0.0.1",
        port: int = 53,
        configure_os_dns: bool = True,
        resolver: UpstreamResolver | None = None,
    ) -> None:
        self.runtime = runtime
        self.host = host
        self.port = int(port)
        self.configure_os_dns = configure_os_dns
        self.bridge = DNSPolicyBridge(runtime=runtime)
        self.server = DNSProxyServer(
            host=self.host,
            port=self.port,
            resolver=resolver,
            policy_bridge=self.bridge,
        )
        self._iface_name: str | None = None
        self._original_servers: list[str] = []

    def start(self) -> None:
        if self.configure_os_dns:
            try:
                recover_dns_from_backup_if_needed()
            except Exception as exc:
                logger.warning("Khôi phục backup DNS cũ thất bại: %s", exc)

        self.server.start()

        if self.configure_os_dns:
            try:
                iface = get_active_interface_name()
                if iface:
                    self._iface_name = iface
                    self._original_servers = set_dns_to_localhost(iface)
            except Exception as exc:
                self.server.stop()
                raise RuntimeError(f"Không thể cấu hình DNS sang loopback: {exc}") from exc

    def stop(self) -> None:
        self.server.stop()
        if self.configure_os_dns:
            try:
                if self._iface_name:
                    restore_dns(self._iface_name, self._original_servers)
                    self._iface_name = None
                else:
                    recover_dns_from_backup_if_needed()
            except Exception as exc:
                logger.warning("Khôi phục DNS gốc khi dừng thất bại: %s", exc)
