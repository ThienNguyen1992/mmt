"""Tên app thân thiện trên Tray: bảng chung trước, rồi FileDescription của file .exe trên máy."""

from __future__ import annotations

import pytest

from agent.core import app_display as ad


@pytest.fixture(autouse=True)
def _clean_cache() -> None:
    ad.clear_cache()


def test_known_names_use_shared_table_without_scanning() -> None:
    def boom(_name: str) -> str | None:
        raise AssertionError("không được quét tiến trình cho app đã biết")

    assert ad.resolve_local_display_name("Solitaire.exe", path_finder=boom) == (
        "Microsoft Solitaire Collection"
    )
    assert ad.resolve_local_display_name("searchapp.exe", path_finder=boom) == "Windows Search"
    assert ad.resolve_local_display_name("", path_finder=boom) == "Application"


def test_unknown_app_reads_file_description(monkeypatch: pytest.MonkeyPatch) -> None:
    from agent.shared_utils import app_names

    monkeypatch.setattr(
        app_names,
        "_read_windows_file_description",
        lambda p: "Super Racing Game" if p == r"C:\Games\srg.exe" else None,
    )
    name = ad.resolve_local_display_name("srg.exe", path_finder=lambda n: r"C:\Games\srg.exe")
    assert name == "Super Racing Game"


def test_unknown_app_without_exe_falls_back_to_pretty_name() -> None:
    assert ad.resolve_local_display_name("my_cool-app.exe", path_finder=lambda n: None) == (
        "My Cool App"
    )


def test_find_exe_path_caches_hits_and_misses() -> None:
    calls = {"n": 0}
    clock = {"t": 0.0}

    def lister():
        calls["n"] += 1
        return [("Other.exe", None), ("SRG.exe", r"C:\Games\srg.exe")]

    def now() -> float:
        return clock["t"]

    assert ad.find_exe_path("srg.exe", lister, now) == r"C:\Games\srg.exe"
    assert ad.find_exe_path("SRG.EXE", lister, now) == r"C:\Games\srg.exe"
    assert calls["n"] == 1

    assert ad.find_exe_path("gone.exe", lister, now) is None
    assert ad.find_exe_path("gone.exe", lister, now) is None
    assert calls["n"] == 2
    clock["t"] = ad.MISS_TTL_SEC + 1
    assert ad.find_exe_path("gone.exe", lister, now) is None
    assert calls["n"] == 3


def test_real_process_scan_finds_python() -> None:
    import os
    import sys

    path = ad.find_exe_path(os.path.basename(sys.executable))
    assert path is not None
