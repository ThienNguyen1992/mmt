"""Bộ đếm thời gian màn hình và kiểm soát hạn mức ngày/nhóm ứng dụng cho OpenGuard Kids."""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from typing import Any, Callable

from shared.schedule_utils import is_allowed_now

from agent.core.clock_guard import ClockGuard
from agent.core.config import load_config
from agent.core.event_queue import enqueue_event
from agent.core.foreground_app import get_foreground_app_group
from agent.core.idle_detector import IdleDetector
from agent.core.local_store import get_state, set_state
from agent.core.notifier import push_notification
from agent.core.session_lock_monitor import SessionLockMonitor

# Chu kỳ mỗi nhịp đếm thời gian sử dụng máy (giây)
TICK_INTERVAL_SEC = 5
# Chu kỳ kiểm tra lịch tuần (giây): ngắn để khóa máy ngoài khung giờ trong vòng 5 giây
SCHEDULE_CHECK_INTERVAL_SEC = 1
# Các mốc cảnh báo sắp hết giờ gửi thông báo cho trẻ (phút còn lại)
WARNING_MARKS_MIN = [10, 5, 1]
# Thời gian ân hạn mặc định (giây) để trẻ lưu bài trước khi khóa cứng máy
GRACE_PERIOD_SEC = 60
# Telemetry Tray cũ hơn ngưỡng này (giây) bị bỏ qua, quay về đo trực tiếp từ OS
TRAY_TELEMETRY_MAX_AGE_SEC = 30


