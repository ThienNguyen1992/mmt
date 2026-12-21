"""Bộ đếm thời gian màn hình và kiểm soát hạn mức ngày/nhóm ứng dụng cho OpenGuard Kids."""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from typing import Any, Callable

from agent.core.clock_guard import ClockGuard
from agent.core.config import load_config
from agent.core.event_queue import enqueue_event
from agent.core.foreground_app import app_limit_key, find_app_limit, get_foreground_app_group
from agent.core.idle_detector import IdleDetector
from agent.core.local_store import get_states, set_states
from agent.core.logger import get_logger
from agent.core.notifier import push_notification
from agent.core.session_lock_monitor import SessionLockMonitor
from agent.shared_utils.schedule_utils import is_allowed_now

logger = get_logger("screen_time")

# Chu kỳ mỗi nhịp đếm thời gian sử dụng máy (giây)
TICK_INTERVAL_SEC = 5
# Chu kỳ kiểm tra lịch tuần (giây): ngắn để khóa máy ngoài khung giờ trong vòng 5 giây
SCHEDULE_CHECK_INTERVAL_SEC = 1
# Các mốc cảnh báo sắp hết giờ gửi thông báo cho trẻ (phút còn lại)
WARNING_MARKS_MIN = [10, 5, 1]
# Thời gian ân hạn mặc định (giây) để trẻ lưu bài trước khi khóa cứng máy
GRACE_PERIOD_SEC = 60
# Hạn mức mặc định khi policy thiếu trường quota — trùng với mặc định của Server (90/120 phút).
DEFAULT_QUOTA_WEEKDAY_MIN = 90
DEFAULT_QUOTA_WEEKEND_MIN = 120
# Telemetry Tray cũ hơn ngưỡng này (giây) bị bỏ qua, quay về đo trực tiếp từ OS
TRAY_TELEMETRY_MAX_AGE_SEC = 30


