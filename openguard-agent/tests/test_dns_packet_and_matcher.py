"""Tests for OGK-061 (RFC 1035 manual DNS packet parser/builder & loop guard)."""

from __future__ import annotations

import struct

import pytest

from agent.core.dns_proxy.dns_packet import (
    QTYPE_A,
    QTYPE_AAAA,
    QTYPE_CNAME,
    QTYPE_HTTPS,
    RCODE_NOERROR,
    RCODE_NXDOMAIN,
    DNSParseError,
    build_a_response,
    build_cname_a_response,
    build_nodata_response,
    build_nxdomain_response,
    build_query,
    decode_domain_name,
    parse_full_message,
    parse_query,
    set_transaction_id,
)
from agent.core.dns_proxy.domain_matcher import (
    DomainMatcher,
    domain_matches,
    extract_registrable_domain,
)


def test_parse_and_build_a_and_cname_responses_preserve_ttl_and_types() -> None:
    raw_query = build_query("www.google.com", qtype=QTYPE_A, txn_id=0xABCD)
    qmsg = parse_query(raw_query)
    assert qmsg.transaction_id == 0xABCD
    assert qmsg.qname == "www.google.com"
    assert qmsg.qtype == QTYPE_A
    assert qmsg.is_response is False
    assert qmsg.recursion_desired is True

    raw_a = build_a_response(qmsg, ["216.239.38.120"], ttl=180)
    parsed_a = parse_full_message(raw_a)
    assert parsed_a.is_response is True
    assert parsed_a.rcode == RCODE_NOERROR
    assert parsed_a.min_ttl() == 180
    assert len(parsed_a.answers) == 1
    assert parsed_a.answers[0].rtype == QTYPE_A

    raw_cname = build_cname_a_response(
        qmsg, "forcesafesearch.google.com", ["216.239.38.120"], ttl=300
    )
    parsed_cname = parse_full_message(raw_cname)
    assert len(parsed_cname.answers) == 2
    assert parsed_cname.answers[0].rtype == QTYPE_CNAME
    cname_target, _ = decode_domain_name(parsed_cname.answers[0].rdata, 0)
    assert cname_target == "forcesafesearch.google.com"
    assert parsed_cname.answers[1].rtype == QTYPE_A

    rebound = parse_full_message(set_transaction_id(raw_a, 0x9999))
    assert rebound.transaction_id == 0x9999


def test_nxdomain_and_nodata_responses_for_aaaa_and_https() -> None:
    for qtype in (QTYPE_AAAA, QTYPE_HTTPS):
        qmsg = parse_query(build_query("www.google.com", qtype=qtype, txn_id=0x1111))
        nodata = parse_full_message(build_nodata_response(qmsg))
        assert nodata.rcode == RCODE_NOERROR
        assert len(nodata.answers) == 0

    nx_q = parse_query(build_query("blocked.example", qtype=QTYPE_A, txn_id=0x2222))
    nx_resp = parse_full_message(build_nxdomain_response(nx_q))
    assert nx_resp.rcode == RCODE_NXDOMAIN
    assert len(nx_resp.answers) == 0


def test_compression_pointer_loop_raises_dns_parse_error_without_hanging() -> None:
    # Header + question pointing straight back to offset 12 (0xC0 0x0C self-loop)
    header = struct.pack("!HHHHHH", 0x1234, 0x0100, 1, 0, 0, 0)
    loop_packet = header + b"\xc0\x0c\x00\x01\x00\x01"
    with pytest.raises(DNSParseError, match="vòng lặp"):
        parse_query(loop_packet)


def test_truncated_and_malformed_packets_raise_dns_parse_error() -> None:
    with pytest.raises(DNSParseError):
        parse_query(b"\x00\x01\x02")
    with pytest.raises(DNSParseError):
        parse_query(struct.pack("!HHHHHH", 1, 0, 0, 0, 0, 0))
    # Invalid label length extending past EOF
    bad = struct.pack("!HHHHHH", 1, 0x0100, 1, 0, 0, 0) + b"\x10abc"
    with pytest.raises(DNSParseError):
        parse_query(bad)


def test_extract_registrable_domain_etld_plus_one() -> None:
    assert extract_registrable_domain("docs.google.com.") == "google.com"
    assert extract_registrable_domain("sub.mail.google.com") == "google.com"
    assert extract_registrable_domain("sv.hcmus.edu.vn") == "hcmus.edu.vn"
    assert extract_registrable_domain("portal.example.com.vn") == "example.com.vn"


def test_wildcard_subdomain_boundary_and_rule_precedence() -> None:
    assert domain_matches("m.youtube.com", "youtube.com") is True
    assert domain_matches("sub.a.example.com", "example.com") is True
    assert domain_matches("notyoutube.com", "youtube.com") is False

    matcher = DomainMatcher(
        category_map={
            "youtube.com": "entertainment",
            "music.youtube.com": "education",
            "tiktok.com": "social_media",
            "roblox.com": "gaming",
        },
        blocked_categories={"social_media", "uncategorized"},
        custom_blocked={"youtube.com"},
        custom_allowed={"music.youtube.com"},
    )

    # Longest category match works
    assert matcher.classify("sub.music.youtube.com") == "education"

    # custom_allowed > custom_blocked
    assert matcher.decide("music.youtube.com")[0] == "allow"
    assert matcher.decide("www.youtube.com")[0] == "block"
    assert matcher.decide("www.tiktok.com") == ("block", "social_media", "category_blocked")
    assert matcher.decide("sub.roblox.com") == ("allow", "gaming", "default_allow")
    # Unlisted domain -> uncategorized -> blocked when uncategorized is in blocked_categories
    assert matcher.decide("random-unknown-site.org") == (
        "block",
        "uncategorized",
        "category_blocked",
    )