class ScreenTimeCounter:
    """Theo dõi thời lượng sử dụng máy hằng ngày so với quota ngày thường/cuối tuần và lịch tuần."""

    def __init__(
        self,
        runtime: Any,
        grace_period_sec: int = GRACE_PERIOD_SEC,
        on_grace_start: Callable[[int], None] | None = None,
    ) -> None:
        """Khởi tạo bộ đếm thời gian màn hình, nạp ClockGuard/Idle/SessionLock và số liệu ngày.

        Ví dụ Input: runtime=agent_runtime, grace_period_sec=60
        Ví dụ Output: None
        """
        self.runtime = runtime
        self.grace_period_sec = max(0, int(grace_period_sec))
        self.on_grace_start = on_grace_start
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()

        self.clock_guard = ClockGuard(on_tamper_event=self._on_clock_tamper)
        self.idle_detector = IdleDetector()
        self.session_lock_monitor = SessionLockMonitor()
        self._current_date = self._safe_today_str()
        self._quota_used_sec: int = 0
        self._quota_used_sec_by_group: dict[str, int] = {}
        self._schedule_locked: bool = False
        self._schedule_override_until: datetime | None = None
        self._locked_emitted_reason: str | None = None
        self._sent_warnings: set[int] = set()
        self._in_grace: bool = False
        self._grace_elapsed_sec: int = 0
        self._exhausted_groups_notified: set[str] = set()
        self._load_today_usage()

    def _on_clock_tamper(self, info: dict[str, Any]) -> None:
        """Xử lý sự kiện phát hiện gian lận đồng hồ: đẩy cảnh báo NT4 và xếp hàng sự kiện.

        Ví dụ Input: info={"kind": "same_boot_drift", "drift_sec": -3600}
        Ví dụ Output: None
        """
        cfg = load_config()
        drift_sec = int(info.get("drift_sec", 0))
        push_notification(
            "clock_tamper",
            {"drift_sec": drift_sec, "message": "Unusual system clock change detected!"},
        )
        enqueue_event(
            event_type="clock_tamper_detected",
            subject=f"{info.get('kind', 'drift')}:{drift_sec}s",
            device_id=cfg.get("device_id") or None,
            child_id=cfg.get("child_id") or None,
        )

    def _tray_telemetry(self) -> tuple[bool | None, float | None, str | None]:
        """Trả về (session_locked, idle_sec, fg_process) từ Tray nếu còn mới, ngược lại toàn None.

        Ví dụ Output: (False, 3.2, "chrome.exe")
        """
        at = getattr(self.runtime, "_user_telemetry_at", None)
        if at is not None and time.monotonic() - float(at) > TRAY_TELEMETRY_MAX_AGE_SEC:
            return None, None, None
        return (
            getattr(self.runtime, "_user_session_locked", None),
            getattr(self.runtime, "_user_idle_sec", None),
            getattr(self.runtime, "_user_fg_process", None),
        )

    def _safe_now(self) -> datetime:
        """Lấy thời gian hiện tại đã qua hiệu chỉnh chống gian lận từ ClockGuard.

        Ví dụ Output: datetime(2026, 12, 12, 14, 30, 0)
        """
        return self.clock_guard.get_safe_now()

    def _safe_today_str(self) -> str:
        """Trả về chuỗi ngày hiện tại dạng `YYYY-MM-DD` theo đồng hồ an toàn.

        Ví dụ Output: "2026-12-12"
        """
        return self._safe_now().strftime("%Y-%m-%d")

    def _get_effective_content(self) -> dict[str, Any]:
        """Lấy nội dung policy hiệu lực (đã tính FailMode) từ `runtime`.

        Ví dụ Output: {"quota_weekday_min": 120, "weekly_schedule": "..."}
        """
        raw = self.runtime.get_effective_policy() or {}
        if isinstance(raw.get("policy"), dict):
            return raw["policy"]
        return raw

    def _get_quota_limit_sec(self, content: dict[str, Any], now: datetime) -> int:
        """Tính tổng giới hạn thời lượng trong ngày (giây), gồm cả phút thưởng thêm hôm nay.

        Ví dụ Input: content={"quota_weekday_min": 120}, now=datetime(2026, 12, 11, 15, 0)
        Ví dụ Output: 7200
        """
        is_weekend = now.weekday() >= 5
        base_min = int(
            content.get("quota_weekend_min", 180)
            if is_weekend
            else content.get("quota_weekday_min", 120)
        )
        extra_min = max(0, int(getattr(self.runtime, "_extra_minutes_today", 0) or 0))
        return max(0, (base_min + extra_min) * 60)

    def get_quota_remaining_sec(self) -> int:
        """Trả về số giây sử dụng máy còn lại trong ngày hôm nay.

        Ví dụ Output: 3540
        """
        with self._lock:
            now = self._safe_now()
            content = self._get_effective_content()
            limit = self._get_quota_limit_sec(content, now)
            return max(0, limit - self._quota_used_sec)

    def get_group_remaining_sec(self, group: str) -> int | None:
        """Trả về số giây còn lại của một nhóm ứng dụng, hoặc None nếu nhóm không giới hạn.

        Ví dụ Input: group="gaming"
        Ví dụ Output: 1800 (hoặc None nếu không cấu hình hạn mức cho nhóm)
        """
        with self._lock:
            content = self._get_effective_content()
            group_quotas = (content.get("app_rules") or {}).get("group_quotas_min") or {}
            if group not in group_quotas:
                return None
            limit_sec = max(0, int(group_quotas[group]) * 60)
            used_sec = self._quota_used_sec_by_group.get(group, 0)
            return max(0, limit_sec - used_sec)

    def is_group_exhausted(self, group: str) -> bool:
        """Kiểm tra nhóm ứng dụng `group` đã dùng hết ngân sách thời gian trong ngày chưa.

        Ví dụ Input: group="gaming"
        Ví dụ Output: True (nếu hết giờ) hoặc False
        """
        rem = self.get_group_remaining_sec(group)
        return rem is not None and rem <= 0

    def get_exhausted_groups(self) -> set[str]:
        """Trả về tập tên các nhóm ứng dụng đã sử dụng hết ngân sách hôm nay.

        Ví dụ Output: {"gaming", "social_media"}
        """
        with self._lock:
            content = self._get_effective_content()
            group_quotas = (content.get("app_rules") or {}).get("group_quotas_min") or {}
            exhausted: set[str] = set()
            for grp, mins in group_quotas.items():
                limit_sec = max(0, int(mins) * 60)
                if self._quota_used_sec_by_group.get(grp, 0) >= limit_sec:
                    exhausted.add(str(grp))
            return exhausted

    def _load_today_usage(self) -> None:
        """Nạp thời lượng đã dùng trong ngày hôm nay từ bảng `agent_state` của SQLite."""
        saved_date = get_state("usage_date", "")
        if saved_date == self._current_date:
            self._quota_used_sec = int(get_state("quota_used_sec", "0") or 0)
            raw_groups = get_state("quota_used_sec_by_group", "{}") or "{}"
            try:
                parsed = json.loads(raw_groups)
                if isinstance(parsed, dict):
                    self._quota_used_sec_by_group = {str(k): int(v) for k, v in parsed.items()}
                else:
                    self._quota_used_sec_by_group = {}
            except (ValueError, TypeError):
                self._quota_used_sec_by_group = {}
        else:
            self._quota_used_sec = 0
            self._quota_used_sec_by_group = {}
            self._save_today_usage()

    def _save_today_usage(self) -> None:
        """Lưu bền vững ngày hiện tại, tổng giây đã dùng và giây theo từng nhóm vào SQLite."""
        set_state("usage_date", self._current_date)
        set_state("quota_used_sec", str(self._quota_used_sec))
        set_state("quota_used_sec_by_group", json.dumps(self._quota_used_sec_by_group))

    def reset_counters(self) -> None:
        """Đặt lại toàn bộ bộ đếm sử dụng, cảnh báo và trạng thái ân hạn về 0."""
        with self._lock:
            self._current_date = self._safe_today_str()
            self._quota_used_sec = 0
            self._quota_used_sec_by_group = {}
            self._sent_warnings.clear()
            self._locked_emitted_reason = None
            self._schedule_locked = False
            self._in_grace = False
            self._grace_elapsed_sec = 0
            self._exhausted_groups_notified.clear()
            self._save_today_usage()

    def grant_unlock_window(self, extra_minutes: int = 0) -> None:
        """Xóa trạng thái khóa/ân hạn và tạm cho phép vượt khung giờ khi phụ huynh mở khóa.

        Ví dụ Input: extra_minutes=15
        Ví dụ Output: None
        """
        with self._lock:
            self._in_grace = False
            self._grace_elapsed_sec = 0
            self._locked_emitted_reason = None
            self._schedule_locked = False
            if extra_minutes > 0:
                from datetime import timedelta

                self._schedule_override_until = self._safe_now() + timedelta(
                    minutes=int(extra_minutes)
                )

    def _rollover_if_new_day(self, today_str: str) -> None:
        """Reset bộ đếm và mở khóa nếu vừa sang ngày mới (khi lý do khóa là hết quota ngày cũ).

        Ví dụ Input: today_str="2026-12-13"
        Ví dụ Output: None
        """
        if today_str == self._current_date:
            return
        self._current_date = today_str
        self._quota_used_sec = 0
        self._quota_used_sec_by_group = {}
        self._sent_warnings.clear()
        self._locked_emitted_reason = None
        self._in_grace = False
        self._grace_elapsed_sec = 0
        self._exhausted_groups_notified.clear()
        if hasattr(self.runtime, "_extra_minutes_today"):
            self.runtime._extra_minutes_today = 0
        if getattr(self.runtime, "_lock_reason", "") == "quota_exceeded" and hasattr(
            self.runtime, "unlock_device"
        ):
            self.runtime.unlock_device()
        self._save_today_usage()

    def _emit_lock(self, reason: str, policy_id: str | None = None) -> None:
        """Kích hoạt khóa thiết bị trên `runtime` và xếp hàng sự kiện `locked` (chống gửi lặp).

        Ví dụ Input: reason="quota_exceeded", policy_id="5"
        Ví dụ Output: None
        """
        if self._locked_emitted_reason == reason:
            return
        self.runtime.lock_device(reason)
        self._locked_emitted_reason = reason
        cfg = load_config()
        enqueue_event(
            event_type="locked",
            subject=reason,
            policy_id=policy_id,
            device_id=cfg.get("device_id") or None,
            child_id=cfg.get("child_id") or None,
        )

    def _check_warnings_and_lock(
        self,
        remaining_sec: int,
        limit_sec: int,
        elapsed_sec: int = TICK_INTERVAL_SEC,
        policy_id: str | None = None,
    ) -> None:
        """Kiểm tra các mốc cảnh báo sắp hết giờ (10/5/1 phút), giai đoạn ân hạn và khóa máy.

        Ví dụ Input: remaining_sec=295, limit_sec=7200, elapsed_sec=5, policy_id="5"
        Ví dụ Output: None (gửi thông báo còn 5 phút nếu chưa gửi trước đó)
        """
        cfg = load_config()
        for mark_min in WARNING_MARKS_MIN:
            threshold_sec = mark_min * 60
            if remaining_sec > threshold_sec:
                self._sent_warnings.discard(mark_min)
                continue
            if (
                0 < remaining_sec <= threshold_sec
                and limit_sec >= threshold_sec
                and mark_min not in self._sent_warnings
            ):
                self._sent_warnings.add(mark_min)
                push_notification(
                    "quota_warning",
                    {
                        "minutes_left": mark_min,
                        "message": f"{mark_min} minute(s) of screen time remaining today!",
                    },
                )
                enqueue_event(
                    event_type="quota_warning",
                    subject=f"{mark_min}_min_left",
                    policy_id=policy_id,
                    device_id=cfg.get("device_id") or None,
                    child_id=cfg.get("child_id") or None,
                )

        if remaining_sec > 0:
            self._in_grace = False
            self._grace_elapsed_sec = 0
            return

        if self.grace_period_sec <= 0:
            self._emit_lock("quota_exceeded", policy_id=policy_id)
            return

        if not self._in_grace:
            self._in_grace = True
            self._grace_elapsed_sec = 0
            push_notification(
                "grace_period",
                {
                    "seconds": self.grace_period_sec,
                    "message": (
                        f"Time is up! Device will lock in {self.grace_period_sec} seconds. "
                        "Please save your work."
                    ),
                },
            )
            if self.on_grace_start:
                self.on_grace_start(self.grace_period_sec)
            return

        self._grace_elapsed_sec += max(0, int(elapsed_sec))
        if self._grace_elapsed_sec >= self.grace_period_sec:
            self._emit_lock("quota_exceeded", policy_id=policy_id)

    def check_schedule(self, now: datetime | None = None) -> bool:
        """Khóa máy nếu đang ngoài khung giờ cho phép, mở lại khi vào khung; trả True nếu đang khóa.

        Được gọi mỗi giây (nhẹ, không ghi SQLite) để máy khóa trong vòng 5 giây theo đề bài F1.

        Ví dụ Input: now=datetime(2026, 12, 14, 22, 0)
        Ví dụ Output: True (22:00 nằm ngoài lịch tuần nên máy bị khóa)
        """
        with self._lock:
            current_now = now or self._safe_now()
            content = self._get_effective_content()
            policy_id = str(content.get("policy_id")) if content.get("policy_id") else None
            weekly_schedule = content.get("weekly_schedule") or ("A" * 336)
            override_active = (
                self._schedule_override_until is not None
                and current_now < self._schedule_override_until
            )
            if not is_allowed_now(weekly_schedule, current_now) and not override_active:
                self._schedule_locked = True
                self._emit_lock("outside_weekly_schedule", policy_id=policy_id)
                return True

            if self._schedule_locked:
                self._schedule_locked = False
                if getattr(self.runtime, "_lock_reason", "") == "outside_weekly_schedule":
                    self.runtime.unlock_device()
                    self._locked_emitted_reason = None
            return False

    def _tick(self, elapsed_sec: int = TICK_INTERVAL_SEC, now: datetime | None = None) -> None:
        """Thực hiện một nhịp kiểm tra lịch tuần, trạng thái khóa/idle và cộng dồn thời lượng.

        Ví dụ Input: elapsed_sec=5, now=datetime(2026, 12, 12, 14, 30, 0)
        Ví dụ Output: None
        """
        with self._lock:
            self.clock_guard.check()
            current_now = now or self._safe_now()
            self._rollover_if_new_day(current_now.strftime("%Y-%m-%d"))

            is_locked_fn = getattr(self.runtime, "is_locked", None)
            if callable(is_locked_fn) and not is_locked_fn():
                self._locked_emitted_reason = None

            if self.check_schedule(current_now):
                return

            content = self._get_effective_content()
            policy_id = str(content.get("policy_id")) if content.get("policy_id") else None

            if callable(is_locked_fn) and is_locked_fn():
                return

            # Tray chạy trong phiên người dùng nên trạng thái khóa nó báo là chuẩn nhất.
            # Không OR thêm phép đo của chính service: trong Session 0 phép đo đó luôn
            # báo "đang khóa" và làm bộ đếm không bao giờ trừ.
            override_session, override_idle, override_fg = self._tray_telemetry()
            if self.session_lock_monitor.is_locked(override_session):
                return

            if self.idle_detector.is_idle(override_idle_sec=override_idle):
                return

            inc = max(0, int(elapsed_sec))
            self._quota_used_sec += inc

            _, fg_group = get_foreground_app_group(content, override_process_name=override_fg)
            if fg_group:
                self._quota_used_sec_by_group[fg_group] = (
                    self._quota_used_sec_by_group.get(fg_group, 0) + inc
                )
                self._check_group_quota(content, fg_group, policy_id=policy_id)

            limit_sec = self._get_quota_limit_sec(content, current_now)
            self._save_today_usage()
            remaining_sec = max(0, limit_sec - self._quota_used_sec)
            self._check_warnings_and_lock(
                remaining_sec, limit_sec, elapsed_sec=elapsed_sec, policy_id=policy_id
            )

    def _check_group_quota(
        self, content: dict[str, Any], group: str, policy_id: str | None = None
    ) -> None:
        """Kiểm tra nhóm ứng dụng `group` đã chạm hạn mức ngày chưa để báo NT4 và log event.

        Ví dụ Input: content={"app_rules": {"group_quotas_min": {"gaming": 30}}},
            group="gaming", policy_id="5"
        Ví dụ Output: None
        """
        group_quotas = (content.get("app_rules") or {}).get("group_quotas_min") or {}
        if group not in group_quotas:
            return
        limit_sec = max(0, int(group_quotas[group]) * 60)
        used_sec = self._quota_used_sec_by_group.get(group, 0)
        if used_sec >= limit_sec and group not in self._exhausted_groups_notified:
            self._exhausted_groups_notified.add(group)
            cfg = load_config()
            push_notification(
                "group_quota_exhausted",
                {
                    "group": group,
                    "message": f"App group '{group}' has reached its daily limit!",
                },
            )
            enqueue_event(
                event_type="group_quota_exhausted",
                subject=group,
                policy_id=policy_id,
                device_id=cfg.get("device_id") or None,
                child_id=cfg.get("child_id") or None,
            )

    def start(self) -> None:
        """Khởi động bộ giám sát khóa phiên Windows và luồng đếm thời gian màn hình."""
        if self._thread is not None and self._thread.is_alive():
            return
        self.session_lock_monitor.start()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="screen-time", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Dừng luồng đếm thời gian màn hình và giải phóng bộ giám sát khóa phiên."""
        self._stop_event.set()
        self.session_lock_monitor.stop()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _run_loop(self) -> None:
        """Vòng lặp nền: kiểm tra lịch tuần mỗi giây, cộng giờ sử dụng mỗi `TICK_INTERVAL_SEC`."""
        next_tick = time.monotonic() + TICK_INTERVAL_SEC
        while not self._stop_event.wait(SCHEDULE_CHECK_INTERVAL_SEC):
            try:
                now_mono = time.monotonic()
                if now_mono >= next_tick:
                    # Trễ quá một nhịp (máy ngủ, treo): chỉ cộng một nhịp, không cộng bù
                    lag = now_mono - next_tick
                    next_tick = (
                        now_mono + TICK_INTERVAL_SEC - (lag if lag < TICK_INTERVAL_SEC else 0)
                    )
                    self._tick(TICK_INTERVAL_SEC)
                else:
                    self.check_schedule()
            except Exception:
                time.sleep(0.1)
