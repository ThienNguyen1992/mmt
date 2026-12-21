"""Hồi quy: service chạy trong Session 0 vẫn phải trừ thời gian khi Tray báo máy đang mở.

Lỗi cũ: `_tick` OR thêm `session_lock_monitor.is_locked()` không có override. Trong Session 0,
`OpenInputDesktop` luôn thất bại nên hàm đó luôn trả True, bộ đếm không bao giờ tăng
(Tray luôn hiển thị "còn 15 phút").
"""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from agent.core import config as cfg
from agent.core import idle_detector as idle_mod
from agent.core import local_store
from agent.core import screen_time as st_mod
from agent.core import session_lock_monitor as slm
from agent.core.screen_time import TICK_INTERVAL_SEC, ScreenTimeCounter

DAY = datetime(2026, 12, 14, 10, 0)  # thứ Hai


class _Runtime:
    def __init__(self) -> None:
        self.policy = {"quota_weekday_min": 15}
        self._extra_minutes_today = 0
        self._user_idle_sec: float | None = None
        self._user_fg_process: str | None = None
        self._user_session_locked: bool | None = None
        self._user_telemetry_at: float | None = None
        self._lock_flag = False
        self._lock_reason = ""

    def get_effective_policy(self) -> dict[str, Any]:
        return self.policy

    def is_locked(self) -> bool:
        return self._lock_flag

    def lock_device(self, reason: str) -> None:
        self._lock_flag = True
        self._lock_reason = reason

    def unlock_device(self) -> None:
        self._lock_flag = False

    def tray_says(self, locked: bool, idle: float = 1.0) -> None:
        self._user_session_locked = locked
        self._user_idle_sec = idle
        self._user_fg_process = "chrome.exe"
        self._user_telemetry_at = time.monotonic()


@pytest.fixture()
def counter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[ScreenTimeCounter, _Runtime]:
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    rt = _Runtime()
    c = ScreenTimeCounter(rt)
    c._safe_now = lambda: DAY  # type: ignore[method-assign]
    c.clock_guard.check = lambda: None  # type: ignore[method-assign]
    return c, rt


def _simulate_service_in_session0(c: ScreenTimeCounter, monkeypatch: pytest.MonkeyPatch) -> None:
    """Giả lập service: luồng WTS đang chạy, OpenInputDesktop thất bại (=> 'locked')."""

    class _AliveThread:
        def is_alive(self) -> bool:
            return True

    c.session_lock_monitor._hook_os = True
    c.session_lock_monitor._thread = _AliveThread()  # type: ignore[assignment]
    monkeypatch.setattr(slm, "is_workstation_locked", lambda: True)


def test_counts_when_tray_reports_unlocked_even_if_service_probe_says_locked(
    counter: tuple[ScreenTimeCounter, _Runtime], monkeypatch: pytest.MonkeyPatch
) -> None:
    c, rt = counter
    _simulate_service_in_session0(c, monkeypatch)
    rt.tray_says(locked=False)

    for _ in range(12):  # 1 phút
        c._tick(TICK_INTERVAL_SEC, now=DAY)

    assert c._quota_used_sec == 60
    assert c.get_quota_remaining_sec() == 14 * 60


def test_tray_reporting_locked_still_pauses(
    counter: tuple[ScreenTimeCounter, _Runtime], monkeypatch: pytest.MonkeyPatch
) -> None:
    c, rt = counter
    rt.tray_says(locked=True)
    c._tick(TICK_INTERVAL_SEC, now=DAY)
    assert c._quota_used_sec == 0


def test_stale_tray_telemetry_is_ignored(
    counter: tuple[ScreenTimeCounter, _Runtime], monkeypatch: pytest.MonkeyPatch
) -> None:
    c, rt = counter
    c.session_lock_monitor._hook_os = False
    monkeypatch.setattr(idle_mod, "get_os_idle_seconds", lambda: 0.0)
    rt.tray_says(locked=True, idle=999.0)
    rt._user_telemetry_at = time.monotonic() - st_mod.TRAY_TELEMETRY_MAX_AGE_SEC - 5

    c._tick(TICK_INTERVAL_SEC, now=DAY)
    assert c._quota_used_sec == TICK_INTERVAL_SEC


