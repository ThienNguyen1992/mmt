"""RFC 8484 DNS-over-HTTPS (DoH) upstream client solving Firewall Block>Allow (OGK-103)."""

from __future__ import annotations

import ssl
import urllib.request

from shared.network_constants import DOH_UPSTREAM_HOST

from agent.core.logger import get_logger

logger = get_logger("dns.doh_upstream")
DEFAULT_DOH_URL = f"https://{DOH_UPSTREAM_HOST}/dns-query"
DEFAULT_DOH_HOST_HEADER = "dns.adguard-dns.com"


class DoHUpstreamClient:
    """Send RFC 1035 wire queries inside HTTPS POST (TLS 1.2+, TCP/443) per RFC 8484."""

    def __init__(
        self,
        endpoint_url: str = DEFAULT_DOH_URL,
        host_header: str = DEFAULT_DOH_HOST_HEADER,
        timeout: float = 3.0,
        ca_cert_path: str | None = None,
    ) -> None:
        self.endpoint_url = endpoint_url
        self.host_header = host_header
        self.timeout = float(timeout)
        self._ctx = (
            ssl.create_default_context(cafile=ca_cert_path)
            if ca_cert_path
            else ssl.create_default_context()
        )
        self._ctx.minimum_version = ssl.TLSVersion.TLSv1_2

    def resolve(self, query_bytes: bytes) -> bytes | None:
        """POST raw DNS query wire bytes over TLS 1.2+ and return raw DNS response bytes."""
        req = urllib.request.Request(
            self.endpoint_url,
            data=query_bytes,
            method="POST",
            headers={
                "Content-Type": "application/dns-message",
                "Accept": "application/dns-message",
                "Host": self.host_header,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ctx) as resp:
                if getattr(resp, "status", 0) == 200:
                    payload = resp.read()
                    return payload if len(payload) >= 12 else None
        except Exception as exc:
            logger.warning("DoH upstream lỗi (%s): %s", self.endpoint_url, exc)
        return None
