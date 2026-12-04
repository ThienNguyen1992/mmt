"""Tests verifying network media (CSMA/CD vs CSMA/CA) documentation (OGK-110)."""

from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def test_network_media_doc_covers_csma_and_latency_methodology():
    text = (DOCS_DIR / "network_media.md").read_text(encoding="utf-8")
    for expected in (
        "CSMA/CD",
        "CSMA/CA",
        "802.3",
        "802.11",
        "127.0.0.1:53",
        "measure_emergency_latency.py",
        "Ethernet",
        "Wi-Fi",
    ):
        assert expected in text
