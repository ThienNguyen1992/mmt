"""Client DNS-over-HTTPS (DoH) chuẩn RFC 8484 giải quyết xung đột Firewall Block>Allow (OGK-103)."""

from __future__ import annotations

import ssl
import urllib.request

from agent.core.logger import get_logger
from agent.core.network_constants import DOH_UPSTREAM_HOST

logger = get_logger("dns.doh_upstream")
# URL mặc định của máy chủ DoH tin cậy để gửi truy vấn DNS qua HTTPS POST.
DEFAULT_DOH_URL = f"https://{DOH_UPSTREAM_HOST}/dns-query"
# Giá trị header HTTP Host gửi kèm yêu cầu DoH khi kết nối trực tiếp tới IP.
DEFAULT_DOH_HOST_HEADER = "dns.adguard-dns.com"


class DoHUpstreamClient:
    """Gửi truy vấn DNS thô theo RFC 1035 qua HTTPS POST (TLS 1.2+, TCP/443) chuẩn RFC 8484."""

    # Các bước thực hiện:
    # 1. Lưu URL đích, Host header và giá trị timeout kiểu float.
    # 2. Tạo SSLContext mặc định (kèm ca_cert_path nếu được truyền vào).
    # 3. Giới hạn phiên bản TLS tối thiểu là TLS 1.2.
    def __init__(
        self,
        endpoint_url: str = DEFAULT_DOH_URL,
        host_header: str = DEFAULT_DOH_HOST_HEADER,
        timeout: float = 3.0,
        ca_cert_path: str | None = None,
    ) -> None:
        """Khởi tạo DoH client với URL đích, Host header, timeout và cấu hình TLS 1.2+.

        Ví dụ Input: endpoint_url="https://94.140.14.14/dns-query", timeout=3.0
        Ví dụ Output: DoHUpstreamClient(endpoint_url="https://94.140.14.14/dns-query", ...)
        """
        self.endpoint_url = endpoint_url
        self.host_header = host_header
        self.timeout = float(timeout)
        self._ctx = (
            ssl.create_default_context(cafile=ca_cert_path)
            if ca_cert_path
            else ssl.create_default_context()
        )
        self._ctx.minimum_version = ssl.TLSVersion.TLSv1_2

    # Các bước thực hiện:
    # 1. Tạo HTTP POST request tới endpoint_url với dữ liệu query_bytes và các header DNS-over-HTTPS + Host.
    # 2. Mở kết nối HTTPS qua urllib.request.urlopen với timeout và SSLContext đã cấu hình.
    # 3. Nếu mã trạng thái HTTP là 200, đọc payload và trả về nếu độ dài >= 12 byte; ngược lại ghi warning nếu lỗi và trả về None.
    def resolve(self, query_bytes: bytes) -> bytes | None:
        """Gửi POST gói tin DNS thô qua TLS 1.2+ và trả về gói tin DNS phản hồi thô.

        Ví dụ Input: query_bytes=b"\\x124\\x01\\x00..."
        Ví dụ Output: b"\\x124\\x81\\x80..." (hoặc None nếu lỗi kết nối/HTTP)
        """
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
