"""Tests for NAT/PAT remote access docs and port forwarding reachability script (OGK-111)."""

import socket
from pathlib import Path

from scripts.check_port_forwarding import (
    check_tcp_reachability,
    format_reachability_report,
    is_private_or_loopback,
)

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def test_is_private_or_loopback_detects_lan_cgnat_and_public():
    assert is_private_or_loopback("127.0.0.1") is True
    assert is_private_or_loopback("192.168.1.10") is True
    assert is_private_or_loopback("100.64.1.5") is True
    assert is_private_or_loopback("8.8.8.8") is False


def test_check_tcp_reachability_against_live_and_closed_ports():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        open_port = srv.getsockname()[1]
        ok = check_tcp_reachability("127.0.0.1", port=open_port, timeout_sec=1.0)
        assert ok["reachable"] is True
        assert ok["address_scope"] == "private_or_loopback"
        assert ok["rtt_ms"] is not None
        assert "OPEN / REACHABLE" in format_reachability_report(ok)

    # Now port is closed
    closed = check_tcp_reachability("127.0.0.1", port=open_port, timeout_sec=0.5)
    assert closed["reachable"] is False
    assert closed["error"] is not None


def test_nat_and_remote_access_doc_covers_outbound_only_lan_vps_and_vpn():
    text = (DOCS_DIR / "nat_and_remote_access.md").read_text(encoding="utf-8")
    for expected in (
        "PAT",
        "outbound-only",
        "192.168.1.10",
        "VPS",
        "Port Forwarding",
        "VPN",
        "CGNAT",
    ):
        assert expected in text
