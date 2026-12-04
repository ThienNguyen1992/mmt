"""User-Session pystray application implementing NT1/NT3/NT4/NT5 & Session-0 bridge."""

from __future__ import annotations

import ctypes
import sys
import threading
import webbrowser
from typing import Callable

import requests
from PIL import Image, ImageDraw
from shared.network_constants import IPC_PORT

from agent.core.foreground_app import get_foreground_process_name
from agent.core.idle_detector import get_os_idle_seconds
from agent.core.ipc_token import read_ipc_token
from agent.core.logger import get_logger
from agent.tray.notification_poller import NotificationPoller
from agent.tray.popup_ui import show_popup_async

logger = get_logger("tray.app")

STARTUP_NOTIFY_TITLE = "OpenGuard Kids"
STARTUP_NOTIFY_MESSAGE = "OpenGuard Kids đang đồng hành bảo vệ máy tính của con!"

TRAY_MENU_LABELS: tuple[str, ...] = (
    "Xem trạng thái hôm nay",
    "Hôm nay em đã dùng gì",
    "Xin thêm giờ",
    "Con nghĩ trang này bị chặn nhầm",
    "Kiểm tra kết nối mạng",
)


def get_tray_menu_labels() -> list[str]:
    """Return all Tray menu captions; strictly excludes Quit/Exit options (NT1/F5)."""
    return list(TRAY_MENU_LABELS)


