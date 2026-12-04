"""Tests for OGK-056: priority matching (hash > path > name), whitelist safety, termination."""

from __future__ import annotations

from pathlib import Path

import psutil
import pytest

from agent.core import app_controller as ac
from agent.core.app_controller import (
    RunningApp,
    clear_hash_cache,
    compute_file_hash,
    evaluate_app,
    terminate_process,
)


def test_hash_priority_beats_name_and_path_rules(tmp_path: Path) -> None:
    clear_hash_cache()
    exe_file = tmp_path / "game.exe"
    exe_file.write_bytes(b"notepad-payload-renamed")
    digest = compute_file_hash(str(exe_file))
    assert digest is not None

    rules_cfg = {
        "mode": "blacklist",
        "rules": [
            {"match_type": "name", "value": "game.exe", "action": "allow", "group": "study"},
            {
                "match_type": "path",
                "value": str(exe_file).lower(),
                "action": "allow",
                "group": "study",
            },
            {"match_type": "hash", "value": digest, "action": "block", "group": "game"},
        ],
    }

    action, group, reason = evaluate_app(
        RunningApp(pid=4321, name="game.exe", exe_path=str(exe_file)),
        rules_cfg,
    )
    assert action == "block"
    assert group == "game"
    assert reason == "rule_hash_block"


def test_path_beats_name_and_hash_skipped_without_hash_rule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = False

    def _boom(_path):
        nonlocal called
        called = True
        return "abc"

    monkeypatch.setattr(ac, "compute_file_hash", _boom)

    rules_cfg = {
        "mode": "blacklist",
        "rules": [
            {"match_type": "name", "value": "app.exe", "action": "allow", "group": "study"},
            {
                "match_type": "path",
                "value": r"c:\temp\app.exe",
                "action": "block",
                "group": "other",
            },
        ],
    }
    action, _, reason = evaluate_app(
        RunningApp(pid=2222, name="app.exe", exe_path=r"C:\Temp\App.exe"),
        rules_cfg,
    )
    assert called is False
    assert action == "block"
    assert reason == "rule_path_block"


def test_whitelist_never_blocks_critical_system_or_agent_processes() -> None:
    whitelist_cfg = {
        "mode": "whitelist",
        "rules": [
            {"match_type": "name", "value": "winword.exe", "action": "allow", "group": "study"}
        ],
    }

    for sys_proc in (
        "csrss.exe",
        "svchost.exe",
        "explorer.exe",
        "OGKAgent.exe",
        "OGKAgentTray.exe",
    ):
        action, _, reason = evaluate_app(
            RunningApp(pid=5555, name=sys_proc, exe_path=None), whitelist_cfg
        )
        assert action == "allow"
        assert reason == "system_protected"

    # Non-listed user process gets blocked in whitelist mode
    action, _, reason = evaluate_app(
        RunningApp(pid=6666, name="roblox.exe", exe_path=r"C:\Games\roblox.exe"),
        whitelist_cfg,
    )
    assert action == "block"
    assert reason == "whitelist_not_listed"


def test_terminate_process_escalates_to_kill_on_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    class _StubProc:
        def __init__(self, pid: int) -> None:
            self.pid = pid

        def terminate(self) -> None:
            events.append("terminate")

        def wait(self, timeout: float = 0.0) -> None:
            if "kill" not in events:
                raise psutil.TimeoutExpired(timeout, self.pid)
            events.append("wait_after_kill")

        def kill(self) -> None:
            events.append("kill")

    monkeypatch.setattr(psutil, "Process", _StubProc)
    assert terminate_process(99999, grace_timeout=0.05) is True
    assert events == ["terminate", "kill", "wait_after_kill"]

    # Protected PIDs are never terminated
    assert terminate_process(4) is False
