"""Tests for OGK-055: SHA-256 executable hashing and (mtime_ns, size) caching."""

from __future__ import annotations

import builtins
import shutil
from pathlib import Path

import pytest

from agent.core.app_controller import clear_hash_cache, compute_file_hash


@pytest.fixture(autouse=True)
def _fresh_cache() -> None:
    clear_hash_cache()


def test_renamed_copy_produces_identical_sha256(tmp_path: Path) -> None:
    notepad_copy = tmp_path / "notepad.exe"
    notepad_copy.write_bytes(b"MZ-fake-pe-binary-payload-v1" * 100)
    renamed_game = tmp_path / "game.exe"
    shutil.copy2(notepad_copy, renamed_game)

    h1 = compute_file_hash(str(notepad_copy))
    h2 = compute_file_hash(str(renamed_game))
    assert h1 is not None
    assert len(h1) == 64
    assert h1 == h2


def test_hash_cache_skips_reopen_when_mtime_and_size_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "app.exe"
    target.write_bytes(b"binary-content-1")

    open_calls = 0
    real_open = builtins.open

    def _counting_open(file, *args, **kwargs):
        nonlocal open_calls
        if str(file) == str(target):
            open_calls += 1
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", _counting_open)

    digest_first = compute_file_hash(str(target))
    digest_second = compute_file_hash(str(target))
    assert digest_first == digest_second
    assert open_calls == 1

    # Modify file content -> size changes -> cache invalidates and re-reads
    target.write_bytes(b"binary-content-2-updated")
    digest_updated = compute_file_hash(str(target))
    assert digest_updated != digest_first
    assert open_calls == 2


def test_missing_or_empty_path_returns_none(tmp_path: Path) -> None:
    assert compute_file_hash(None) is None
    assert compute_file_hash("") is None
    assert compute_file_hash(str(tmp_path / "does_not_exist.exe")) is None
