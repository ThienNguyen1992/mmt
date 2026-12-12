"""User-Session pystray application implementing NT1/NT3/NT4/NT5 & Session-0 bridge."""

from __future__ import annotations

import ctypes
import sys
import threading
import webbrowser
from typing import Any, Callable

import requests
from PIL import Image, ImageDraw
from shared.network_constants import IPC_PORT

from agent.core.foreground_app import get_foreground_process_name
from agent.core.idle_detector import get_os_idle_seconds
from agent.core.ipc_token import read_ipc_token
from agent.core.logger import get_logger
from agent.tray.notification_poller import NotificationPoller
from agent.tray.popup_ui import (
    show_diagnostics_dialog,
    show_kid_dashboard_window,
    show_popup_async,
    show_wrong_block_dialog,
)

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

_ICON_STATE_BADGES: dict[str, tuple[int, int, int, int]] = {
    "healthy": (16, 185, 129, 255),  # Emerald green
    "warning": (245, 158, 11, 255),  # Amber
    "offline": (245, 158, 11, 255),  # Amber
    "locked": (239, 68, 68, 255),    # Crimson red
}


def get_tray_menu_labels() -> list[str]:
    """Return all Tray menu captions; strictly excludes Quit/Exit options (NT1/F5)."""
    return list(TRAY_MENU_LABELS)


def build_tray_icon_image(size: int = 64, state: str = "healthy") -> Image.Image:
    """Render a crisp shield emblem with inner highlight, checkmark & live status dot."""
    scale = 2
    canvas_sz = size * scale
    img = Image.new("RGBA", (canvas_sz, canvas_sz), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = 6 * scale
    mid = canvas_sz // 2
    top_y = pad
    shoulder_y = int(canvas_sz * 0.24)
    lower_y = int(canvas_sz * 0.64)
    bot_y = canvas_sz - pad

    outer_pts = [
        (mid, top_y),
        (canvas_sz - pad, shoulder_y),
        (canvas_sz - pad, lower_y),
        (mid, bot_y),
        (pad, lower_y),
        (pad, shoulder_y),
    ]
    draw.polygon(outer_pts, fill=(37, 99, 235, 255), outline=(224, 242, 254, 255))

    # Left glossy facet for depth
    left_facet = [
        (mid, top_y + 3 * scale),
        (mid, bot_y - 4 * scale),
        (pad + 3 * scale, lower_y - 2 * scale),
        (pad + 3 * scale, shoulder_y + 2 * scale),
    ]
    draw.polygon(left_facet, fill=(59, 130, 246, 255))

    # Crisp white protective checkmark
    stroke = max(3, int(4.5 * scale))
    draw.line(
        [
            (int(canvas_sz * 0.30), int(canvas_sz * 0.50)),
            (int(canvas_sz * 0.45), int(canvas_sz * 0.64)),
            (int(canvas_sz * 0.71), int(canvas_sz * 0.36)),
        ],
        fill=(255, 255, 255, 255),
        width=stroke,
        joint="curve",
    )

    # Live status dot at bottom-right
    dot_color = _ICON_STATE_BADGES.get(state, _ICON_STATE_BADGES["healthy"])
    r = int(canvas_sz * 0.17)
    cx = canvas_sz - r - 2 * scale
    cy = canvas_sz - r - 2 * scale
    draw.ellipse(
        (cx - r - 2 * scale, cy - r - 2 * scale, cx + r + 2 * scale, cy + r + 2 * scale),
        fill=(15, 23, 42, 255),
    )
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=dot_color)

    return img.resize((size, size), Image.Resampling.LANCZOS)