def build_tray_icon_image(size: int = 64) -> Image.Image:
    """Create a shield emblem icon in memory using Pillow (no external asset needed)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = 4
    draw.polygon(
        [
            (size // 2, pad),
            (size - pad, size // 4),
            (size - pad, size * 2 // 3),
            (size // 2, size - pad),
            (pad, size * 2 // 3),
            (pad, size // 4),
        ],
        fill=(37, 99, 235, 255),
        outline=(255, 255, 255, 255),
    )
    return img


def lock_user_workstation() -> bool:
    """Call Win32 LockWorkStation() safely from inside the interactive User Session."""
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.user32.LockWorkStation())
    except Exception as exc:
        logger.warning("Không thể khóa màn hình User Session: %s", exc)
        return False


class TrayTelemetryBridge:
    """Sends 5s Session-1 telemetry to Service IPC and executes LockWorkStation() when told."""

    def __init__(
        self,
        ipc_base_url: str = f"http://127.0.0.1:{IPC_PORT}",
        token_provider: Callable[[], str] = read_ipc_token,
        session: requests.Session | None = None,
        lock_fn: Callable[[], bool] = lock_user_workstation,
        idle_fn: Callable[[], float] = get_os_idle_seconds,
        fg_fn: Callable[[], str | None] = get_foreground_process_name,
    ) -> None:
        self.ipc_base_url = ipc_base_url.rstrip("/")
        self.token_provider = token_provider
        self.session = session or requests.Session()
        self.lock_fn = lock_fn
        self.idle_fn = idle_fn
        self.fg_fn = fg_fn

    def send_heartbeat_once(self) -> dict | None:
        token = self.token_provider()
        if not token:
            return None
        payload = {
            "idle_sec": float(self.idle_fn()),
            "foreground_process": self.fg_fn(),
            "session_locked": False,
        }
        try:
            res = self.session.post(
                f"{self.ipc_base_url}/tray/heartbeat",
                headers={"X-IPC-Token": token},
                json=payload,
                timeout=3.0,
            )
            if res.status_code != 200:
                return None
            data = res.json()
            if data.get("should_lock"):
                self.lock_fn()
            return data
        except Exception as exc:
            logger.debug("Tray heartbeat IPC lỗi: %s", exc)
            return None


class OpenGuardTrayApp:
    """Full interactive Windows system tray app (no Quit button per NT1/F5)."""

    def __init__(self, ipc_base_url: str = f"http://127.0.0.1:{IPC_PORT}") -> None:
        self.ipc_base_url = ipc_base_url.rstrip("/")
        self.bridge = TrayTelemetryBridge(ipc_base_url=self.ipc_base_url)
        self.poller = NotificationPoller(
            ipc_base_url=self.ipc_base_url,
            token_provider=read_ipc_token,
            use_tk=True,
        )
        self._stop_event = threading.Event()
        self.icon = None

    def _headers(self) -> dict[str, str]:
        return {"X-IPC-Token": read_ipc_token()}

    def action_show_status(self, *_args) -> None:
        try:
            res = requests.get(
                f"{self.ipc_base_url}/status", headers=self._headers(), timeout=3.0
            ).json()
            data = res.get("data", {})
            rem = data.get("quota_remaining_min", 0)
            online = "Online" if data.get("is_online") else "Offline"
            show_popup_async(
                "Trạng thái hôm nay",
                f"Thời gian còn lại: {rem} phút\nKết nối: {online}",
                use_tk=True,
            )
        except Exception as exc:
            logger.warning("Không đọc được trạng thái: %s", exc)

    def action_open_transparency(self, *_args) -> None:
        tok = read_ipc_token()
        webbrowser.open(f"{self.ipc_base_url}/transparency?token={tok}")

    def action_request_extra_time(self, *_args) -> None:
        try:
            requests.post(
                f"{self.ipc_base_url}/request-extra-time",
                headers=self._headers(),
                json={"minutes": 15},
                timeout=3.0,
            )
            show_popup_async(
                "Xin thêm giờ", "Đã gửi yêu cầu xin thêm 15 phút tới phụ huynh!", use_tk=True
            )
        except Exception as exc:
            logger.warning("Gửi yêu cầu thêm giờ lỗi: %s", exc)

    def action_report_wrong_block(self, *_args) -> None:
        try:
            import tkinter as tk
            from tkinter import simpledialog

            root = tk.Tk()
            root.withdraw()
            domain = simpledialog.askstring(
                "Báo chặn nhầm", "Nhập tên trang web bị chặn nhầm (vd: hocmai.vn):", parent=root
            )
            root.destroy()
            if domain and domain.strip():
                requests.post(
                    f"{self.ipc_base_url}/report-wrong-block",
                    headers=self._headers(),
                    json={"subject": domain.strip()},
                    timeout=3.0,
                )
        except Exception as exc:
            logger.warning("Báo chặn nhầm lỗi: %s", exc)

    def action_check_diagnostics(self, *_args) -> None:
        try:
            res = requests.get(
                f"{self.ipc_base_url}/diagnostics", headers=self._headers(), timeout=5.0
            ).json()
            show_popup_async("Chẩn đoán kết nối mạng", str(res.get("data", {})), use_tk=True)
        except Exception as exc:
            logger.warning("Chẩn đoán mạng lỗi: %s", exc)

    def _heartbeat_loop(self) -> None:
        while not self._stop_event.wait(5.0):
            self.bridge.send_heartbeat_once()

    def run(self) -> None:
        import pystray

        menu = pystray.Menu(
            pystray.MenuItem("Xem trạng thái hôm nay", self.action_show_status),
            pystray.MenuItem("Hôm nay em đã dùng gì", self.action_open_transparency),
            pystray.MenuItem("Xin thêm giờ", self.action_request_extra_time),
            pystray.MenuItem("Con nghĩ trang này bị chặn nhầm", self.action_report_wrong_block),
            pystray.MenuItem("Kiểm tra kết nối mạng", self.action_check_diagnostics),
        )
        self.icon = pystray.Icon("OpenGuardKids", build_tray_icon_image(), "OpenGuard Kids", menu)
        self.poller.start()
        threading.Thread(target=self._heartbeat_loop, name="tray-hb", daemon=True).start()

        def _setup(icon) -> None:
            icon.visible = True
            icon.notify(STARTUP_NOTIFY_MESSAGE, STARTUP_NOTIFY_TITLE)

        self.icon.run(setup=_setup)


def main() -> None:
    OpenGuardTrayApp().run()


if __name__ == "__main__":
    main()
