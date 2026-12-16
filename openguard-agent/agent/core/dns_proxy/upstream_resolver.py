"""Bộ phân giải DNS upstream an toàn luồng (LRU cache, kiểm tra TxnID, TCP/53 và hook DoH)."""

from __future__ import annotations

import socket
import struct
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass

from agent.core.dns_proxy.dns_packet import (
    FLAG_TC,
    DNSParseError,
    parse_full_message,
    set_transaction_id,
)
from agent.core.logger import get_logger

logger = get_logger("dns.upstream")
# Danh sách máy chủ DNS upstream công cộng mặc định (Cloudflare, Google).
UPSTREAM_SERVERS = ["1.1.1.1", "8.8.8.8"]
# Số lượng bản ghi DNS tối đa lưu trong bộ nhớ đệm LRU.
MAX_CACHE_SIZE = 2048
# Thời gian sống (TTL) tối đa được phép giữ trong cache tính bằng giây.
MAX_CACHE_TTL_SEC = 300


@dataclass
class CacheEntry:
    """Một mục lưu trữ trong cache DNS gồm gói phản hồi thô và mốc hết hạn."""

    raw_response: bytes
    expire_at: float


class UpstreamResolver:
    """Chuyển tiếp truy vấn DNS hợp lệ ra upstream hoặc DoH kèm bộ nhớ đệm LRU an toàn luồng."""

    # Các bước thực hiện:
    # 1. Lưu danh sách máy chủ upstream (mặc định UPSTREAM_SERVERS), timeout, doh_client, upstream_port và max_cache_size.
    # 2. Khởi tạo bộ nhớ đệm OrderedDict và khóa threading.Lock.
    def __init__(
        self,
        servers: list[str] | None = None,
        timeout: float = 2.0,
        doh_client=None,
        upstream_port: int = 53,
        max_cache_size: int = MAX_CACHE_SIZE,
    ) -> None:
        """Khởi tạo bộ phân giải upstream với server, timeout, DoH client và kích thước cache.

        Ví dụ Input: servers=["1.1.1.1"], timeout=2.0, max_cache_size=2048
        Ví dụ Output: UpstreamResolver(servers=["1.1.1.1"], ...)
        """
        self.servers = list(servers) if servers else list(UPSTREAM_SERVERS)
        self.timeout = float(timeout)
        self.doh_client = doh_client  # gắn ở E11 (OGK-103) khi firewall chặn UDP/53
        self.upstream_port = int(upstream_port)
        self.max_cache_size = max(1, int(max_cache_size))
        self._cache: OrderedDict[tuple[str, int], CacheEntry] = OrderedDict()
        self._lock = threading.Lock()

    # Các bước thực hiện:
    # 1. Chuẩn hóa khóa (qname, qtype) và tra cứu trong _cache dưới khóa _lock.
    # 2. Nếu không thấy hoặc đã quá hạn expire_at thì xóa mục (nếu có) và trả về None.
    # 3. Đưa mục lên cuối OrderedDict (LRU) và trả về gói phản hồi đã thay txn_id.
    def get_cached(self, qname: str, qtype: int, txn_id: int) -> bytes | None:
        """Tìm phản hồi DNS còn hạn trong cache LRU và thay thế Transaction ID khớp truy vấn.

        Ví dụ Input: qname="example.com", qtype=1, txn_id=0x5678
        Ví dụ Output: b"\\x56\\x78\\x81\\x80..." (hoặc None nếu miss/hết hạn)
        """
        key = (qname.rstrip(".").lower(), qtype)
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                return None
            if time.monotonic() >= entry.expire_at:
                del self._cache[key]
                return None
            self._cache.move_to_end(key)
            return set_transaction_id(entry.raw_response, txn_id)

    # Các bước thực hiện:
    # 1. Phân tích raw_response để lấy min_ttl (mặc định 60 nếu lỗi parse) và kẹp trong khoảng 5..MAX_CACHE_TTL_SEC.
    # 2. Dưới khóa _lock, lưu CacheEntry vào _cache, đẩy lên cuối LRU và loại bỏ phần tử cũ nhất nếu vượt max_cache_size.
    def store_cache(self, qname: str, qtype: int, raw_response: bytes) -> None:
        """Lưu gói phản hồi DNS vào cache LRU theo TTL nhỏ nhất (giới hạn 5s..MAX_CACHE_TTL_SEC).

        Ví dụ Input: qname="example.com", qtype=1, raw_response=b"..."
        Ví dụ Output: None
        """
        try:
            ttl = parse_full_message(raw_response).min_ttl(default=60)
        except DNSParseError:
            ttl = 60
        ttl = max(5, min(ttl, MAX_CACHE_TTL_SEC))
        key = (qname.rstrip(".").lower(), qtype)
        with self._lock:
            self._cache[key] = CacheEntry(raw_response, time.monotonic() + ttl)
            self._cache.move_to_end(key)
            while len(self._cache) > self.max_cache_size:
                self._cache.popitem(last=False)

    # Các bước thực hiện:
    # 1. Xóa toàn bộ các phần tử trong _cache dưới khóa _lock.
    def clear_cache(self) -> None:
        """Xóa toàn bộ các mục DNS đang lưu trong bộ nhớ đệm LRU.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        with self._lock:
            self._cache.clear()

    # Các bước thực hiện:
    # 1. Kiểm tra query_bytes >= 12 byte và tách 2 byte Transaction ID (req_id).
    # 2. Nếu có doh_client, gửi qua DoH trước; nếu hợp lệ thì gán lại Transaction ID khớp req_id và trả về.
    # 3. Lần lượt gửi UDP tới từng server trong self.servers, kiểm tra độ dài và req_id; nếu cờ TC bật thì gọi _forward_tcp lấy phản hồi đầy đủ.
    def forward(self, query_bytes: bytes) -> bytes | None:
        """Chuyển tiếp gói truy vấn DNS qua DoH (nếu có) hoặc UDP/53 (tự fallback TCP/53 khi TC=1).

        Ví dụ Input: query_bytes=b"\\x124\\x01\\x00..."
        Ví dụ Output: b"\\x124\\x81\\x80..." (hoặc None nếu mọi upstream đều lỗi)
        """
        if len(query_bytes) < 12:
            return None
        req_id = query_bytes[:2]

        if self.doh_client is not None:
            resp = self.doh_client.resolve(query_bytes)
            if resp is not None and len(resp) >= 12:
                return set_transaction_id(resp, struct.unpack("!H", req_id)[0])

        for server in self.servers:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    sock.settimeout(self.timeout)
                    sock.sendto(query_bytes, (server, self.upstream_port))
                    data, _ = sock.recvfrom(4096)
                    if len(data) < 12 or data[:2] != req_id:
                        logger.warning("Upstream %s trả sai Transaction ID — bỏ qua", server)
                        continue
                    flags = struct.unpack("!H", data[2:4])[0]
                    if flags & FLAG_TC:
                        tcp_data = self._forward_tcp(server, query_bytes)
                        if tcp_data and len(tcp_data) >= 12 and tcp_data[:2] == req_id:
                            return tcp_data
                    return data
            except (socket.timeout, OSError) as exc:
                logger.warning("Upstream %s lỗi: %s", server, exc)
        return None

    # Các bước thực hiện:
    # 1. Mở kết nối TCP tới (server, upstream_port) và gửi gói truy vấn có tiền tố độ dài 2 byte.
    # 2. Đọc 2 byte độ dài phản hồi rồi đọc lặp cho đến khi đủ resp_len byte (hoặc kết nối đóng).
    # 3. Trả về bytes nếu nhận đủ resp_len, ngược lại trả về None.
    def _forward_tcp(self, server: str, query_bytes: bytes) -> bytes | None:
        """Gửi truy vấn DNS qua kết nối TCP (RFC 1035 có tiền tố độ dài 2 byte) khi UDP bị cắt ngắn.

        Ví dụ Input: server="1.1.1.1", query_bytes=b"\\x124\\x01\\x00..."
        Ví dụ Output: b"\\x124\\x81\\x80..." (hoặc None nếu lỗi mạng)
        """
        try:
            with socket.create_connection((server, self.upstream_port), timeout=self.timeout) as s:
                s.sendall(struct.pack("!H", len(query_bytes)) + query_bytes)
                length_raw = s.recv(2)
                if len(length_raw) < 2:
                    return None
                resp_len = struct.unpack("!H", length_raw)[0]
                buf = bytearray()
                while len(buf) < resp_len:
                    chunk = s.recv(resp_len - len(buf))
                    if not chunk:
                        break
                    buf.extend(chunk)
                return bytes(buf) if len(buf) == resp_len else None
        except OSError:
            return None