def derive_tray_visual_state(status: dict[str, Any] | None) -> tuple[str, str]:
    """Map /status snapshot to (icon_state, concise_tooltip)."""
    if not status:
        return ("offline", "OpenGuard Kids — Đang kết nối dịch vụ...")
    if status.get("is_locked"):
        return ("locked", "OpenGuard Kids — Thiết bị đang tạm khóa")
    is_online = bool(status.get("online", status.get("is_online", False)))
    rem_min = float(status.get("quota_remaining_min", 0) or 0)
    if not is_online:
        return ("offline", f"OpenGuard Kids — Ngoại tuyến · Còn {rem_min:.0f} phút")
    if rem_min <= 10:
        return ("warning", f"OpenGuard Kids — Sắp hết giờ! Còn {rem_min:.0f} phút")
    return ("healthy", f"OpenGuard Kids — Đang bảo vệ · Còn {rem_min:.0f} phút")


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
        self._icon_state = "healthy"
        self._icon_cache: dict[str, Image.Image] = {}

    def _headers(self) -> dict[str, str]:
        return {"X-IPC-Token": read_ipc_token()}

    def _fetch_status(self) -> dict[str, Any]:
        try:
            res = requests.get(
                f"{self.ipc_base_url}/status", headers=self._headers(), timeout=2.5
            )
            if res.status_code == 200:
                return res.json().get("data") or {}
        except Exception as exc:
            logger.debug("Không đọc được /status: %s", exc)
        return {}

    def _fetch_today_usage(self) -> list[dict[str, Any]]:
        try:
            res = requests.get(
                f"{self.ipc_base_url}/today-usage", headers=self._headers(), timeout=2.5
            )
            if res.status_code == 200:
                return (res.json().get("data") or {}).get("items") or []
        except Exception as exc:
            logger.debug("Không đọc được /today-usage: %s", exc)
        return []

    def _submit_extra_time(self, minutes: int = 15) -> bool:
        try:
            res = requests.post(
                f"{self.ipc_base_url}/request-extra-time",
                headers=self._headers(),
                json={"minutes": int(minutes)},
                timeout=3.0,
            )
            return res.status_code == 200
        except Exception as exc:
            logger.warning("Gửi yêu cầu thêm giờ lỗi: %s", exc)
            return False

    def action_show_status(self, *_args) -> None:
        show_kid_dashboard_window(
            fetch_status_fn=self._fetch_status,
            fetch_usage_fn=self._fetch_today_usage,
            on_extra_time=self._submit_extra_time,
            on_wrong_block=self.action_report_wrong_block,
            on_diagnostics=self.action_check_diagnostics,
            on_open_transparency=self.action_open_transparency,
        )

    def action_open_transparency(self, *_args) -> None:
        tok = read_ipc_token()
        webbrowser.open(f"{self.ipc_base_url}/transparency?token={tok}")

    def action_request_extra_time(self, *_args) -> None:
        if self._submit_extra_time(15):
            show_popup_async(
                "Xin thêm giờ",
                "Đã gửi yêu cầu xin thêm 15 phút tới phụ huynh!",
                use_tk=True,
                notif_type="override_granted",
            )

    def action_report_wrong_block(self, *_args) -> None:
        def _send_domain(domain: str) -> None:
            try:
                res = requests.post(
                    f"{self.ipc_base_url}/report-wrong-block",
                    headers=self._headers(),
                    json={"subject": domain},
                    timeout=3.0,
                )
                if res.status_code == 200:
                    show_popup_async(
                        "Đã gửi báo chặn nhầm",
                        f"Phụ huynh sẽ xem xét mở lại trang '{domain}'.",
                        use_tk=True,
                        notif_type="parent_reply",
                    )
            except Exception as exc:
                logger.warning("Báo chặn nhầm lỗi: %s", exc)

        show_wrong_block_dialog(_send_domain)

    def action_check_diagnostics(self, *_args) -> None:
        try:
            res = requests.get(
                f"{self.ipc_base_url}/diagnostics", headers=self._headers(), timeout=5.0
            ).json()
            show_diagnostics_dialog(res.get("data") or {})
        except Exception as exc:
            logger.warning("Chẩn đoán mạng lỗi: %s", exc)

    def _refresh_tray_visuals(self) -> None:
        if self.icon is None:
            return
        status = self._fetch_status()
        new_state, tooltip = derive_tray_visual_state(status)
        try:
            self.icon.title = tooltip
            if new_state != self._icon_state:
                if new_state not in self._icon_cache:
                    self._icon_cache[new_state] = build_tray_icon_image(state=new_state)
                self.icon.icon = self._icon_cache[new_state]
                self._icon_state = new_state
        except Exception as exc:
            logger.debug("Cập nhật icon/tooltip Tray lỗi: %s", exc)

    def _heartbeat_loop(self) -> None:
        while not self._stop_event.wait(5.0):
            self.bridge.send_heartbeat_once()
            self._refresh_tray_visuals()

    def run(self) -> None:
        import pystray

        menu = pystray.Menu(
            pystray.MenuItem("Xem trạng thái hôm nay", self.action_show_status, default=True),
            pystray.MenuItem("Hôm nay em đã dùng gì", self.action_open_transparency),
            pystray.MenuItem("Xin thêm giờ", self.action_request_extra_time),
            pystray.MenuItem("Con nghĩ trang này bị chặn nhầm", self.action_report_wrong_block),
            pystray.MenuItem("Kiểm tra kết nối mạng", self.action_check_diagnostics),
        )
        initial_icon = build_tray_icon_image(state="healthy")
        self._icon_cache["healthy"] = initial_icon
        self.icon = pystray.Icon(
            "OpenGuardKids",
            initial_icon,
            "OpenGuard Kids — Đang bảo vệ",
            menu,
        )
        self.poller.start()
        threading.Thread(target=self._heartbeat_loop, name="tray-hb", daemon=True).start()

        def _setup(icon) -> None:
            icon.visible = True
            icon.notify(STARTUP_NOTIFY_MESSAGE, STARTUP_NOTIFY_TITLE)
            self._refresh_tray_visuals()

        self.icon.run(setup=_setup)


def main() -> None:
    OpenGuardTrayApp().run()


if __name__ == "__main__":
    main()