def test_service_probe_skips_input_desktop_in_session0(monkeypatch: pytest.MonkeyPatch) -> None:
    mon = slm.SessionLockMonitor(hook_os=False)

    class _AliveThread:
        def is_alive(self) -> bool:
            return True

    mon._hook_os = True
    mon._thread = _AliveThread()  # type: ignore[assignment]
    monkeypatch.setattr(slm, "is_workstation_locked", lambda: True)

    monkeypatch.setattr(slm, "is_session_zero", lambda: True)
    assert mon.is_locked() is False

    monkeypatch.setattr(slm, "is_session_zero", lambda: False)
    assert mon.is_locked() is True


def test_os_idle_is_zero_in_session0(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(slm, "is_session_zero", lambda: True)
    monkeypatch.setattr(idle_mod.sys, "platform", "win32")
    assert idle_mod.get_os_idle_seconds() == 0.0


def test_runtime_stamps_tray_telemetry() -> None:
    from agent.service.agent_runtime import AgentRuntime

    rt = AgentRuntime.__new__(AgentRuntime)
    before = time.monotonic()
    rt.update_tray_telemetry(idle_sec=2.0, fg_process="x.exe", session_locked=False)
    assert rt._user_telemetry_at is not None and rt._user_telemetry_at >= before


def test_service_cross_check_pauses_even_if_tray_says_unlocked(
    counter: tuple[ScreenTimeCounter, _Runtime], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Tray báo sai "chưa khóa" nhưng WTS cho thấy phiên đang khóa -> Service vẫn dừng trừ giờ."""
    c, rt = counter
    c.session_lock_monitor._hook_os = True
    monkeypatch.setattr(slm, "is_session_zero", lambda: True)
    rt.tray_says(locked=False)

    monkeypatch.setattr(slm, "has_active_unlocked_user_session", lambda: False)
    for _ in range(12):  # 1 phút ở màn hình khóa
        c._tick(TICK_INTERVAL_SEC, now=DAY)
    assert c._quota_used_sec == 0

    monkeypatch.setattr(slm, "has_active_unlocked_user_session", lambda: True)
    for _ in range(12):  # mở khóa -> trừ lại bình thường
        c._tick(TICK_INTERVAL_SEC, now=DAY)
    assert c._quota_used_sec == 60

    # Không gọi được API WTS (None) thì không được chặn nhầm
    monkeypatch.setattr(slm, "has_active_unlocked_user_session", lambda: None)
    c._tick(TICK_INTERVAL_SEC, now=DAY)
    assert c._quota_used_sec == 60 + TICK_INTERVAL_SEC


def test_service_cross_check_only_runs_in_session0(monkeypatch: pytest.MonkeyPatch) -> None:
    mon = slm.SessionLockMonitor(hook_os=False)
    mon._hook_os = True
    called: list[int] = []
    monkeypatch.setattr(slm, "has_active_unlocked_user_session", lambda: called.append(1) or False)
    monkeypatch.setattr(slm, "is_session_zero", lambda: False)
    assert mon.is_locked(False) is False
    assert called == []


@pytest.mark.parametrize(
    ("wts", "expected"),
    [
        ((0, 1), False),  # đang dùng, đã mở khóa
        ((0, 0), True),  # Start > tài khoản > Lock (màn hình khóa)
        ((4, 1), True),  # đóng cửa sổ Hyper-V / ngắt kết nối RDP
        (None, False),  # không đọc được thì không đoán là khóa
    ],
)
def test_tray_session_lock_uses_wts_flags(
    monkeypatch: pytest.MonkeyPatch, wts: tuple[int, int] | None, expected: bool
) -> None:
    monkeypatch.setattr(slm, "query_wts_session", lambda _sid=0: wts)
    assert slm.is_current_session_locked_wts() is expected
    monkeypatch.setattr(slm, "is_workstation_locked", lambda: False)
    assert slm.is_user_session_locked() is expected
    # Chỉ cần OpenInputDesktop báo khóa là đủ
    monkeypatch.setattr(slm, "is_workstation_locked", lambda: True)
    assert slm.is_user_session_locked() is True


def test_pause_and_resume_are_logged_once_per_change(
    counter: tuple[ScreenTimeCounter, _Runtime], caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    c, rt = counter
    logging.getLogger("screen_time").propagate = True
    with caplog.at_level(logging.INFO, logger="screen_time"):
        rt.tray_says(locked=True)
        for _ in range(3):
            c._tick(TICK_INTERVAL_SEC, now=DAY)
        rt.tray_says(locked=False)
        c._tick(TICK_INTERVAL_SEC, now=DAY)
    texts = [r.getMessage() for r in caplog.records if "trừ giờ" in r.getMessage()]
    assert len(texts) == 2
    assert "Tạm dừng" in texts[0] and "Tiếp tục" in texts[1]
