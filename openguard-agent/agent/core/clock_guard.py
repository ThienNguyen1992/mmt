"""Bộ bảo vệ đồng hồ chống gian lận: phát hiện chỉnh lùi giờ trong phiên hoặc qua reboot."""

from __future__ import annotations

import ctypes
import sys
import time
from datetime import datetime
from typing import Any, Callable

from agent.core.local_store import get_states, set_states

# Ngưỡng lệch giờ tối đa cho phép (giây) trước khi coi là bị chỉnh đồng hồ trái phép
CLOCK_DRIFT_THRESHOLD_SEC = 120


def get_system_uptime_sec() -> float:
    """Trả về thời gian hoạt động của hệ điều hành tính bằng giây (monotonic 64-bit trên Windows).

    Ví dụ Output: 1842.5 (số giây kể từ lúc khởi động máy)
    """
    if sys.platform == "win32":
        try:
            ms = ctypes.windll.kernel32.GetTickCount64()
            return float(ms) / 1000.0
        except Exception:
            pass
    return time.monotonic()


class ClockGuard:
    """Bảo vệ kiểm tra thời lượng và lịch biểu khỏi hành vi tự ý chỉnh đồng hồ hệ thống."""

    def __init__(
        self,
        drift_threshold_sec: float = CLOCK_DRIFT_THRESHOLD_SEC,
        wall_fn: Callable[[], float] | None = None,
        uptime_fn: Callable[[], float] | None = None,
        on_tamper_event: Callable[[dict[str, Any]], None] | None = None,
        on_forward_jump: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        """Khởi tạo ClockGuard, đối chiếu mốc thời gian đã lưu và ghi nhận mốc an toàn mới.

        Ví dụ Input: drift_threshold_sec=120, on_tamper_event=callback_fn
        Ví dụ Output: None
        """
        self.drift_threshold_sec = float(drift_threshold_sec)
        self._wall_fn = wall_fn or time.time
        self._uptime_fn = uptime_fn or get_system_uptime_sec
        self._on_tamper_event = on_tamper_event
        # Đồng hồ nhảy TỚI TRƯỚC (Hyper-V Time Sync, NTP, khôi phục Saved State) không giúp trẻ
        # kéo dài giờ nên được tin và chỉ ghi nhận; chỉ nhảy LÙI mới là gian lận.
        self._on_forward_jump = on_forward_jump

        now_wall = float(self._wall_fn())
        now_uptime = float(self._uptime_fn())

        self._anchor_wall = now_wall
        self._anchor_uptime = now_uptime
        self._safe_anchor_wall = now_wall
        self._safe_anchor_uptime = now_uptime
        self.tamper_count = 0

        self._check_startup_against_persisted(now_wall, now_uptime)
        self._persist_anchors(self.get_safe_timestamp(), now_uptime)

    def _emit_tamper(self, kind: str, drift_sec: float, now_wall: float, expected: float) -> None:
        """Tăng bộ đếm gian lận và gọi callback thông báo chi tiết độ lệch đồng hồ.

        Ví dụ Input: kind="same_boot_drift", drift_sec=-3600.0, now_wall=1700000000.0,
            expected=1700003600.0
        Ví dụ Output: None
        """
        self.tamper_count += 1
        if self._on_tamper_event:
            self._on_tamper_event(
                {
                    "kind": kind,
                    "drift_sec": drift_sec,
                    "observed_wall": now_wall,
                    "expected_wall": expected,
                }
            )

    def _check_startup_against_persisted(self, now_wall: float, now_uptime: float) -> None:
        """Kiểm tra đồng hồ lúc khởi động so với mốc wall-clock và uptime đã lưu trong SQLite.

        Ví dụ Input: now_wall=1700001000.0, now_uptime=120.0
        Ví dụ Output: None (cập nhật _safe_anchor và phát cảnh báo nếu phát hiện chỉnh lùi giờ)
        """
        states = get_states(["clock_last_wall_utc", "clock_last_uptime_sec"])
        prev_wall_raw = states.get("clock_last_wall_utc")
        prev_uptime_raw = states.get("clock_last_uptime_sec")
        if prev_wall_raw is None or prev_uptime_raw is None:
            return
        try:
            prev_wall = float(prev_wall_raw)
            prev_uptime = float(prev_uptime_raw)
        except (ValueError, TypeError):
            return

        rebooted = now_uptime < prev_uptime
        if rebooted:
            # Qua lần reboot, wall clock có thể tiến tự nhiên; lùi quá ngưỡng là gian lận.
            if now_wall < prev_wall - self.drift_threshold_sec:
                drift = now_wall - prev_wall
                self._safe_anchor_wall = prev_wall
                self._safe_anchor_uptime = now_uptime
                self._emit_tamper("cross_reboot_rollback", drift, now_wall, prev_wall)
            return

        # Cùng phiên boot: chênh lệch wall clock phải khớp với chênh lệch uptime.
        expected_wall = prev_wall + (now_uptime - prev_uptime)
        drift = now_wall - expected_wall
        if drift > self.drift_threshold_sec:
            # Nhảy tới trước (vd. VM vừa được Hyper-V đồng bộ giờ lúc Agent đang dừng): tin giờ mới
            self._emit_forward_jump(drift, now_wall, expected_wall)
        elif drift < -self.drift_threshold_sec:
            self._safe_anchor_wall = expected_wall
            self._safe_anchor_uptime = now_uptime
            self._emit_tamper("same_boot_drift", drift, now_wall, expected_wall)

    def _emit_forward_jump(self, drift_sec: float, now_wall: float, expected: float) -> None:
        """Ghi nhận đồng hồ nhảy tới trước (không coi là gian lận) và gọi callback nếu có.

        Ví dụ Input: drift_sec=30111.0, now_wall=1700030111.0, expected=1700000000.0
        Ví dụ Output: None
        """
        self.forward_jump_count = getattr(self, "forward_jump_count", 0) + 1
        if self._on_forward_jump:
            self._on_forward_jump(
                {
                    "kind": "forward_jump",
                    "drift_sec": drift_sec,
                    "observed_wall": now_wall,
                    "expected_wall": expected,
                }
            )

    def _persist_anchors(self, wall_ts: float, uptime_sec: float) -> None:
        """Lưu mốc thời gian thực an toàn và uptime hiện tại xuống bảng agent_state.

        Ví dụ Input: wall_ts=1700001000.0, uptime_sec=120.0
        Ví dụ Output: None
        """
        set_states(
            {
                "clock_last_wall_utc": f"{wall_ts:.3f}",
                "clock_last_uptime_sec": f"{uptime_sec:.3f}",
            }
        )

    def check(self) -> bool:
        """Kiểm tra xem đồng hồ hệ thống có bị nhảy lệch bất thường từ lần check trước không.

        Ví dụ Output: True (nếu phát hiện chỉnh giờ bất thường) hoặc False (bình thường)
        """
        now_wall = float(self._wall_fn())
        now_uptime = float(self._uptime_fn())
        expected_wall = self._anchor_wall + (now_uptime - self._anchor_uptime)
        drift = now_wall - expected_wall

        tampered = False
        if abs(drift) > self.drift_threshold_sec:
            safe_now_ts = self.get_safe_timestamp(now_uptime=now_uptime)
            gap = now_wall - safe_now_ts
            if gap > self.drift_threshold_sec:
                # Đồng hồ vượt xa giờ an toàn (Hyper-V/NTP chỉnh lại sau khi VM trễ giờ): tin giờ
                # mới và đưa mốc an toàn theo, nếu không giờ lịch/khóa sẽ trễ mãi tới khi reboot.
                self._safe_anchor_wall = now_wall
                self._safe_anchor_uptime = now_uptime
                self._emit_forward_jump(drift, now_wall, safe_now_ts)
            elif gap < -self.drift_threshold_sec:
                # Đồng hồ thấp hơn giờ an toàn: chỉnh lùi để kéo dài giờ -> gian lận
                tampered = True
                self._emit_tamper("same_boot_drift", drift, now_wall, safe_now_ts)
            self._anchor_wall = now_wall
            self._anchor_uptime = now_uptime

        self._persist_anchors(self.get_safe_timestamp(now_uptime=now_uptime), now_uptime)
        return tampered

    def get_safe_timestamp(self, now_uptime: float | None = None) -> float:
        """Tính Unix timestamp an toàn dựa trên mốc tin cậy cộng thêm uptime trôi qua.

        Ví dụ Input: now_uptime=300.0
        Ví dụ Output: 1700001180.0
        """
        uptime = float(self._uptime_fn()) if now_uptime is None else float(now_uptime)
        return self._safe_anchor_wall + max(0.0, uptime - self._safe_anchor_uptime)

    def get_safe_now(self) -> datetime:
        """Trả về đối tượng datetime cục bộ tính từ timestamp an toàn chống chỉnh giờ.

        Ví dụ Output: datetime(2026, 12, 12, 14, 30, 0)
        """
        return datetime.fromtimestamp(self.get_safe_timestamp())
