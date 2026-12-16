"""Ứng dụng khay hệ thống (pystray) trong User Session thực thi NT1/NT3/NT4/NT5 và cầu Session 0."""

from __future__ import annotations

import ctypes
import sys
import threading
import webbrowser
from typing import Any, Callable

import requests
from PIL import Image, ImageDraw
from shared.network_constants import IPC_PORT

from agent.core.account_check import is_member_of_administrators
from agent.core.foreground_app import get_foreground_process_name
from agent.core.idle_detector import get_os_idle_seconds
from agent.core.ipc_token import read_ipc_token
from agent.core.logger import get_logger
from agent.core.session_lock_monitor import is_workstation_locked
from agent.tray.kid_text import format_minutes
from agent.tray.notification_poller import NotificationPoller
from agent.tray.popup_ui import (
    show_diagnostics_dialog,
    show_kid_dashboard_window,
    show_popup_async,
    show_wrong_block_dialog,
)

logger = get_logger("tray.app")

# Tiêu đề thông báo hiển thị khi biểu tượng khay hệ thống khởi động.
STARTUP_NOTIFY_TITLE = "OpenGuard Kids"
# Nội dung thông báo đồng hành minh bạch hiển thị lúc khởi chạy Tray App.
STARTUP_NOTIFY_MESSAGE = "🛡️ OpenGuard Kids đang bảo vệ máy tính này cho em!"
# Chu kỳ (giây) Tray gửi telemetry và hỏi Service có cần khóa máy không
TRAY_HEARTBEAT_INTERVAL_SEC = 1.0
# Số nhịp heartbeat giữa hai lần vẽ lại icon/tooltip Tray (≈ 5 giây)
TRAY_VISUAL_REFRESH_EVERY = 5

# Danh sách các mục menu ngữ cảnh của Tray App (tuyệt đối không có nút Thoát/Quit).
TRAY_MENU_LABELS: tuple[str, ...] = (
    "Hôm nay em đã dùng gì?",
    "Xem chi tiết trên trình duyệt",
    "Xin thêm 15 phút",
    "Báo trang bị chặn nhầm",
    "Kiểm tra kết nối mạng",
)

# Màu RGBA của chấm trạng thái ở góc dưới phải biểu tượng chiếc khiên theo từng tình huống.
_ICON_STATE_BADGES: dict[str, tuple[int, int, int, int]] = {
    "healthy": (16, 185, 129, 255),  # Xanh ngọc
    "warning": (245, 158, 11, 255),  # Vàng hổ phách
    "offline": (245, 158, 11, 255),  # Vàng hổ phách
    "locked": (239, 68, 68, 255),  # Đỏ cảnh báo
}


def get_tray_menu_labels() -> list[str]:
    """Trả về toàn bộ nhãn menu Tray; nghiêm ngặt loại bỏ tùy chọn Quit/Exit (NT1/F5).

    Ví dụ Input: Không có tham số.
    Ví dụ Output: ["Xem trạng thái hôm nay", "Hôm nay em đã dùng gì", ...]
    """
    return list(TRAY_MENU_LABELS)


def build_tray_icon_image(size: int = 64, state: str = "healthy") -> Image.Image:
    """Vẽ biểu tượng chiếc khiên sắc nét kèm dấu tích và chấm trạng thái trực tiếp.

    Ví dụ Input: size=64, state="healthy"
    Ví dụ Output: Image(mode="RGBA", size=(64, 64))
    """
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

    # Mảng sáng bên trái tạo chiều sâu 3D cho chiếc khiên
    left_facet = [
        (mid, top_y + 3 * scale),
        (mid, bot_y - 4 * scale),
        (pad + 3 * scale, lower_y - 2 * scale),
        (pad + 3 * scale, shoulder_y + 2 * scale),
    ]
    draw.polygon(left_facet, fill=(59, 130, 246, 255))

    # Dấu tích bảo vệ màu trắng sắc nét ở trung tâm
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

    # Chấm tròn trạng thái ở góc dưới bên phải biểu tượng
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
    """Ánh xạ dữ liệu ``/status`` thành cặp ``(icon_state, tooltip_ngắn_gọn)``.

    Ví dụ Input: status={"online": True, "quota_remaining_min": 45, "is_locked": False}
    Ví dụ Output: ("healthy", "OpenGuard Kids — Đang bảo vệ · Còn 45 phút")
    """
    if not status:
        return ("offline", "OpenGuard Kids — Đang kết nối...")
    if status.get("is_locked"):
        return ("locked", "OpenGuard Kids — Máy đang tạm khóa")
    is_online = bool(status.get("online", status.get("is_online", False)))
    rem_min = float(status.get("quota_remaining_min", 0) or 0)
    if not is_online:
        return ("offline", f"OpenGuard Kids — Mất mạng · Còn {format_minutes(rem_min)}")
    if rem_min <= 10:
        return ("warning", f"OpenGuard Kids — Sắp hết giờ! Còn {format_minutes(rem_min)}")
    return ("healthy", f"OpenGuard Kids — Đang bảo vệ · Còn {format_minutes(rem_min)}")


