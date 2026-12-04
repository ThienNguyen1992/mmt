"""Tests for OGK-066 (SafeSearch CNAME+A & AAAA/HTTPS NODATA) and OGK-067 (NT6 priority)."""

from __future__ import annotations

import socket

from agent.core.dns_proxy.dns_packet import (
    QTYPE_A,
    QTYPE_AAAA,
    QTYPE_CNAME,
    QTYPE_HTTPS,
    RCODE_NOERROR,
    build_query,
    decode_domain_name,
    parse_full_message,
    parse_query,
)
from agent.core.dns_proxy.safesearch import build_safesearch_response


def test_safesearch_google_youtube_bing_duckduckgo_cname_and_nodata() -> None:
    cases = [
        ("www.google.com", "forcesafesearch.google.com", "216.239.38.120"),
        ("google.com.vn", "forcesafesearch.google.com", "216.239.38.120"),
        ("www.youtube.com", "restrictmoderate.youtube.com", "216.239.38.119"),
        ("www.bing.com", "strict.bing.com", "204.79.197.220"),
        ("duckduckgo.com", "safe.duckduckgo.com", "52.142.124.215"),
    ]
    for domain, expected_cname, expected_ip in cases:
        raw_a = build_safesearch_response(parse_query(build_query(domain, qtype=QTYPE_A)))
        assert raw_a is not None
        parsed_a = parse_full_message(raw_a)
        assert parsed_a.rcode == RCODE_NOERROR
        assert len(parsed_a.answers) == 2
        assert parsed_a.answers[0].rtype == QTYPE_CNAME
        cname, _ = decode_domain_name(parsed_a.answers[0].rdata, 0)
        assert cname == expected_cname
        assert parsed_a.answers[1].rtype == QTYPE_A
        assert socket.inet_ntoa(parsed_a.answers[1].rdata) == expected_ip

        # AAAA & HTTPS must return NODATA (0 answers) so browser falls back to SafeSearch IPv4
        for bypass_qtype in (QTYPE_AAAA, QTYPE_HTTPS):
            raw_bypass = build_safesearch_response(
                parse_query(build_query(domain, qtype=bypass_qtype))
            )
            assert raw_bypass is not None
            parsed_bypass = parse_full_message(raw_bypass)
            assert parsed_bypass.rcode == RCODE_NOERROR
            assert len(parsed_bypass.answers) == 0


def test_non_safesearch_domain_returns_none() -> None:
    assert build_safesearch_response(parse_query(build_query("khanacademy.org"))) is None
