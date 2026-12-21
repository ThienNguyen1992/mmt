"""Cơ chế chống lạm dụng NT1/F5 (TrayWatchdog): dừng giám sát ngầm nếu Tray UI tắt quá hạn."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

from agent.core.ipc_server import get_last_tray_heartbeat
from agent.core.logger import get_logger

logger = get_logger("tray_watchdog")

# Thời gian ân hạn ban đầu (giây) chờ Tray UI khởi động sau khi Service bật
GRACE_PERIOD_SEC = 30.0
# Thời gian tối đa (giây) không có heartbeat từ Tray trước khi ngừng cưỡng chế
HEARTBEAT_TIMEOUT_SEC = 30.0
# Chu kỳ kiểm tra tín hiệu sống của Tray UI (giây)
CHECK_INTERVAL_SEC = 5.0


def has_active_user_session() -> bool:
    """Có người dùng đang đăng nhập (phiên Active) hay không.

    Tray chết khi trẻ đăng xuất hoặc lúc máy còn ở màn hình đăng nhập là bình thường, không
    phải bị End task, nên không báo phụ huynh. Không đọc được thì coi như có (báo an toàn hơn).

    Ví dụ Output: True (trẻ đang đăng nhập) / False (màn hình đăng nhập, đã đăng xuất)
    """
    try:
        import win32ts  # pyright: ignore[reportMissingModuleSource,reportMissingImports]
    except ImportError:
        return True
    try:
        server = win32ts.WTS_CURRENT_SERVER_HANDLE
        for sess in win32ts.WTSEnumerateSessions(server):
            if sess.get("State") != win32ts.WTSActive:
                continue
            user = win32ts.WTSQuerySessionInformation(server, sess["SessionId"], win32ts.WTSUserName)
            if user:
                return True
        return False
    except Exception:
        return True


class TrayWatchdog:
    """Theo dõi heartbeat của Tray UI trong User Session và dừng cưỡng chế nếu Tray bị tắt."""

    def __init__(
        self,
        runtime: Any,
        grace_period_sec: float = GRACE_PERIOD_SEC,
        timeout_sec: float = HEARTBEAT_TIMEOUT_SEC,
        check_interval_sec: float = CHECK_INTERVAL_SEC,
        time_fn: Callable[[], float] | None = None,
        heartbeat_ts_fn: Callable[[], float] | None = None,
        user_session_fn: Callable[[], bool] | None = None,
    ) -> None:
        """Khởi tạo TrayWatchdog với thời gian ân hạn, ngưỡng timeout và chu kỳ kiểm tra.

        Ví dụ Input: runtime=agent_runtime, grace_period_sec=30.0, timeout_sec=30.0
        Ví dụ Output: None
        """
        self.runtime = runtime
        self.grace_period_sec = float(grace_period_sec)
        self.timeout_sec = float(timeout_sec)
        self.check_interval_sec = float(check_interval_sec)
        self._time_fn = time_fn or time.time
        self._heartbeat_ts_fn = heartbeat_ts_fn or get_last_tray_heartbeat
        self._user_session_fn = user_session_fn or has_active_user_session
        # Đã báo phụ huynh "Tray bị tắt" cho sự cố đang diễn ra chưa
        self._alerted = False

        self._started_at: float = float(self._time_fn())
        self._triggered = False
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def check_once(self) -> bool:
        """Kiểm tra heartbeat của Tray UI có quá hạn không; trả True nếu đã dừng cưỡng chế.

        Ví dụ Output: False (Tray vẫn sống) hoặc True (đã kích hoạt dừng cưỡng chế)
        """
        now = float(self._time_fn())
        if (now - self._started_at) < self.grace_period_sec:
            return False

        last_hb = float(self._heartbeat_ts_fn())
        stale = last_hb <= 0.0 or (now - last_hb) > self.timeout_sec
        if stale:
            if not self._triggered:
                self._triggered = True
                logger.critical(
                    "Mất tín hiệu OpenGuard Kids Tray UI quá %.0fs — dừng giám sát (NT1/F5)!",
                    self.timeout_sec,
                )
                self.runtime.stop_enforcement_only()
                # Chỉ báo khi trẻ vẫn đang đăng nhập (Tray chết giữa phiên = bị End task/tắt),
                # không báo lúc đăng xuất hay màn hình đăng nhập.
                if last_hb > 0.0 and self._user_session_fn():
                    self._alerted = True
                    self._call_runtime("on_tray_lost")
            return True

        if self._triggered:
            logger.warning("Tray UI đã chạy lại — bật lại giám sát.")
            self._call_runtime("resume_enforcement")
            if self._alerted:
                self._call_runtime("on_tray_resumed")
        self._triggered = False
        self._alerted = False
        return False

    def _call_runtime(self, name: str) -> None:
        """Gọi một hàm của runtime nếu có, không để lỗi làm dừng watchdog."""
        fn = getattr(self.runtime, name, None)
        if fn is None:
            return
        try:
            fn()
        except Exception as exc:
            logger.warning("TrayWatchdog gọi %s lỗi: %s", name, exc)

    def start(self) -> None:
        """Khởi động luồng nền giám sát tín hiệu heartbeat từ Tray UI."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._started_at = float(self._time_fn())
        self._triggered = False
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="tray-watchdog", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Dừng luồng giám sát TrayWatchdog."""
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _run_loop(self) -> None:
        """Vòng lặp nền gọi `check_once()` mỗi `check_interval_sec` giây cho tới khi dừng."""
        while not self._stop_event.wait(self.check_interval_sec):
            try:
                self.check_once()
            except Exception as exc:
                logger.warning("TrayWatchdog check_once lỗi: %s", exc)
