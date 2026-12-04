"""Tests for OGK-090: centralized network constants and 5-flow OSI mapping docs."""

from __future__ import annotations

from pathlib import Path

from shared.network_constants import (
    ALL_COMPONENTS,
    ALL_FLOWS,
    DNS_PROXY_PORT,
    DOH_UPSTREAM_HOST,
    DOH_UPSTREAM_PORT,
    HTTPS_API_PORT,
    IPC_PORT,
)


def test_network_constants_and_5_flows_match_mapping_doc() -> None:
    assert HTTPS_API_PORT == 8443
    assert DNS_PROXY_PORT == 53
    assert IPC_PORT == 17321
    assert DOH_UPSTREAM_HOST == "94.140.14.14"
    assert DOH_UPSTREAM_PORT == 443
    assert len(ALL_COMPONENTS) == 4
    assert len(ALL_FLOWS) == 5

    doc_path = Path(__file__).resolve().parents[2] / "docs" / "network_mapping.md"
    doc = doc_path.read_text(encoding="utf-8")
    for token in (
        "127.0.0.1",
        "53",
        "94.140.14.14",
        "443",
        "8443",
        "17321",
        "RFC 6455",
        "TLS 1.2+",
    ):
        assert token in doc
    for layer in (
        "Application",
        "Presentation",
        "Session",
        "Transport",
        "Network",
        "Data Link",
        "Physical",
    ):
        assert layer in doc
