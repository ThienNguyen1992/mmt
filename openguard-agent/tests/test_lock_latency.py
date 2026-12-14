"""Đề bài F1/F4: ngoài khung giờ máy phải khóa trong vòng 5 giây; lệnh khóa tới Tray nhanh."""

from __future__ import annotations

import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from agent.core import config as cfg
from agent.core import local_store
from agent.core import screen_time as st
from agent.core.session_lock_monitor import SessionLockMonitor

MONDAY_10H = datetime(2026, 12, 14, 10, 0)


class _Runtime:
    def __init__(self, schedule: str) -> None:
        self.policy = {"quota_weekday_min": 120, "weekly_schedule": schedule}
        self._extra_minutes_today = 0
        self._user_idle_sec = 0.0
        self._user_session_locked = False
        self._user_fg_process = None
        self._lock_flag = False
        self._lock_reason = ""
        self.locked_at: float | None = None

    def get_effective_policy(self) -> dict[str, Any]:
        return self.policy

    def is_locked(self) -> bool:
        return self._lock_flag

    def lock_device(self, reason: str) -> None:
        self._lock_flag = True
        self._lock_reason = reason
        self.locked_at = time.monotonic()

    def unlock_device(self) -> None:
        self._lock_flag = False
        self._lock_reason = ""


@pytest.fixture()
def counter_factory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    made: list[st.ScreenTimeCounter] = []

    def make(schedule: str) -> tuple[st.ScreenTimeCounter, _Runtime]:
        rt = _Runtime(schedule)
        c = st.ScreenTimeCounter(rt)
        c.session_lock_monitor = SessionLockMonitor(hook_os=False)
        c._safe_now = lambda: MONDAY_10H  # type: ignore[method-assign]
        c.clock_guard.check = lambda: None  # type: ignore[method-assign]
        made.append(c)
        return c, rt

    yield make
    for c in made:
        c.stop()


def test_check_schedule_locks_and_unlocks(counter_factory) -> None:
    c, rt = counter_factory("B" * 336)
    assert c.check_schedule(MONDAY_10H) is True
    assert rt._lock_reason == "outside_weekly_schedule"

    rt.policy["weekly_schedule"] = "A" * 336
    assert c.check_schedule(MONDAY_10H) is False
    assert rt.is_locked() is False


def test_loop_locks_quickly_even_with_long_usage_tick(
    counter_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Nhịp cộng giờ rất dài: chỉ vòng kiểm tra lịch (mỗi 0.05s ở test) mới khóa được máy
    monkeypatch.setattr(st, "TICK_INTERVAL_SEC", 3600)
    monkeypatch.setattr(st, "SCHEDULE_CHECK_INTERVAL_SEC", 0.05)
    c, rt = counter_factory("B" * 336)
    started = time.monotonic()
    c.start()
    deadline = started + 2.0
    while rt.locked_at is None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert rt.locked_at is not None, "máy không bị khóa ngoài khung giờ"
    assert rt.locked_at - started < 1.0
    assert c._quota_used_sec == 0  # chưa tới nhịp cộng giờ


def test_loop_does_not_backfill_usage_after_sleep(
    counter_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(st, "TICK_INTERVAL_SEC", 5)
    monkeypatch.setattr(st, "SCHEDULE_CHECK_INTERVAL_SEC", 0.01)
    c, _rt = counter_factory("A" * 336)
    ticks: list[int] = []
    c._tick = lambda elapsed=5, now=None: ticks.append(elapsed)  # type: ignore[method-assign]

    clock = {"t": 1000.0}
    monkeypatch.setattr(st.time, "monotonic", lambda: clock["t"])
    t = threading.Thread(target=c._run_loop, daemon=True)
    t.start()
    time.sleep(0.05)
    clock["t"] += 3600  # máy "ngủ" 1 giờ
    time.sleep(0.1)
    c._stop_event.set()
    t.join(timeout=1)
    assert ticks == [5], f"cộng bù sai sau khi ngủ: {ticks}"


def test_tray_polls_service_every_second_and_redraws_less_often(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent.tray import tray_app

    assert tray_app.TRAY_HEARTBEAT_INTERVAL_SEC <= 1.0
    monkeypatch.setattr(tray_app, "TRAY_HEARTBEAT_INTERVAL_SEC", 0.01)

    calls = {"hb": 0, "draw": 0}
    app = tray_app.OpenGuardTrayApp.__new__(tray_app.OpenGuardTrayApp)
    app._stop_event = threading.Event()
    app.bridge = type(
        "B", (), {"send_heartbeat_once": lambda self: calls.__setitem__("hb", calls["hb"] + 1)}
    )()
    app._refresh_tray_visuals = lambda: calls.__setitem__("draw", calls["draw"] + 1)

    th = threading.Thread(target=app._heartbeat_loop, daemon=True)
    th.start()
    time.sleep(0.3)
    app._stop_event.set()
    th.join(timeout=1)
    assert calls["hb"] >= 10
    assert 1 <= calls["draw"] <= calls["hb"] // tray_app.TRAY_VISUAL_REFRESH_EVERY + 1
