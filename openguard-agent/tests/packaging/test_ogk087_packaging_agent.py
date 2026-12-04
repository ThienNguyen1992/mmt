"""Tests for OGK-087: icon generation, dual EXE PyInstaller spec, and Inno Setup config."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from scripts.generate_tray_icon import generate_icon

AGENT_DIR = Path(__file__).resolve().parents[2]


def test_generate_tray_icon_creates_valid_ico(tmp_path: Path) -> None:
    out = generate_icon(tmp_path / "test_icon.ico")
    assert out.is_file()
    with Image.open(out) as img:
        assert img.format == "ICO"

    repo_ico = AGENT_DIR / "agent" / "tray" / "icon.ico"
    assert repo_ico.is_file()


def test_build_agent_spec_builds_both_service_and_tray_executables() -> None:
    spec_text = (AGENT_DIR / "build_agent.spec").read_text(encoding="utf-8")
    assert "agent/service/windows_service.py" in spec_text
    assert "agent/tray/tray_app.py" in spec_text
    assert "name='OGKAgent'" in spec_text
    assert "name='OGKAgentTray'" in spec_text
    assert "console=False" in spec_text
    assert "agent/tray/icon.ico" in spec_text


def test_inno_setup_installs_service_acl_and_tray_autostart() -> None:
    iss = (AGENT_DIR / "deploy" / "openguard_kids_setup.iss").read_text(encoding="utf-8")
    assert "OGKAgent.exe" in iss
    assert "OGKAgentTray.exe" in iss
    assert "--setup-acl" in iss
    assert "--install" in iss
    assert "--uninstall" in iss
    assert r"Software\Microsoft\Windows\CurrentVersion\Run" in iss
