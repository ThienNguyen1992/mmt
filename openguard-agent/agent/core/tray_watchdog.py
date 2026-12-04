"""NT1/F5 anti-abuse TrayWatchdog: disables silent enforcement if Tray UI dies > 60s."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

from agent.core.ipc_server import get_last_tray_heartbeat
from agent.core.logger import get_logger

logger = get_logger("tray_watchdog")

GRACE_PERIOD_SEC = 30.0
HEARTBEAT_TIMEOUT_SEC = 30.0
CHECK_INTERVAL_SEC = 5.0


class TrayWatchdog:
    """Monitors User-Session Tray heartbeats and stops enforcement if Tray is killed."""

    def __init__(
        self,
        runtime: Any,
        grace_period_sec: float = GRACE_PERIOD_SEC,
        timeout_sec: float = HEARTBEAT_TIMEOUT_SEC,
        check_interval_sec: float = CHECK_INTERVAL_SEC,
        time_fn: Callable[[], float] | None = None,
        heartbeat_ts_fn: Callable[[], float] | None = None,
    ) -> None:
        self.runtime = runtime
        self.grace_period_sec = float(grace_period_sec)
        self.timeout_sec = float(timeout_sec)
        self.check_interval_sec = float(check_interval_sec)
        self._time_fn = time_fn or time.time
        self._heartbeat_ts_fn = heartbeat_ts_fn or get_last_tray_heartbeat

        self._started_at: float = float(self._time_fn())
        self._triggered = False
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def check_once(self) -> bool:
        """Check whether Tray UI heartbeat timed out; returns True if enforcement halted."""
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
            return True

        self._triggered = False
        return False

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._started_at = float(self._time_fn())
        self._triggered = False
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="tray-watchdog", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _run_loop(self) -> None:
        while not self._stop_event.wait(self.check_interval_sec):
            try:
                self.check_once()
            except Exception as exc:
                logger.warning("TrayWatchdog check_once lỗi: %s", exc)
