"""Tests for OGK-089: completeness of report_outline.md, demo_script.md, and vandap_qna.md."""

from __future__ import annotations

from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def test_e9_documentation_deliverables_exist_with_required_sections() -> None:
    outline = (DOCS_DIR / "report_outline.md").read_text(encoding="utf-8")
    assert "Chương 1" in outline
    assert "Chương 5" in outline
    assert "Nghị định 13/2023" in outline
    assert "NT6" in outline
    assert "Fail-Closed" in outline

    demo = (DOCS_DIR / "demo_script.md").read_text(encoding="utf-8")
    for step in range(1, 8):
        assert f"Bước {step}" in demo
    assert "D1" in demo
    assert "SHA-256" in demo
    assert "SafeSearch" in demo
    assert "Wireshark" in demo

    qna = (DOCS_DIR / "vandap_qna.md").read_text(encoding="utf-8")
    assert "Session 0" in qna
    assert "0xC0" in qna
    assert "NXDOMAIN" in qna
    assert "Ed25519" in qna