def lock_user_workstation() -> bool:
    """Gọi an toàn API Win32 ``LockWorkStation()`` ngay từ trong User Session tương tác.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: True (nếu khóa màn hình thành công trên Windows)
    """
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.user32.LockWorkStation())
    except Exception as exc:
        logger.warning("Không thể khóa màn hình User Session: %s", exc)
        return False


class TrayTelemetryBridge:
    """Gửi telemetry phiên người dùng mỗi 5s về Service IPC và khóa màn hình khi được yêu cầu."""

    def __init__(
        self,
        ipc_base_url: str = f"http://127.0.0.1:{IPC_PORT}",
        token_provider: Callable[[], str] = read_ipc_token,
        session: requests.Session | None = None,
        lock_fn: Callable[[], bool] = lock_user_workstation,
        idle_fn: Callable[[], float] = get_os_idle_seconds,
        fg_fn: Callable[[], str | None] = get_foreground_process_name,
        session_lock_fn: Callable[[], bool] = is_workstation_locked,
        admin_fn: Callable[[], bool | None] = is_member_of_administrators,
    ) -> None:
        """Khởi tạo cầu nối telemetry với URL IPC, hàm lấy token và các hàm đo phiên người dùng.

        Ví dụ Input: ipc_base_url="http://127.0.0.1:47200"
        Ví dụ Output: TrayTelemetryBridge(ipc_base_url="http://127.0.0.1:47200", ...)
        """
        self.ipc_base_url = ipc_base_url.rstrip("/")
        self.token_provider = token_provider
        self.session = session or requests.Session()
        self.lock_fn = lock_fn
        self.idle_fn = idle_fn
        self.fg_fn = fg_fn
        self.session_lock_fn = session_lock_fn
        # Nhóm trong token cố định suốt phiên đăng nhập nên chỉ cần kiểm tra một lần
        try:
            self.user_is_admin = admin_fn()
        except Exception:
            self.user_is_admin = None

    def send_heartbeat_once(self) -> dict | None:
        """Gửi một nhịp telemetry lên ``POST /tray/heartbeat`` và khóa máy nếu ``should_lock=True``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"ok": True, "should_lock": False} (hoặc None nếu lỗi/thiếu token)
        """
        token = self.token_provider()
        if not token:
            return None
        payload = {
            "idle_sec": float(self.idle_fn()),
            "foreground_process": self.fg_fn(),
            "session_locked": bool(self.session_lock_fn()),
            "user_is_admin": self.user_is_admin,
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
    """Ứng dụng khay hệ thống Windows đầy đủ tương tác (không có nút Quit theo NT1/F5)."""

    def __init__(self, ipc_base_url: str = f"http://127.0.0.1:{IPC_PORT}") -> None:
        """Khởi tạo ứng dụng Tray cùng telemetry bridge, bộ poll thông báo và bộ đệm icon.

        Ví dụ Input: ipc_base_url="http://127.0.0.1:47200"
        Ví dụ Output: OpenGuardTrayApp(ipc_base_url="http://127.0.0.1:47200", ...)
        """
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
        """Tạo header xác thực ``X-IPC-Token`` cho các yêu cầu HTTP tới Service.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"X-IPC-Token": "a8f5f167..."}
        """
        return {"X-IPC-Token": read_ipc_token()}

    def _fetch_status(self) -> dict[str, Any]:
        """Lấy dữ liệu trạng thái thiết bị từ endpoint ``GET /status``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"quota_used_min": 20, "quota_remaining_min": 100.0, ...}
        """
        try:
            res = requests.get(f"{self.ipc_base_url}/status", headers=self._headers(), timeout=2.5)
            if res.status_code == 200:
                return res.json().get("data") or {}
        except Exception as exc:
            logger.debug("Không đọc được /status: %s", exc)
        return {}

    def _fetch_today_usage(self) -> list[dict[str, Any]]:
        """Lấy danh sách nhật ký sử dụng ứng dụng/web trong ngày từ ``GET /today-usage``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: [{"type": "app_usage", "subject": "chrome.exe", "total_sec": 600}]
        """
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
        """Gửi yêu cầu xin thêm ``minutes`` phút sử dụng tới ``POST /request-extra-time``.

        Ví dụ Input: minutes=15
        Ví dụ Output: True (nếu HTTP 200)
        """
        try:
            res = requests.post(
                f"{self.ipc_base_url}/request-extra-time",
                headers=self._headers(),
                json={"minutes": int(minutes)},
                timeout=3.0,
            )
            if res.status_code == 429:
                err_msg = (res.json() or {}).get("error") or "Hôm nay em đã hết lượt xin thêm giờ."
                show_toast("OpenGuard Kids", err_msg, self.icon)
                return False
            return res.status_code == 200
        except Exception as exc:
            logger.warning("Gửi yêu cầu thêm giờ lỗi: %s", exc)
            return False

    def action_show_status(self, *_args) -> None:
        """Mở cửa sổ Mini Dashboard hiển thị thời lượng còn lại và hoạt động hôm nay.

        Ví dụ Input: *_args=()
        Ví dụ Output: None
        """
        show_kid_dashboard_window(
            fetch_status_fn=self._fetch_status,
            fetch_usage_fn=self._fetch_today_usage,
            on_extra_time=self._submit_extra_time,
            on_wrong_block=self.action_report_wrong_block,
            on_diagnostics=self.action_check_diagnostics,
            on_open_transparency=self.action_open_transparency,
        )

    def action_open_transparency(self, *_args) -> None:
        """Mở trang web minh bạch hoạt động hôm nay trên trình duyệt mặc định.

        Ví dụ Input: *_args=()
        Ví dụ Output: None
        """
        tok = read_ipc_token()
        webbrowser.open(f"{self.ipc_base_url}/transparency?token={tok}")

    def action_request_extra_time(self, *_args) -> None:
        """Gửi yêu cầu xin thêm 15 phút và hiển thị Toast xác nhận cho trẻ.

        Ví dụ Input: *_args=()
        Ví dụ Output: None
        """
        if self._submit_extra_time(15):
            show_popup_async(
                "⏱ Đã gửi lời xin thêm giờ",
                "Em đã xin thêm 15 phút. Bố mẹ sẽ trả lời sớm nhé!",
                use_tk=True,
                notif_type="override_granted",
            )

    def action_report_wrong_block(self, *_args) -> None:
        """Mở hộp thoại cho phép trẻ nhập và gửi tên miền bị chặn nhầm tới phụ huynh.

        Ví dụ Input: *_args=()
        Ví dụ Output: None
        """

        def _send_domain(domain: str) -> None:
            """Gửi tên miền ``domain`` lên ``POST /report-wrong-block`` và hiện Toast xác nhận.

            Ví dụ Input: domain="hocmai.vn"
            Ví dụ Output: None
            """
            try:
                res = requests.post(
                    f"{self.ipc_base_url}/report-wrong-block",
                    headers=self._headers(),
                    json={"subject": domain},
                    timeout=3.0,
                )
                if res.status_code == 200:
                    show_popup_async(
                        "📨 Đã gửi cho bố mẹ",
                        f"Bố mẹ sẽ xem lại trang {domain} giúp em.",
                        use_tk=True,
                        notif_type="parent_reply",
                    )
            except Exception as exc:
                logger.warning("Báo chặn nhầm lỗi: %s", exc)

        show_wrong_block_dialog(_send_domain)

    def action_check_diagnostics(self, *_args) -> None:
        """Gọi ``GET /diagnostics`` và mở hộp thoại chẩn đoán kết nối mạng cho trẻ.

        Ví dụ Input: *_args=()
        Ví dụ Output: None
        """
        try:
            res = requests.get(
                f"{self.ipc_base_url}/diagnostics", headers=self._headers(), timeout=5.0
            ).json()
            show_diagnostics_dialog(res.get("data") or {})
        except Exception as exc:
            logger.warning("Chẩn đoán mạng lỗi: %s", exc)

    def _refresh_tray_visuals(self) -> None:
        """Cập nhật tooltip và biểu tượng chấm trạng thái của Tray icon theo ``/status``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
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
        """Gửi telemetry và hỏi lệnh khóa mỗi giây; làm mới icon Tray mỗi vài giây.

        Hỏi Service mỗi 1 giây để lệnh khóa (ngoài khung giờ, lệnh khẩn) có hiệu lực dưới
        5 giây theo đề bài F1/F4; gọi IPC qua 127.0.0.1 nên chi phí không đáng kể.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        tick = 0
        while not self._stop_event.wait(TRAY_HEARTBEAT_INTERVAL_SEC):
            self.bridge.send_heartbeat_once()
            tick += 1
            if tick % TRAY_VISUAL_REFRESH_EVERY == 0:
                self._refresh_tray_visuals()

    def run(self) -> None:
        """Khởi tạo menu pystray, bật các luồng nền và chạy vòng lặp khay hệ thống.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        import pystray

        menu = pystray.Menu(
            pystray.MenuItem(TRAY_MENU_LABELS[0], self.action_show_status, default=True),
            pystray.MenuItem(TRAY_MENU_LABELS[1], self.action_open_transparency),
            pystray.MenuItem(TRAY_MENU_LABELS[2], self.action_request_extra_time),
            pystray.MenuItem(TRAY_MENU_LABELS[3], self.action_report_wrong_block),
            pystray.MenuItem(TRAY_MENU_LABELS[4], self.action_check_diagnostics),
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
            """Hiển thị biểu tượng Tray, bắn thông báo khởi động và cập nhật trạng thái lần đầu.

            Ví dụ Input: icon=pystray.Icon(...)
            Ví dụ Output: None
            """
            icon.visible = True
            icon.notify(STARTUP_NOTIFY_MESSAGE, STARTUP_NOTIFY_TITLE)
            self._refresh_tray_visuals()

        self.icon.run(setup=_setup)


def main() -> None:
    """Điểm vào khởi chạy ứng dụng OpenGuardTrayApp trong User Session.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: None
    """
    OpenGuardTrayApp().run()


if __name__ == "__main__":
    main()
