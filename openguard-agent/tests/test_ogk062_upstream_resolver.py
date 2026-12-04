"""Tests for OGK-062: thread-safe LRU cache, TxnID verification, TCP fallback, DoH hook."""

from __future__ import annotations

import socket
import struct
import threading

from agent.core.dns_proxy.dns_packet import (
    FLAG_QR_RESPONSE,
    FLAG_RA,
    FLAG_RD,
    FLAG_TC,
    QTYPE_A,
    build_a_response,
    build_query,
    parse_full_message,
    parse_query,
)
from agent.core.dns_proxy.upstream_resolver import UpstreamResolver


def test_lru_cache_uses_real_ttl_and_rewrites_txn_id() -> None:
    resolver = UpstreamResolver(max_cache_size=2)
    q1 = parse_query(build_query("one.example", txn_id=0x1111))
    r1 = build_a_response(q1, ["1.1.1.1"], ttl=120)
    resolver.store_cache("one.example", QTYPE_A, r1)

    q2 = parse_query(build_query("two.example", txn_id=0x2222))
    resolver.store_cache("two.example", QTYPE_A, build_a_response(q2, ["2.2.2.2"], ttl=120))

    # Access one.example so two.example becomes LRU
    hit = resolver.get_cached("ONE.EXAMPLE.", QTYPE_A, 0xAAAA)
    assert hit is not None
    assert parse_full_message(hit).transaction_id == 0xAAAA

    q3 = parse_query(build_query("three.example", txn_id=0x3333))
    resolver.store_cache("three.example", QTYPE_A, build_a_response(q3, ["3.3.3.3"], ttl=120))
    assert resolver.get_cached("two.example", QTYPE_A, 0x2222) is None
    assert resolver.get_cached("one.example", QTYPE_A, 0x1111) is not None


def test_udp_txnid_mismatch_is_rejected_and_tc_flag_triggers_tcp_fallback() -> None:
    # Bind one UDP socket and one TCP socket on the same ephemeral port
    udp_srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp_srv.bind(("127.0.0.1", 0))
    port = udp_srv.getsockname()[1]

    tcp_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    tcp_srv.bind(("127.0.0.1", port))
    tcp_srv.listen(2)

    q_bytes = build_query("khanacademy.org", txn_id=0x5678)
    q_msg = parse_query(q_bytes)
    full_tcp_resp = build_a_response(q_msg, ["104.16.1.1"], ttl=90)

    def _run_udp() -> None:
        # Call 1: return wrong TxnID -> must be rejected
        _, addr = udp_srv.recvfrom(2048)
        bad_resp = struct.pack("!H", 0x9999) + full_tcp_resp[2:]
        udp_srv.sendto(bad_resp, addr)

        # Call 2: return TC=1 truncated response -> must fall back to TCP
        req, addr2 = udp_srv.recvfrom(2048)
        tc_flags = FLAG_QR_RESPONSE | FLAG_RA | FLAG_RD | FLAG_TC
        tc_resp = (
            struct.pack("!HHHHHH", 0x5678, tc_flags, 1, 0, 0, 0) + parse_query(req).raw_question
        )
        udp_srv.sendto(tc_resp, addr2)

    def _run_tcp() -> None:
        conn, _ = tcp_srv.accept()
        with conn:
            raw_len = conn.recv(2)
            req_len = struct.unpack("!H", raw_len)[0]
            _ = conn.recv(req_len)
            conn.sendall(struct.pack("!H", len(full_tcp_resp)) + full_tcp_resp)

    t_udp = threading.Thread(target=_run_udp, daemon=True)
    t_tcp = threading.Thread(target=_run_tcp, daemon=True)
    t_udp.start()
    t_tcp.start()

    try:
        resolver = UpstreamResolver(servers=["127.0.0.1"], timeout=1.5, upstream_port=port)
        # First request gets wrong TxnID -> returns None
        assert resolver.forward(q_bytes) is None
        # Second request hits TC=1 -> seamlessly retrieves full response over TCP
        resp = resolver.forward(q_bytes)
        assert resp == full_tcp_resp
    finally:
        udp_srv.close()
        tcp_srv.close()


def test_doh_client_takes_priority_when_configured() -> None:
    q_bytes = build_query("example.edu", txn_id=0x4444)
    canned = build_a_response(parse_query(q_bytes), ["93.184.216.34"], ttl=60)

    class _FakeDoH:
        def resolve(self, raw: bytes) -> bytes:
            return canned

    resolver = UpstreamResolver(servers=["192.0.2.1"], doh_client=_FakeDoH())
    resp = resolver.forward(q_bytes)
    assert resp == canned
