"""Tests for textbook raw TCP socket server/client and threat model documentation (OGK-100)."""

from pathlib import Path

from scripts.net_lab.raw_tcp_client import send_tcp_message
from scripts.net_lab.raw_tcp_server import RawTCPServer

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def test_raw_tcp_server_client_roundtrip():
    srv = RawTCPServer(host="127.0.0.1", port=0)
    srv.start()
    try:
        assert send_tcp_message("127.0.0.1", srv.port, b"ping") == b"ACK:ping"
        assert send_tcp_message("127.0.0.1", srv.port, b"status") == b"ACK:status"
    finally:
        srv.stop()


def test_network_threat_model_covers_core_mitigations_and_bypasses():
    text = (DOCS_DIR / "network_threat_model.md").read_text(encoding="utf-8")
    for expected in ("TLS 1.2+", "Pinning", "Ed25519", "DoH", "IPv6", "VPN", "hosts", "4401"):
        assert expected in text
