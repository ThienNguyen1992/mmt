"""Comprehensive E6 suite: AppController, protection list, SHA-256, Worker & Runtime."""

from __future__ import annotations

import shutil
from pathlib import Path

import psutil
import pytest

from agent.core import app_controller as ac
from agent.core import config as cfg
from agent.core import event_queue, local_store, notifier
from agent.core.app_controller import (
    AppController,
    AppControllerWorker,
    RunningApp,
    clear_hash_cache,
    compute_file_hash,
    evaluate_app,
)
from agent.service.agent_runtime import AgentRuntime


@pytest.fixture()
def isolated_agent_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    clear_hash_cache()
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(cfg, "CONFIG_PATH", str(tmp_path / "config.json"))
    local_store.init_schema()
    notifier.pop_pending_notifications()
    return tmp_path


def test_whitelist_protects_critical_system_and_agent_processes(
    tmp_path: Path,
) -> None:
    src = tmp_path / "notepad.exe"
    src.write_bytes(b"notepad-binary-e6")
    renamed = tmp_path / "game.exe"
    shutil.copy2(src, renamed)

    src_hash = compute_file_hash(str(src))
    assert src_hash is not None

    policy = {
        "mode": "whitelist",
        "rules": [
            {"match_type": "hash", "value": src_hash, "action": "block", "group": "game"},
            {"match_type": "name", "value": "game.exe", "action": "allow", "group": "study"},
        ],
    }

    # Whitelist mode must never touch core Windows processes or Agent binaries
    for name in ("csrss.exe", "svchost.exe", "explorer.exe", "OGKAgent.exe", "OGKAgentTray.exe"):
        action, _, reason = evaluate_app(RunningApp(pid=1111, name=name, exe_path=None), policy)
        assert action == "allow"
        assert reason == "system_protected"

    # Hash match overrides allow-by-name even when notepad.exe was renamed to game.exe
    action, group, reason = evaluate_app(
        RunningApp(pid=7777, name="game.exe", exe_path=str(renamed)),
        policy,
    )
    assert action == "block"
    assert group == "game"
    assert reason == "rule_hash_block"


def test_app_controller_worker_flushes_session_on_lock_and_stop(
    isolated_agent_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = AgentRuntime(start_network=False)
    runtime.device_id = "dev-e6"
    runtime.child_id = "child-e6"
    runtime._user_fg_process = "winword.exe"

    monkeypatch.setattr(ac, "scan_running_processes", lambda: [])
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: [])

    worker = AppControllerWorker(runtime=runtime, interval_sec=0.05)
    worker.step()
    worker._thread = None  # ensure start spawns cleanly
    runtime._user_fg_process = "chrome.exe"
    worker.step()

    # Locking device flushes active chrome.exe session cleanly
    runtime.lock_device("quota_exceeded")
    worker.step()

    events = event_queue.get_pending_batch(50)
    app_events = [
        (e["type"], e["subject"]) for e in events if e["type"] in ("app_start", "app_stop")
    ]
    assert app_events == [
        ("app_start", "winword.exe"),
        ("app_stop", "winword.exe"),
        ("app_start", "chrome.exe"),
        ("app_stop", "chrome.exe"),
    ]

    # Starting and stopping via AgentRuntime lifecycle joins worker thread cleanly
    worker.start()
    assert worker._thread is not None and worker._thread.is_alive()
    worker.stop()
    assert not worker._thread.is_alive()


def test_agent_runtime_wires_app_controller_worker(
    isolated_agent_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ac, "scan_running_processes", lambda: [])
    runtime = AgentRuntime(start_network=False)
    runtime.start()
    try:
        assert runtime.screen_time is not None
        assert runtime.app_controller_worker is not None
        assert isinstance(runtime.app_controller_worker, AppControllerWorker)
        assert isinstance(runtime.app_controller_worker.controller, AppController)
    finally:
        runtime.stop()
