"""Background poller fetching pending NT4 notifications over loopback IPC."""

from __future__ import annotations

import threading
from typing import Callable

import requests

from agent.core.logger import get_logger
from agent.tray.popup_ui import format_nt4_popup, show_popup_async

logger = get_logger("tray.notification_poller")


class NotificationPoller:
    """Polls Service GET /notifications using X-IPC-Token and dispatches NT4 popups."""

    def __init__(
        self,
        ipc_base_url: str,
        token_provider: Callable[[], str],
        on_notification: Callable[[dict, str, str], None] | None = None,
        interval_sec: float = 3.0,
        session: requests.Session | None = None,
        use_tk: bool = False,
    ) -> None:
        self.ipc_base_url = ipc_base_url.rstrip("/")
        self.token_provider = token_provider
        self.on_notification = on_notification
        self.interval_sec = float(interval_sec)
        self.session = session or requests.Session()
        self.use_tk = use_tk
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def poll_once(self) -> list[dict]:
        token = self.token_provider()
        if not token:
            return []
        try:
            res = self.session.get(
                f"{self.ipc_base_url}/notifications",
                headers={"X-IPC-Token": token},
                timeout=3.0,
            )
            if res.status_code != 200:
                return []
            items = res.json().get("notifications") or []
            for notif in items:
                title, body = format_nt4_popup(notif)
                if self.on_notification:
                    self.on_notification(notif, title, body)
                else:
                    show_popup_async(
                        title,
                        body,
                        use_tk=self.use_tk,
                        notif_type=str(notif.get("type", "")),
                    )
            return items
        except Exception as exc:
            logger.debug("Poll notifications lỗi: %s", exc)
            return []

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="tray-notif-poller", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _run_loop(self) -> None:
        while not self._stop_event.wait(self.interval_sec):
            self.poll_once()
