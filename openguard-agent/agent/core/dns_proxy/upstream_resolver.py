"""Thread-safe LRU DNS upstream resolver with TxnID validation, TCP/53 fallback, and DoH hook."""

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
UPSTREAM_SERVERS = ["1.1.1.1", "8.8.8.8"]
MAX_CACHE_SIZE = 2048
MAX_CACHE_TTL_SEC = 300


@dataclass
class CacheEntry:
    raw_response: bytes
    expire_at: float


class UpstreamResolver:
    """Forwards allowed DNS queries to upstream servers or DoH with thread-safe LRU caching."""

    def __init__(
        self,
        servers: list[str] | None = None,
        timeout: float = 2.0,
        doh_client=None,
        upstream_port: int = 53,
        max_cache_size: int = MAX_CACHE_SIZE,
    ) -> None:
        self.servers = list(servers) if servers else list(UPSTREAM_SERVERS)
        self.timeout = float(timeout)
        self.doh_client = doh_client  # gắn ở E11 (OGK-103) khi firewall chặn UDP/53
        self.upstream_port = int(upstream_port)
        self.max_cache_size = max(1, int(max_cache_size))
        self._cache: OrderedDict[tuple[str, int], CacheEntry] = OrderedDict()
        self._lock = threading.Lock()

    def get_cached(self, qname: str, qtype: int, txn_id: int) -> bytes | None:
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

    def store_cache(self, qname: str, qtype: int, raw_response: bytes) -> None:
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

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def forward(self, query_bytes: bytes) -> bytes | None:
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

    def _forward_tcp(self, server: str, query_bytes: bytes) -> bytes | None:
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
