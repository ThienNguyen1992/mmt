"""Tests verifying unified protocol deep-dive and Wireshark/defense guides (OGK-101)."""

from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def test_protocol_deep_dive_covers_all_e10_topics():
    content = (DOCS_DIR / "protocol_deep_dive.md").read_text(encoding="utf-8")
    required_terms = (
        "OGK-090",
        "OGK-091",
        "OGK-092",
        "OGK-093",
        "OGK-094",
        "OGK-095",
        "OGK-096",
        "OGK-097",
        "OGK-098",
        "OGK-099",
        "OGK-100",
        "8443",
        "17321",
        "TLS 1.2+",
        "Ed25519",
    )
    for term in required_terms:
        assert term in content, f"Missing expected reference {term} in protocol_deep_dive.md"


def test_wireshark_guide_contains_filters_and_abc_qa_groups():
    content = (DOCS_DIR / "wireshark_guide.md").read_text(encoding="utf-8")
    for expected in (
        "udp.port == 53",
        "tcp.port == 8443",
        "tls.handshake",
        "websocket",
        "tcp.port == 17321",
        "Nhóm A",
        "Nhóm B",
        "Nhóm C",
    ):
        assert expected in content
