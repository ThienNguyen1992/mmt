"""Luồng nền định kỳ lấy các thông báo minh bạch NT4 đang chờ qua kênh loopback IPC."""

from __future__ import annotations

import threading
from typing import Callable

import requests

from agent.core.logger import get_logger
from agent.tray.popup_ui import format_nt4_popup, show_popup_async

logger = get_logger("tray.notification_poller")


class NotificationPoller:
    """Định kỳ gọi ``GET /notifications`` kèm ``X-IPC-Token`` để hiển thị pop-up NT4 cho trẻ."""

    # Các bước:
    # 1. Lưu URL IPC đã bỏ dấu "/" cuối, hàm lấy token, callback thông báo, chu kỳ polling, session HTTP và cờ use_tk.
    # 2. Khởi tạo _stop_event (threading.Event) và biến _thread = None để quản lý luồng nền.
    def __init__(
        self,
        ipc_base_url: str,
        token_provider: Callable[[], str],
        on_notification: Callable[[dict, str, str], None] | None = None,
        interval_sec: float = 3.0,
        session: requests.Session | None = None,
        use_tk: bool = False,
    ) -> None:
        """Khởi tạo bộ thăm dò thông báo với URL IPC, hàm lấy token và chu kỳ polling.

        Ví dụ Input: ipc_base_url="http://127.0.0.1:47200", token_provider=read_ipc_token,
                     interval_sec=3.0
        Ví dụ Output: NotificationPoller(ipc_base_url="http://127.0.0.1:47200", ...)
        """
        self.ipc_base_url = ipc_base_url.rstrip("/")
        self.token_provider = token_provider
        self.on_notification = on_notification
        self.interval_sec = float(interval_sec)
        self.session = session or requests.Session()
        self.use_tk = use_tk
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    # Các bước:
    # 1. Lấy token từ token_provider(); nếu rỗng thì trả về danh sách rỗng.
    # 2. Gửi HTTP GET tới /notifications kèm header X-IPC-Token và timeout 3 giây; nếu status != 200 thì trả về [].
    # 3. Đọc danh sách notifications từ JSON, định dạng từng thông báo qua format_nt4_popup().
    # 4. Gọi on_notification nếu có, ngược lại hiển thị pop-up bất đồng bộ bằng show_popup_async().
    # 5. Trả về danh sách thông báo nhận được (hoặc [] nếu có ngoại lệ).
    def poll_once(self) -> list[dict]:
        """Gọi ``GET /notifications`` một lần, định dạng và hiển thị từng thông báo nhận được.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: [{"type": "quota_warning", "minutes_left": 5}]
        """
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

    # Các bước:
    # 1. Kiểm tra nếu _thread đã tồn tại và đang chạy thì thoát sớm.
    # 2. Xóa cờ _stop_event, tạo daemon thread mới chạy _run_loop và khởi động luồng.
    def start(self) -> None:
        """Khởi chạy luồng nền ``tray-notif-poller`` nếu chưa chạy.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="tray-notif-poller", daemon=True
        )
        self._thread.start()

    # Các bước:
    # 1. Đặt cờ _stop_event để báo hiệu vòng lặp dừng lại.
    # 2. Nếu _thread đang chạy thì gọi join(timeout=2.0) để chờ luồng kết thúc.
    def stop(self) -> None:
        """Dừng luồng thăm dò thông báo và chờ tối đa 2 giây để luồng kết thúc.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    # Các bước:
    # 1. Chờ theo chu kỳ interval_sec trên _stop_event; nếu chưa bị dừng thì gọi poll_once() và lặp lại.
    def _run_loop(self) -> None:
        """Vòng lặp định kỳ gọi ``poll_once()`` theo chu kỳ ``interval_sec`` cho đến khi dừng.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        while not self._stop_event.wait(self.interval_sec):
            self.poll_once()
