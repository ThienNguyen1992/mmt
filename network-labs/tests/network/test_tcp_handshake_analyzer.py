"""Tests for OGK-091: RFC 793 TCP Three-Way Handshake analyzer."""

from __future__ import annotations

from shared.tcp_handshake_analyzer import (
    TCP_ACK,
    TCP_RST,
    TCP_SYN,
    TcpPacketSummary,
    analyze_handshake,
)


def test_valid_tcp_three_way_handshake_computes_rtt_and_verifies_seq_ack() -> None:
    pkts = [
        TcpPacketSummary(
            "10.0.0.2", "10.0.0.1", 51000, 8443, seq=1000, ack=0, flags=TCP_SYN, ts_ms=10.0
        ),
        TcpPacketSummary(
            "10.0.0.1",
            "10.0.0.2",
            8443,
            51000,
            seq=5000,
            ack=1001,
            flags=TCP_SYN | TCP_ACK,
            ts_ms=24.5,
        ),
        TcpPacketSummary(
            "10.0.0.2", "10.0.0.1", 51000, 8443, seq=1001, ack=5001, flags=TCP_ACK, ts_ms=25.0
        ),
    ]
    report = analyze_handshake(pkts)
    assert report.complete is True
    assert report.steps_seen == ["SYN", "SYN-ACK", "ACK"]
    assert report.client_isn == 1000
    assert report.server_isn == 5000
    assert report.rtt_ms == 14.5


def test_missing_packets_and_reset_and_bad_ack_are_detected() -> None:
    # Missing SYN
    r_no_syn = analyze_handshake(
        [TcpPacketSummary("10.0.0.1", "10.0.0.2", 8443, 51000, 5000, 1001, "SYN-ACK", 20.0)]
    )
    assert r_no_syn.complete is False
    assert "SYN" in r_no_syn.reason

    # Missing SYN-ACK
    r_no_synack = analyze_handshake(
        [TcpPacketSummary("10.0.0.2", "10.0.0.1", 51000, 8443, 1000, 0, "SYN", 10.0)]
    )
    assert r_no_synack.complete is False
    assert "SYN-ACK" in r_no_synack.reason

    # RST aborted
    r_rst = analyze_handshake(
        [
            TcpPacketSummary("10.0.0.2", "10.0.0.1", 51000, 8443, 1000, 0, TCP_SYN, 10.0),
            TcpPacketSummary("10.0.0.1", "10.0.0.2", 8443, 51000, 0, 1001, TCP_RST | TCP_ACK, 12.0),
        ]
    )
    assert r_rst.complete is False
    assert "RST" in r_rst.reason

    # Bad ack number in SYN-ACK
    r_bad_ack = analyze_handshake(
        [
            TcpPacketSummary("10.0.0.2", "10.0.0.1", 51000, 8443, 1000, 0, TCP_SYN, 10.0),
            TcpPacketSummary(
                "10.0.0.1", "10.0.0.2", 8443, 51000, 5000, 9999, TCP_SYN | TCP_ACK, 15.0
            ),
        ]
    )
    assert r_bad_ack.complete is False
    assert "sai" in r_bad_ack.reason
