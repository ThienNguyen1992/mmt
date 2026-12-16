"""Ép buộc SafeSearch ở tầng DNS (Google, YouTube, Bing, DuckDuckGo) và chặn lách IPv6/HTTPS."""

from __future__ import annotations

from agent.core.dns_proxy.dns_packet import (
    QTYPE_A,
    QTYPE_AAAA,
    QTYPE_HTTPS,
    DNSMessage,
    build_cname_a_response,
    build_nodata_response,
)
from agent.core.dns_proxy.domain_matcher import normalize_domain

# Ánh xạ từ tên miền công cụ tìm kiếm sang cặp (CNAME SafeSearch, danh sách IPv4 đích).
SAFESEARCH_TARGETS: dict[str, tuple[str, list[str]]] = {
    "www.google.com": ("forcesafesearch.google.com", ["216.239.38.120"]),
    "google.com": ("forcesafesearch.google.com", ["216.239.38.120"]),
    "www.google.com.vn": ("forcesafesearch.google.com", ["216.239.38.120"]),
    "google.com.vn": ("forcesafesearch.google.com", ["216.239.38.120"]),
    "www.youtube.com": ("restrictmoderate.youtube.com", ["216.239.38.119"]),
    "m.youtube.com": ("restrictmoderate.youtube.com", ["216.239.38.119"]),
    "youtubei.googleapis.com": ("restrictmoderate.youtube.com", ["216.239.38.119"]),
    "youtube.googleapis.com": ("restrictmoderate.youtube.com", ["216.239.38.119"]),
    "www.youtube-nocookie.com": ("restrictmoderate.youtube.com", ["216.239.38.119"]),
    "www.bing.com": ("strict.bing.com", ["204.79.197.220"]),
    "bing.com": ("strict.bing.com", ["204.79.197.220"]),
    "duckduckgo.com": ("safe.duckduckgo.com", ["52.142.124.215"]),
    "www.duckduckgo.com": ("safe.duckduckgo.com", ["52.142.124.215"]),
}


# Các bước thực hiện:
# 1. Chuẩn hóa qname và kiểm tra xem có nằm trong bảng ánh xạ SAFESEARCH_TARGETS hay không.
def is_safesearch_domain(qname: str) -> bool:
    """Kiểm tra tên miền truy vấn có thuộc danh sách ép buộc SafeSearch hay không.

    Ví dụ Input: qname="www.google.com"
    Ví dụ Output: True
    """
    return normalize_domain(qname) in SAFESEARCH_TARGETS


# Các bước thực hiện:
# 1. Chuẩn hóa query.qname và tra cứu cặp (cname_target, ip_list) trong SAFESEARCH_TARGETS; trả về None nếu không có.
# 2. Nếu truy vấn là AAAA hoặc HTTPS, trả về gói NODATA để chặn lách SafeSearch qua IPv6/HTTP3.
# 3. Nếu truy vấn là A, đóng gói và trả về phản hồi CNAME+A trỏ tới máy chủ SafeSearch.
def build_safesearch_response(query: DNSMessage, ttl: int = 300) -> bytes | None:
    """Trả về gói CNAME+A cho truy vấn A SafeSearch, hoặc NODATA cho AAAA/HTTPS để chống lách.

    Ví dụ Input: query=DNSMessage(..., qname="www.google.com", qtype=1), ttl=300
    Ví dụ Output: b"\\x124\\x81\\x80..." (hoặc None nếu không thuộc danh sách SafeSearch)
    """
    target = SAFESEARCH_TARGETS.get(normalize_domain(query.qname))
    if target is None:
        return None
    cname_target, ip_list = target
    if query.qtype in (QTYPE_AAAA, QTYPE_HTTPS):
        return build_nodata_response(query)
    if query.qtype == QTYPE_A:
        return build_cname_a_response(query, cname_target, ip_list, ttl=ttl)
    return None
