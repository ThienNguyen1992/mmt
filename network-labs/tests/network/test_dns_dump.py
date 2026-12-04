"""Tests for RFC 1035 DNS dump utility (OGK-093)."""

import struct

from agent.core.dns_proxy.dns_packet import build_a_response, build_query, parse_full_message

from scripts.dns_dump import format_dns_packet_text


def test_format_dns_query_and_a_response():
    query = build_query("youtube.com", txn_id=0x1234)
    query_text = format_dns_packet_text(query)
    assert "DNS Query" in query_text
    assert "0x1234" in query_text
    assert "youtube.com IN A" in query_text

    parsed_query = parse_full_message(query)
    resp = build_a_response(parsed_query, ["142.250.72.14"], ttl=120)
    resp_text = format_dns_packet_text(resp)
    assert "DNS Response" in resp_text
    assert "rcode=NOERROR" in resp_text
    assert "TTL=120 -> 142.250.72.14" in resp_text


def test_format_dns_nxdomain_response():
    query = build_query("blocked.local", txn_id=0xABCD)
    # Build minimal NXDOMAIN header reusing question bytes
    header = struct.pack("!HHHHHH", 0xABCD, 0x8183, 1, 0, 0, 0)
    nxdomain = header + query[12:]
    text = format_dns_packet_text(nxdomain)
    assert "0xabcd" in text
    assert "rcode=NXDOMAIN" in text
    assert "blocked.local IN A" in text
