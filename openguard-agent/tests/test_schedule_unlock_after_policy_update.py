"""Đổi lịch từ khóa (B) sang mở (A) khi máy đang bị khóa vì ngoài khung giờ phải mở khóa được.

Lỗi gốc: nhận policy mới -> reset_counters() xóa `_schedule_locked`; check_schedule() thấy giờ đã
được phép nhưng không mở khóa vì cờ đã mất -> `_lock_flag` kẹt True, Tray khóa phiên mỗi giây.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from agent.core import config as cfg
from agent.core import local_store
from agent.core.screen_time import ScreenTimeCounter
from agent.service.agent_runtime import AgentRuntime

NOW = datetime(2026, 12, 21, 10, 0)  # thứ Hai 10:00 -> ô thứ 20 của ngày 0
SLOT = 0 * 48 + 20


def _schedule(slot_char: str) -> str:
    chars = ["A"] * 336
    chars[SLOT] = slot_char
    return "".join(chars)


class _Runtime:
    def __init__(self) -> None:
        self.policy: dict[str, Any] = {"quota_weekday_min": 600, "weekly_schedule": _schedule("B")}
        self._extra_minutes_today = 0
        self._lock_flag = False
        self._lock_reason = ""
        self.screen_time: ScreenTimeCounter | None = None

    def get_effective_policy(self) -> dict[str, Any]:
        return self.policy

    def is_locked(self) -> bool:
        return self._lock_flag

    def lock_device(self, reason: str) -> None:
        self._lock_flag = True
        self._lock_reason = reason

    def unlock_device(self, extra_minutes: int = 0) -> None:
        self._lock_flag = False
        self._lock_reason = ""
        if self.screen_time:
            self.screen_time.grant_unlock_window(extra_minutes)

    def on_policy_updated(self) -> None:
        AgentRuntime._on_policy_updated(self, self.policy)  # type: ignore[arg-type]


@pytest.fixture()
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    rt = _Runtime()
    c = ScreenTimeCounter(rt)
    c._safe_now = lambda: NOW  # type: ignore[method-assign]
    rt.screen_time = c
    return c, rt


def test_schedule_change_b_to_a_unlocks_after_policy_update(world) -> None:
    c, rt = world
    assert c.check_schedule(NOW) is True  # v10: 10:00 là B -> khóa
    assert rt._lock_flag and rt._lock_reason == "outside_weekly_schedule"

    rt.policy = {**rt.policy, "weekly_schedule": _schedule("A")}  # v11: 10:00 là A
    rt.on_policy_updated()
    c.reset_counters()  # vd. lệnh xóa dữ liệu cục bộ cũng xóa `_schedule_locked`
    assert c.check_schedule(NOW) is False
    assert rt._lock_flag is False  # không còn kẹt khóa


def test_still_outside_schedule_after_update_stays_locked(world) -> None:
    c, rt = world
    c.check_schedule(NOW)
    rt.on_policy_updated()  # policy mới vẫn khóa 10:00
    assert c.check_schedule(NOW) is True
    assert rt._lock_flag and rt._lock_reason == "outside_weekly_schedule"


def test_other_lock_reasons_are_not_released_by_schedule(world) -> None:
    c, rt = world
    rt.policy = {**rt.policy, "weekly_schedule": _schedule("A")}
    rt.lock_device("parent_emergency_lock")  # phụ huynh bấm Khóa ngay
    assert c.check_schedule(NOW) is False
    assert rt._lock_flag and rt._lock_reason == "parent_emergency_lock"


def _use(c: ScreenTimeCounter, minutes: int) -> None:
    c._quota_used_sec = minutes * 60
    c._save_today_usage()


def test_saving_policy_keeps_time_already_used(world) -> None:
    c, rt = world
    rt.policy = {"quota_weekday_min": 90, "weekly_schedule": "A" * 336}
    _use(c, 60)
    rt.policy = {**rt.policy, "quota_weekday_min": 120}  # phụ huynh lưu policy mới
    rt.on_policy_updated()
    assert c._quota_used_sec == 60 * 60
    assert c.get_quota_remaining_sec() == 60 * 60  # 120 - 60, không phải 120


def test_quota_lock_released_only_if_new_limit_leaves_time(world) -> None:
    c, rt = world
    rt.policy = {"quota_weekday_min": 90, "weekly_schedule": "A" * 336}
    _use(c, 90)
    rt.lock_device("quota_exceeded")

    rt.policy = {**rt.policy, "weekly_schedule": "A" * 336}  # đổi luật khác, quota như cũ
    rt.on_policy_updated()
    assert rt._lock_flag and rt._lock_reason == "quota_exceeded"  # vẫn hết giờ -> giữ khóa

    rt.policy = {**rt.policy, "quota_weekday_min": 100}  # nâng hạn mức
    rt.on_policy_updated()
    assert rt._lock_flag is False
    assert c.get_quota_remaining_sec() == 10 * 60
