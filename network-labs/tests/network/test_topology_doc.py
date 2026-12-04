"""Tests verifying network topology and IP addressing documentation (OGK-108)."""

from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def test_network_topology_doc_contains_star_topology_and_ip_table():
    text = (DOCS_DIR / "network_topology.md").read_text(encoding="utf-8")
    for expected in (
        "Star Topology",
        "192.168.1.0/24",
        "255.255.255.0",
        "192.168.1.1",
        "192.168.1.10",
        "192.168.1.101",
        "192.168.1.102",
        "192.168.1.255",
        "127.0.0.1",
        "8443",
        "192.168.1.0/25",
        "192.168.1.128/25",
    ):
        assert expected in text
