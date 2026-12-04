"""Tests verifying docs/firewall_zones.md matches firewall rule specs (OGK-106)."""

from pathlib import Path

from agent.core.firewall.dns_lockdown import build_dns_lockdown_specs
from agent.core.firewall.doh_dot_block import DOH_BOOTSTRAP_IPV4, build_doh_dot_block_specs

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def test_firewall_zones_doc_matches_lockdown_and_doh_dot_modules():
    text = (DOCS_DIR / "firewall_zones.md").read_text(encoding="utf-8")

    for expected_zone in (
        "Loopback Zone",
        "Trusted Server Zone",
        "Trusted DoH Upstream",
        "Blocked Public DNS",
        "Blocked DoT / DoH",
        "Explicit Block",
        "FwpmFilterAdd0",
    ):
        assert expected_zone in text

    for spec in build_dns_lockdown_specs(trusted_server_ip="10.0.0.1"):
        assert spec.name in text

    for spec in build_doh_dot_block_specs():
        assert spec.name in text

    for ip in DOH_BOOTSTRAP_IPV4:
        assert ip in text
