"""Unit test cho module ánh xạ tên ứng dụng ``agent.shared_utils.app_names``."""

import sys

from agent.shared_utils import app_names
from agent.shared_utils.app_names import APP_DISPLAY_NAMES, resolve_app_display_name


def test_known_mapping_examples() -> None:
    assert resolve_app_display_name("dota.exe") == "Dota"
    assert resolve_app_display_name("dota2.exe") == "Dota 2"
    assert resolve_app_display_name("msedge.exe") == "Microsoft Edge"
    assert resolve_app_display_name("MSEDGE.EXE") == "Microsoft Edge"
    assert resolve_app_display_name(r"C:\Program Files\Steam\steam.exe") == "Steam"
    assert resolve_app_display_name("ogkagenttray.exe") == "OpenGuard Kids Tray"
    assert resolve_app_display_name("ogkagent.exe") == "OpenGuard Kids Agent"
    assert "dota.exe" in APP_DISPLAY_NAMES
    assert "msedge.exe" in APP_DISPLAY_NAMES


def test_fallback_pretty_name_for_unknown_exe() -> None:
    assert resolve_app_display_name("my_custom-game.exe") == "My Custom Game"
    assert resolve_app_display_name("MyApp.exe") == "MyApp"
    assert resolve_app_display_name("") == "Application"
    assert resolve_app_display_name("https://example.com/") == "https://example.com/"
    assert resolve_app_display_name(r"C:\Tools\Folder\\") == r"C:\Tools\Folder\\"


def test_windows_file_description_used_when_not_in_map(monkeypatch) -> None:
    app_names._read_windows_file_description.cache_clear()
    monkeypatch.setattr(app_names, "_read_windows_file_description", lambda p: "Custom Game Studio")
    assert resolve_app_display_name("customgame.exe", exe_path=sys.executable) == (
        "Custom Game Studio"
    )


def test_system_and_store_apps_have_friendly_names() -> None:
    assert resolve_app_display_name("Solitaire.exe") == "Microsoft Solitaire Collection"
    assert resolve_app_display_name("searchapp.exe") == "Windows Search"
    assert resolve_app_display_name("startmenuexperiencehost.exe") == "Start Menu"
    assert resolve_app_display_name("applicationframehost.exe") == "Windows App"
    assert resolve_app_display_name("lockapp.exe") == "Lock Screen"
    assert all(k == k.lower() and k.endswith(".exe") for k in APP_DISPLAY_NAMES)


def test_device_reported_names_fill_gaps_but_never_override_curated_table() -> None:
    reported = {"r5apex.exe": "Apex Legends", "dota2.exe": "Hacked Name"}
    assert resolve_app_display_name("R5Apex.exe", overrides=reported) == "Apex Legends"
    assert resolve_app_display_name("dota2.exe", overrides=reported) == "Dota 2"
    assert resolve_app_display_name("unknown_game.exe", overrides=reported) == "Unknown Game"
    assert resolve_app_display_name("r5apex.exe", overrides={}) == "R5apex"