class ScreenTimeCounter:
    """Theo dõi thời lượng sử dụng máy hằng ngày so với quota ngày thường/cuối tuần và lịch tuần."""

    # Các bước:
    # 1. Lưu `runtime`, thời gian ân hạn, callback và khởi tạo Event/Thread/RLock.
    # 2. Khởi tạo `ClockGuard`, `IdleDetector`, `SessionLockMonitor`, các bộ đếm ngày/nhóm và nạp dữ liệu hôm nay.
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

        self.clock_guard = ClockGuard(
            on_tamper_event=self._on_clock_tamper, on_forward_jump=self._on_clock_forward_jump
        )
        self.idle_detector = IdleDetector()
        self.session_lock_monitor = SessionLockMonitor()
        self._current_date = self._safe_today_str()
        self._quota_used_sec: int = 0
        self._quota_used_sec_by_group: dict[str, int] = {}
        # Giây đã dùng theo từng ứng dụng có giới hạn phút riêng, khóa = app_limit_key()
        self._quota_used_sec_by_app: dict[str, int] = {}
        self._schedule_locked: bool = False
        self._schedule_override_until: datetime | None = None
        self._locked_emitted_reason: str | None = None
        self._sent_warnings: set[int] = set()
        self._in_grace: bool = False
        self._grace_elapsed_sec: int = 0
        self._exhausted_groups_notified: set[str] = set()
        self._load_today_usage()

    # Các bước:
    # 1. Đọc cấu hình và trích xuất `drift_sec` từ `info`.
    # 2. Đẩy thông báo `clock_tamper`, gắn cờ an ninh trên runtime và xếp hàng sự kiện `quota_warning` chuẩn F3.
    def _on_clock_forward_jump(self, info: dict[str, Any]) -> None:
        """Đồng hồ nhảy tới trước (Hyper-V/NTP): chỉ ghi log và sự kiện, không báo gian lận.

        Ví dụ Input: info={"kind": "forward_jump", "drift_sec": 30111.0}
        Ví dụ Output: None
        """
        drift_sec = int(info.get("drift_sec", 0))
        logger.warning("Đồng hồ hệ thống nhảy tới trước %ds (đồng bộ giờ); theo giờ mới", drift_sec)
        cfg = load_config()
        enqueue_event(
            event_type="quota_warning",
            subject=f"clock_forward_jump:{drift_sec}s",
            device_id=cfg.get("device_id") or None,
            child_id=cfg.get("child_id") or None,
        )

    def _on_clock_tamper(self, info: dict[str, Any]) -> None:
        """Xử lý sự kiện phát hiện gian lận đồng hồ: đẩy cảnh báo NT4, cờ an ninh và log sự kiện.

        Ví dụ Input: info={"kind": "same_boot_drift", "drift_sec": -3600}
        Ví dụ Output: None
        """
        cfg = load_config()
        drift_sec = int(info.get("drift_sec", 0))
        push_notification(
            "clock_tamper",
            {"drift_sec": drift_sec, "message": "Unusual system clock change detected!"},
        )
        mark_fn = getattr(self.runtime, "mark_clock_tamper", None)
        if callable(mark_fn):
            mark_fn()
        enqueue_event(
            event_type="quota_warning",
            subject=f"clock_tamper:{info.get('kind', 'drift')}:{drift_sec}s",
            device_id=cfg.get("device_id") or None,
            child_id=cfg.get("child_id") or None,
        )

    # Các bước:
    # 1. Kiểm tra dấu thời gian `_user_telemetry_at`; nếu cũ hơn `TRAY_TELEMETRY_MAX_AGE_SEC` thì trả về `(None, None, None)`.
    # 2. Trả về bộ ba `(_user_session_locked, _user_idle_sec, _user_fg_process)` từ `self.runtime`.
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

    # Các bước:
    # 1. Gọi `self.clock_guard.get_safe_now()` để lấy `datetime` đã hiệu chỉnh chống gian lận đồng hồ.
    def _safe_now(self) -> datetime:
        """Lấy thời gian hiện tại đã qua hiệu chỉnh chống gian lận từ ClockGuard.

        Ví dụ Output: datetime(2026, 12, 12, 14, 30, 0)
        """
        return self.clock_guard.get_safe_now()

    # Các bước:
    # 1. Định dạng `self._safe_now()` thành chuỗi `YYYY-MM-DD`.
    def _safe_today_str(self) -> str:
        """Trả về chuỗi ngày hiện tại dạng `YYYY-MM-DD` theo đồng hồ an toàn.

        Ví dụ Output: "2026-12-12"
        """
        return self._safe_now().strftime("%Y-%m-%d")

    # Các bước:
    # 1. Lấy policy hiệu lực từ `self.runtime.get_effective_policy()`.
    # 2. Nếu có khóa `"policy"` dạng dict thì trả về dict con đó, ngược lại trả về dict gốc.
    def _get_effective_content(self) -> dict[str, Any]:
        """Lấy nội dung policy hiệu lực (đã tính FailMode) từ `runtime`.

        Ví dụ Output: {"quota_weekday_min": 120, "weekly_schedule": "..."}
        """
        raw = self.runtime.get_effective_policy() or {}
        if isinstance(raw.get("policy"), dict):
            return raw["policy"]
        return raw

    # Các bước:
    # 1. Xác định ngày cuối tuần hay ngày thường từ `now.weekday()` để lấy `quota_weekend_min` hoặc `quota_weekday_min`.
    # 2. Cộng thêm `_extra_minutes_today` từ `runtime` và quy đổi tổng phút sang giây (>= 0).
    def _get_quota_limit_sec(self, content: dict[str, Any], now: datetime) -> int:
        """Tính tổng giới hạn thời lượng trong ngày (giây), gồm cả phút thưởng thêm hôm nay.

        Ví dụ Input: content={"quota_weekday_min": 120}, now=datetime(2026, 12, 11, 15, 0)
        Ví dụ Output: 7200
        """
        is_weekend = now.weekday() >= 5
        base_min = int(
            content.get("quota_weekend_min", DEFAULT_QUOTA_WEEKEND_MIN)
            if is_weekend
            else content.get("quota_weekday_min", DEFAULT_QUOTA_WEEKDAY_MIN)
        )
        extra_min = max(0, int(getattr(self.runtime, "_extra_minutes_today", 0) or 0))
        return max(0, (base_min + extra_min) * 60)

    # Các bước:
    # 1. Giữ khóa `_lock`, lấy thời gian an toàn và nội dung policy hiệu lực.
    # 2. Tính tổng hạn mức giây trong ngày trừ đi `_quota_used_sec` (chặn dưới 0).
    def get_quota_remaining_sec(self) -> int:
        """Trả về số giây sử dụng máy còn lại trong ngày hôm nay.

        Ví dụ Output: 3540
        """
        with self._lock:
            now = self._safe_now()
            content = self._get_effective_content()
            limit = self._get_quota_limit_sec(content, now)
            return max(0, limit - self._quota_used_sec)

    # Các bước:
    # 1. Giữ khóa `_lock`, lấy bảng `group_quotas_min` từ `app_rules`; trả về None nếu `group` không có giới hạn.
    # 2. Quy đổi giới hạn nhóm sang giây và trừ đi thời lượng đã dùng của nhóm đó.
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

    # Các bước:
    # 1. Gọi `get_group_remaining_sec(group)` và kiểm tra xem giá trị khác None và `<= 0` hay không.
    def get_app_used_sec(self, app_name: str) -> int:
        """Số giây hôm nay đã dùng ứng dụng có giới hạn phút riêng (theo tên .exe).

        Ví dụ Input: app_name="notepad.exe"
        Ví dụ Output: 540
        """
        with self._lock:
            return int(self._quota_used_sec_by_app.get(app_limit_key(app_name), 0))

    def is_group_exhausted(self, group: str) -> bool:
        """Kiểm tra nhóm ứng dụng `group` đã dùng hết ngân sách thời gian trong ngày chưa.

        Ví dụ Input: group="gaming"
        Ví dụ Output: True (nếu hết giờ) hoặc False
        """
        rem = self.get_group_remaining_sec(group)
        return rem is not None and rem <= 0

    # Các bước:
    # 1. Giữ khóa `_lock` và đọc `group_quotas_min` từ policy hiệu lực.
    # 2. Duyệt từng nhóm, thu thập các nhóm có `_quota_used_sec_by_group[grp] >= limit_sec`.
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

    # Các bước:
    # 1. Đọc `usage_date` từ SQLite; nếu trùng `_current_date` thì nạp `quota_used_sec` và JSON `quota_used_sec_by_group`.
    # 2. Nếu khác ngày thì đặt bộ đếm về 0 và lưu lại vào SQLite.
    def _load_today_usage(self) -> None:
        """Nạp thời lượng đã dùng trong ngày hôm nay từ bảng `agent_state` của SQLite."""
        states = get_states(
            ["usage_date", "quota_used_sec", "quota_used_sec_by_group", "quota_used_sec_by_app"]
        )
        saved_date = states.get("usage_date", "")
        if saved_date == self._current_date:
            self._quota_used_sec = int(states.get("quota_used_sec") or 0)
            raw_groups = states.get("quota_used_sec_by_group") or "{}"
            try:
                parsed = json.loads(raw_groups)
                if isinstance(parsed, dict):
                    self._quota_used_sec_by_group = {str(k): int(v) for k, v in parsed.items()}
                else:
                    self._quota_used_sec_by_group = {}
            except (ValueError, TypeError):
                self._quota_used_sec_by_group = {}
            try:
                parsed_apps = json.loads(states.get("quota_used_sec_by_app") or "{}")
                self._quota_used_sec_by_app = (
                    {str(k): int(v) for k, v in parsed_apps.items()}
                    if isinstance(parsed_apps, dict)
                    else {}
                )
            except (ValueError, TypeError):
                self._quota_used_sec_by_app = {}
        else:
            self._quota_used_sec = 0
            self._quota_used_sec_by_group = {}
            self._quota_used_sec_by_app = {}
            self._save_today_usage()

    # Các bước:
    # 1. Lưu `usage_date`, `quota_used_sec` và chuỗi JSON `quota_used_sec_by_group` trong 1 giao dịch SQLite.
    def _save_today_usage(self) -> None:
        """Lưu bền vững ngày hiện tại, tổng giây đã dùng và giây theo từng nhóm vào SQLite."""
        set_states(
            {
                "usage_date": self._current_date,
                "quota_used_sec": str(self._quota_used_sec),
                "quota_used_sec_by_group": json.dumps(self._quota_used_sec_by_group),
                "quota_used_sec_by_app": json.dumps(self._quota_used_sec_by_app),
            }
        )

    def _clear_daily_state(self, today_str: str) -> None:
        """Đặt lại toàn bộ bộ đếm sử dụng, cảnh báo và ân hạn sang ngày `today_str`."""
        self._current_date = today_str
        self._quota_used_sec = 0
        self._quota_used_sec_by_group = {}
        self._quota_used_sec_by_app = {}
        self._sent_warnings.clear()
        self._locked_emitted_reason = None
        self._in_grace = False
        self._grace_elapsed_sec = 0
        self._exhausted_groups_notified.clear()

    # Các bước:
    # 1. Giữ khóa `_lock`, cập nhật `_current_date` và đưa toàn bộ bộ đếm, cảnh báo, cờ khóa/ân hạn về trạng thái ban đầu.
    # 2. Gọi `_save_today_usage()` để ghi xuống SQLite.
    def reset_counters(self) -> None:
        """Đặt lại toàn bộ bộ đếm sử dụng, cảnh báo và trạng thái ân hạn về 0."""
        with self._lock:
            self._clear_daily_state(self._safe_today_str())
            self._schedule_locked = False
            self._save_today_usage()

    # Các bước:
    # 1. Giữ khóa `_lock`, xóa trạng thái ân hạn, `_locked_emitted_reason` và `_schedule_locked`.
    # 2. Nếu `extra_minutes > 0`, đặt mốc `_schedule_override_until` cho phép vượt lịch tạm thời.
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

    # Các bước:
    # 1. Nếu `today_str` trùng `_current_date` thì thoát ngay; ngược lại đặt lại toàn bộ bộ đếm và `_extra_minutes_today`.
    # 2. Nếu máy đang bị khóa do `quota_exceeded` thì mở khóa và lưu trạng thái ngày mới xuống SQLite.
    def _rollover_if_new_day(self, today_str: str) -> None:
        """Reset bộ đếm và mở khóa nếu vừa sang ngày mới (khi lý do khóa là hết quota ngày cũ).

        Ví dụ Input: today_str="2026-12-13"
        Ví dụ Output: None
        """
        if today_str == self._current_date:
            return
        self._clear_daily_state(today_str)
        if hasattr(self.runtime, "_extra_minutes_today"):
            self.runtime._extra_minutes_today = 0
        if getattr(self.runtime, "_lock_reason", "") == "quota_exceeded" and hasattr(
            self.runtime, "unlock_device"
        ):
            self.runtime.unlock_device()
        self._save_today_usage()

    # Các bước:
    # 1. Nếu `_locked_emitted_reason` đã trùng `reason` thì bỏ qua để tránh gửi trùng.
    # 2. Gọi `self.runtime.lock_device(reason)`, cập nhật `_locked_emitted_reason` và xếp hàng sự kiện `locked`.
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

    # Các bước:
    # 1. Duyệt các mốc `WARNING_MARKS_MIN` (10, 5, 1 phút) để gửi thông báo và sự kiện cảnh báo khi chưa gửi.
    # 2. Nếu `remaining_sec > 0` thì thoát trạng thái ân hạn; ngược lại kích hoạt ân hạn (`grace_period`) hoặc khóa ngay nếu hết ân hạn.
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

    # Các bước:
    # 1. Giữ khóa `_lock`, lấy `weekly_schedule` từ policy hiệu lực và kiểm tra xem có đang được override tạm thời không.
    # 2. Nếu ngoài khung giờ cho phép và không override thì bật `_schedule_locked`, phát lệnh khóa và trả về True.
    # 3. Nếu đã vào khung giờ hợp lệ mà trước đó bị khóa do lịch tuần thì mở khóa thiết bị và trả về False.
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

            # Máy đang khóa vì "ngoài khung giờ" nhưng giờ đã được phép: luôn mở khóa, kể cả khi
            # cờ `_schedule_locked` đã bị xóa (vd. reset_counters() lúc nhận policy mới đổi B -> A).
            # Thiếu nhánh này thì `_lock_flag` kẹt True và Tray cứ gọi LockWorkStation() mãi.
            stale_schedule_lock = bool(getattr(self.runtime, "_lock_flag", False)) and (
                getattr(self.runtime, "_lock_reason", "") == "outside_weekly_schedule"
            )
            if self._schedule_locked or stale_schedule_lock:
                self._schedule_locked = False
                if getattr(self.runtime, "_lock_reason", "") == "outside_weekly_schedule":
                    self.runtime.unlock_device()
                    self._locked_emitted_reason = None
                    logger.info("Mở khóa: đã vào khung giờ được phép theo lịch tuần")
            return False

    # Các bước:
    # 1. Giữ khóa `_lock`, kiểm tra `clock_guard`, xử lý chuyển ngày mới và kiểm tra lịch tuần/trạng thái khóa.
    # 2. Đọc telemetry từ Tray để kiểm tra khóa phiên và trạng thái idle; nếu đang dùng máy thì cộng `elapsed_sec` vào tổng và nhóm foreground.
    # 3. Lưu số liệu xuống SQLite và gọi `_check_warnings_and_lock` để cảnh báo hoặc khóa máy khi hết giờ.
    def _note_pause(self, reason: str | None) -> None:
        """Ghi log mỗi lần đổi trạng thái đếm giờ (tạm dừng do khóa/rảnh hoặc tiếp tục).

        Ví dụ Input: reason="session_locked" -> log "Tạm dừng trừ giờ: phiên đang khóa"
        """
        if reason == getattr(self, "_pause_reason", None):
            return
        self._pause_reason = reason
        text = {
            "session_locked": "Tạm dừng trừ giờ: phiên đang khóa hoặc đã ngắt kết nối",
            "idle": "Tạm dừng trừ giờ: không thao tác quá ngưỡng rảnh",
            None: "Tiếp tục trừ giờ: trẻ đang dùng máy",
        }[reason]
        logger.info("%s (đã dùng %ds)", text, self._quota_used_sec)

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
                self._note_pause("session_locked")
                return

            if self.idle_detector.is_idle(override_idle_sec=override_idle):
                self._note_pause("idle")
                return
            self._note_pause(None)

            inc = max(0, int(elapsed_sec))
            # Đang mất kết nối Server: ghi lại để khi có mạng báo phụ huynh trẻ vẫn dùng máy
            tracker = getattr(self.runtime, "offline_tracker", None)
            if tracker is not None:
                try:
                    tracker.add_offline_use(inc)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("Không ghi được thời gian dùng khi mất mạng: %s", exc)
            fg_proc, fg_group = get_foreground_app_group(
                content, override_process_name=override_fg
            )
            app_limit = find_app_limit(content, fg_proc)
            if app_limit is not None:
                app_key = app_limit[0]
                self._quota_used_sec_by_app[app_key] = (
                    self._quota_used_sec_by_app.get(app_key, 0) + inc
                )
            group_quotas = (content.get("app_rules") or {}).get("group_quotas_min") or {}
            # Nhóm học tập ("study") không bị giới hạn riêng được miễn trừ khỏi tổng quota ngày (F1)
            study_unlimited = fg_group == "study" and "study" not in group_quotas
            if not study_unlimited:
                self._quota_used_sec += inc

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

    # Các bước:
    # 1. Lấy hạn mức của `group` từ `group_quotas_min`; bỏ qua nếu nhóm không có giới hạn.
    # 2. Nếu thời lượng đã dùng >= hạn mức và chưa thông báo thì đẩy thông báo `group_quota_exhausted` và xếp hàng sự kiện.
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
                event_type="quota_warning",
                subject=f"group_quota_exhausted:{group}",
                policy_id=policy_id,
                device_id=cfg.get("device_id") or None,
                child_id=cfg.get("child_id") or None,
            )

    # Các bước:
    # 1. Nếu luồng đã đang chạy thì bỏ qua; ngược lại bật `session_lock_monitor`.
    # 2. Xóa cờ dừng và khởi chạy luồng daemon `_run_loop`.
    def start(self) -> None:
        """Khởi động bộ giám sát khóa phiên Windows và luồng đếm thời gian màn hình."""
        if self._thread is not None and self._thread.is_alive():
            return
        self.session_lock_monitor.start()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="screen-time", daemon=True)
        self._thread.start()

    # Các bước:
    # 1. Bật `_stop_event`, dừng `session_lock_monitor` và chờ luồng nền kết thúc tối đa 2 giây.
    def stop(self) -> None:
        """Dừng luồng đếm thời gian màn hình và giải phóng bộ giám sát khóa phiên."""
        self._stop_event.set()
        self.session_lock_monitor.stop()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    # Các bước:
    # 1. Chờ mỗi `SCHEDULE_CHECK_INTERVAL_SEC` (1s) cho tới khi `_stop_event` được bật.
    # 2. Nếu đã đến mốc `next_tick` thì gọi `_tick(TICK_INTERVAL_SEC)` (không cộng bù khi máy ngủ), ngược lại chỉ gọi `check_schedule()`.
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
