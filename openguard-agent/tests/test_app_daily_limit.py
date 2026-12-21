"""Giới hạn phút riêng cho từng ứng dụng (Blacklist: "notepad.exe · 10 phút")."""

from __future__ import annotations

from pathlib import Path

import psutil
import pytest

from agent.core import app_controller as ac
from agent.core import config as cfg
from agent.core import local_store, notifier
from agent.core.app_controller import AppController, RunningApp
from agent.core.foreground_app import app_limit_key, find_app_limit
from agent.tray.kid_text import nt4_text

POLICY = {
    "app_rules": {
        "mode": "blacklist",
        "rules": [
            {
                "match_type": "name",
                "value": "notepad.exe",
                "action": "allow",
                "group": "other",
                "daily_limit_min": 10,
            },
            {"match_type": "name", "value": "game.exe", "action": "block", "group": "game"},
        ],
    }
}


class _Enforcer:
    def get_content(self) -> dict:
        return POLICY

    def get_current_policy_id(self) -> str:
        return "pol-1"


class _ScreenTime:
    def __init__(self, used: dict[str, int]) -> None:
        self.used = used

    def get_group_remaining_sec(self, group: str) -> int | None:
        return None

    def get_app_used_sec(self, name: str) -> int:
        return self.used.get(app_limit_key(name), 0)


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    notifier.pop_pending_notifications()
    terminated: list[int] = []
    monkeypatch.setattr(
        ac,
        "scan_running_processes",
        lambda: [RunningApp(pid=500, name="notepad.exe", exe_path=r"C:\Tools\notepad.exe")],
    )
    monkeypatch.setattr(ac, "terminate_process", lambda pid: terminated.append(pid) or True)
    monkeypatch.setattr(AppController, "_safe_to_terminate", staticmethod(lambda *a: True))
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: [])
    return terminated


def test_find_app_limit_matches_name_with_or_without_exe() -> None:
    assert find_app_limit(POLICY, "NOTEPAD.EXE") == ("notepad", 10)
    assert find_app_limit(POLICY, "notepad") == ("notepad", 10)
    assert find_app_limit(POLICY, "game.exe") is None  # luật chặn hẳn, không có phút
    assert find_app_limit(POLICY, None) is None


def test_app_runs_while_minutes_remain(env) -> None:
    controller = AppController(_Enforcer(), screen_time_counter=_ScreenTime({"notepad": 599}))
    assert controller.enforce_once() == []
    assert env == []


def test_app_closed_with_clear_reason_when_minutes_used_up(env) -> None:
    controller = AppController(_Enforcer(), screen_time_counter=_ScreenTime({"notepad": 600}))
    blocked = controller.enforce_once()
    assert [a.name for a in blocked] == ["notepad.exe"]
    assert env == [500]
    notif = notifier.pop_pending_notifications()[0]
    assert notif["reason_code"] == "app_limit_exhausted:notepad.exe"
    assert "time limit for this app" in notif["reason"]
    title, body = nt4_text(notif)
    assert "số phút" in body


def test_screen_time_counts_foreground_limited_app(tmp_path: Path, monkeypatch) -> None:
    import time
    from datetime import datetime

    from agent.core.screen_time import TICK_INTERVAL_SEC, ScreenTimeCounter

    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    day = datetime(2026, 12, 14, 10, 0)
    monkeypatch.setattr(ScreenTimeCounter, "_safe_today_str", lambda self: "2026-12-14")

    class _Runtime:
        _extra_minutes_today = 0
        _user_idle_sec = 1.0
        _user_fg_process = "notepad.exe"
        _user_session_locked = False
        _user_telemetry_at = time.monotonic()

        def get_effective_policy(self) -> dict:
            return dict(POLICY, quota_weekday_min=600)

        def is_locked(self) -> bool:
            return False

    def make() -> ScreenTimeCounter:
        c = ScreenTimeCounter(_Runtime())
        c._safe_now = lambda: day  # type: ignore[method-assign]
        c.clock_guard.check = lambda: None  # type: ignore[method-assign]
        return c

    c = make()
    for _ in range(3):
        c.runtime._user_telemetry_at = time.monotonic()
        c._tick(TICK_INTERVAL_SEC, now=day)
    assert c.get_app_used_sec("notepad.exe") == 3 * TICK_INTERVAL_SEC

    # Bộ đếm theo ứng dụng được lưu lại và nạp lại khi Agent khởi động lại cùng ngày
    assert make().get_app_used_sec("Notepad.EXE") == 3 * TICK_INTERVAL_SEC
