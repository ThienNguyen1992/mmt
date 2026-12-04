"""Tests for OGK-054: process scanning and CRITICAL_SYSTEM_PROCESSES protection."""

from __future__ import annotations

import os

import psutil
import pytest

from agent.core.app_controller import (
    RunningApp,
    is_protected_process,
    scan_running_processes,
)


def test_critical_system_and_agent_processes_are_protected() -> None:
    for name in ("csrss.exe", "SVCHOST.EXE", "explorer.exe", "OGKAgent.exe", "OGKAgentTray.exe"):
        assert is_protected_process(RunningApp(pid=12345, name=name, exe_path=None)) is True

    assert is_protected_process(RunningApp(pid=0, name="unknown", exe_path=None)) is True
    assert is_protected_process(RunningApp(pid=4, name="unknown", exe_path=None)) is True
    assert (
        is_protected_process(RunningApp(pid=os.getpid(), name="python.exe", exe_path=None)) is True
    )
    assert is_protected_process(RunningApp(pid=54321, name="roblox.exe", exe_path=None)) is False


def test_scan_running_processes_skips_protected_or_disappearing_procs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _FakeProc:
        def __init__(self, pid: int, name: str | None = None, exc: Exception | None = None) -> None:
            self._pid = pid
            self._name = name
            self._exc = exc

        @property
        def info(self) -> dict:
            if self._exc is not None:
                raise self._exc
            return {"pid": self._pid, "name": self._name, "exe": rf"C:\Apps\{self._name}"}

    fake_list = [
        _FakeProc(100, exc=psutil.AccessDenied(100)),
        _FakeProc(101, exc=psutil.NoSuchProcess(101)),
        _FakeProc(102, exc=psutil.ZombieProcess(102)),
        _FakeProc(200, name="notepad.exe"),
    ]
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: fake_list)

    apps = scan_running_processes()
    assert len(apps) == 1
    assert apps[0].pid == 200
    assert apps[0].name == "notepad.exe"


def test_scan_running_processes_live_smoke() -> None:
    apps = scan_running_processes()
    assert any(a.pid == os.getpid() for a in apps)
