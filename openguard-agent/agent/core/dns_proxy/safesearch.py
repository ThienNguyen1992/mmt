"""SafeSearch DNS enforcement (Google, YouTube, Bing, DuckDuckGo) + IPv6/HTTPS bypass guard."""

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


def is_safesearch_domain(qname: str) -> bool:
    return normalize_domain(qname) in SAFESEARCH_TARGETS


def build_safesearch_response(query: DNSMessage, ttl: int = 300) -> bytes | None:
    """Return CNAME+A for SafeSearch A queries, or NODATA for AAAA/HTTPS bypass queries."""
    target = SAFESEARCH_TARGETS.get(normalize_domain(query.qname))
    if target is None:
        return None
    cname_target, ip_list = target
    if query.qtype in (QTYPE_AAAA, QTYPE_HTTPS):
        return build_nodata_response(query)
    if query.qtype == QTYPE_A:
        return build_cname_a_response(query, cname_target, ip_list, ttl=ttl)
    return None
