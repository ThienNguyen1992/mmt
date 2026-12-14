"""Tests for OGK-057: AppController blocks apps, sends NT4 notification, and dedupes events."""

from __future__ import annotations

from pathlib import Path

import psutil
import pytest

from agent.core import app_controller as ac
from agent.core import config as cfg
from agent.core import event_queue, local_store, notifier
from agent.core.app_controller import AppController, RunningApp


class _FakeEnforcer:
    def __init__(self, content: dict, policy_id: str = "pol-1") -> None:
        self._content = content
        self._policy_id = policy_id

    def get_content(self) -> dict:
        return self._content

    def get_current_policy_id(self) -> str:
        return self._policy_id


class _FakeScreenTime:
    def __init__(self, remaining_by_group: dict[str, int]) -> None:
        self._remaining = remaining_by_group

    def get_group_remaining_sec(self, group: str) -> int | None:
        return self._remaining.get(group)


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    notifier.pop_pending_notifications()
    return tmp_path / "ogk_agent.db"


def test_enforce_once_notifies_child_once_and_records_blocked_app_event(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    policy = {
        "app_rules": {
            "mode": "blacklist",
            "rules": [
                {"match_type": "name", "value": "steam.exe", "action": "block", "group": "game"}
            ],
        }
    }
    alive_pids = {9001}
    terminated: list[int] = []

    monkeypatch.setattr(
        ac,
        "scan_running_processes",
        lambda: [
            RunningApp(pid=9001, name="steam.exe", exe_path=r"C:\Steam\steam.exe"),
            RunningApp(pid=9002, name="winword.exe", exe_path=r"C:\Office\winword.exe"),
        ],
    )
    monkeypatch.setattr(ac, "terminate_process", lambda pid: terminated.append(pid) or True)
    monkeypatch.setattr(
        psutil,
        "process_iter",
        lambda attrs=None: [type("P", (), {"pid": p})() for p in alive_pids],
    )

    hook_calls: list[tuple[str, str | None, str]] = []
    controller = AppController(
        _FakeEnforcer(policy),
        on_block_event=lambda app, grp, rsn: hook_calls.append((app.name, grp, rsn)),
    )

    blocked_1 = controller.enforce_once()
    # Second scan while PID 9001 is still listed -> should not spam notification or event
    blocked_2 = controller.enforce_once()

    assert [a.name for a in blocked_1] == ["steam.exe"]
    assert [a.name for a in blocked_2] == ["steam.exe"]
    assert terminated == [9001, 9001]
    assert len(hook_calls) == 1

    notifs = notifier.pop_pending_notifications()
    assert len(notifs) == 1
    assert notifs[0]["type"] == "blocked_app"
    assert notifs[0]["app_name"] == "steam.exe"
    assert notifs[0]["rule_owner"] == "Parent"
    assert "restricted" in notifs[0]["reason"]

    events = [e for e in event_queue.get_pending_batch(50) if e["type"] == "blocked_app"]
    assert len(events) == 1
    assert events[0]["subject"] == "steam.exe"


def test_exhausted_group_budget_blocks_allowed_game_with_clear_reason(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    policy = {
        "app_rules": {
            "mode": "blacklist",
            "rules": [
                {"match_type": "name", "value": "roblox.exe", "action": "allow", "group": "game"}
            ],
            "group_quotas_min": {"game": 30},
        }
    }
    monkeypatch.setattr(
        ac,
        "scan_running_processes",
        lambda: [RunningApp(pid=9100, name="roblox.exe", exe_path=r"C:\Roblox\roblox.exe")],
    )
    monkeypatch.setattr(ac, "terminate_process", lambda pid: True)
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: [])

    controller = AppController(
        _FakeEnforcer(policy),
        screen_time_counter=_FakeScreenTime({"game": 0}),
    )
    blocked = controller.enforce_once()
    assert [a.name for a in blocked] == ["roblox.exe"]

    notifs = notifier.pop_pending_notifications()
    assert len(notifs) == 1
    assert "Daily time budget" in notifs[0]["reason"]
