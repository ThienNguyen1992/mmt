"""Ứng dụng khay hệ thống (pystray) trong User Session thực thi NT1/NT3/NT4/NT5 và cầu Session 0."""

from __future__ import annotations

import ctypes
import sys
import threading
import time
import webbrowser
from typing import Any, Callable

import requests
from PIL import Image, ImageDraw

from agent.core.account_check import is_child_account_admin
from agent.core.foreground_app import get_foreground_process_name
from agent.core.idle_detector import get_os_idle_seconds
from agent.core.ipc_token import read_ipc_token
from agent.core.logger import get_logger
from agent.core.network_constants import IPC_PORT
from agent.core.session_lock_monitor import is_user_session_locked
from agent.tray.kid_text import format_seconds, status_seconds
from agent.tray.notification_poller import NotificationPoller
from agent.tray.popup_ui import (
    show_diagnostics_dialog,
    show_safesearch_dialog,
    show_kid_dashboard_window,
    show_popup_async,
    show_reward_tasks_window,
    show_wrong_block_dialog,
)

logger = get_logger("tray.app")

# Tiêu đề thông báo hiển thị khi biểu tượng khay hệ thống khởi động.
STARTUP_NOTIFY_TITLE = "OpenGuard Kids"
# Nội dung thông báo đồng hành minh bạch hiển thị lúc khởi chạy Tray App.
STARTUP_NOTIFY_MESSAGE = "🛡️ OpenGuard Kids đang bảo vệ máy tính này cho em!"
# Chu kỳ (giây) Tray gửi telemetry và hỏi Service có cần khóa máy không
TRAY_HEARTBEAT_INTERVAL_SEC = 1.0
# Chu kỳ (giây) đọc lại quyền admin của tài khoản trẻ, tránh gọi API nhóm người dùng mỗi giây
ADMIN_RECHECK_SEC = 60.0
# Số nhịp heartbeat giữa hai lần vẽ lại icon/tooltip Tray (mỗi 1 giây để đồng hồ chạy theo giây)
TRAY_VISUAL_REFRESH_EVERY = 1

# Danh sách các mục menu ngữ cảnh của Tray App (tuyệt đối không có nút Thoát/Quit).
TRAY_MENU_LABELS: tuple[str, ...] = (
    "Hôm nay em đã dùng gì?",
    "Xem chi tiết trên trình duyệt",
    "Xin thêm 15 phút",
    "Báo trang bị chặn nhầm",
    "Kiểm tra kết nối mạng",
    "Kiểm tra SafeSearch",
    "Nhiệm vụ của em",
)

# Màu RGBA của chấm trạng thái ở góc dưới phải biểu tượng chiếc khiên theo từng tình huống.
_ICON_STATE_BADGES: dict[str, tuple[int, int, int, int]] = {
    "healthy": (16, 185, 129, 255),  # Xanh ngọc
    "warning": (245, 158, 11, 255),  # Vàng hổ phách
    "offline": (245, 158, 11, 255),  # Vàng hổ phách
    "locked": (239, 68, 68, 255),  # Đỏ cảnh báo
}


# Các bước:
# 1. Chuyển tuple TRAY_MENU_LABELS thành list và trả về.
def get_tray_menu_labels() -> list[str]:
    """Trả về toàn bộ nhãn menu Tray; nghiêm ngặt loại bỏ tùy chọn Quit/Exit (NT1/F5).

    Ví dụ Input: Không có tham số.
    Ví dụ Output: ["Xem trạng thái hôm nay", "Hôm nay em đã dùng gì", ...]
    """
    return list(TRAY_MENU_LABELS)


# Các bước:
# 1. Tạo canvas RGBA kích thước gấp đôi (scale = 2) để vẽ chống răng cưa.
# 2. Vẽ đa giác hình chiếc khiên màu xanh dương kèm mảng sáng bên trái tạo chiều sâu 3D.
# 3. Vẽ dấu tích màu trắng ở trung tâm chiếc khiên.
# 4. Lấy màu trạng thái từ _ICON_STATE_BADGES và vẽ chấm tròn viền tối ở góc dưới phải.
# 5. Thu nhỏ ảnh về kích thước (size, size) bằng Image.Resampling.LANCZOS và trả về.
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


# Các bước:
# 1. Nếu status rỗng hoặc None, trả về ("offline", "OpenGuard Kids — Đang kết nối...").
# 2. Nếu status["is_locked"] là True, trả về ("locked", "OpenGuard Kids — Máy đang tạm khóa").
# 3. Đọc trạng thái online và số phút còn lại quota_remaining_min.
# 4. Trả về ("offline", ...) nếu mất mạng, ("warning", ...) nếu còn <= 10 phút, ngược lại trả về ("healthy", ...).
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
    rem_sec = status_seconds(status, "quota_remaining")
    left = format_seconds(rem_sec)
    if not is_online:
        return ("offline", f"OpenGuard Kids — Mất mạng · Còn {left}")
    if rem_sec <= 10 * 60:
        return ("warning", f"OpenGuard Kids — Sắp hết giờ! Còn {left}")
    return ("healthy", f"OpenGuard Kids — Đang bảo vệ · Còn {left}")


# Các bước:
# 1. Kiểm tra nếu không phải hệ điều hành Windows (sys.platform != "win32") thì trả về False.
# 2. Gọi ctypes.windll.user32.LockWorkStation() và trả về kết quả bool.
# 3. Nếu có ngoại lệ, ghi log cảnh báo và trả về False.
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

    # Các bước:
    # 1. Lưu URL IPC, hàm lấy token, session HTTP (hoặc tạo mới), và các callback khóa máy/đo phiên người dùng.
    # 2. Gọi admin_fn() một lần để lưu trạng thái user_is_admin (gán None nếu lỗi).
    def __init__(
        self,
        ipc_base_url: str = f"http://127.0.0.1:{IPC_PORT}",
        token_provider: Callable[[], str] = read_ipc_token,
        session: requests.Session | None = None,
        lock_fn: Callable[[], bool] = lock_user_workstation,
        idle_fn: Callable[[], float] = get_os_idle_seconds,
        fg_fn: Callable[[], str | None] = get_foreground_process_name,
        session_lock_fn: Callable[[], bool] = is_user_session_locked,
        admin_fn: Callable[[], bool | None] = is_child_account_admin,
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
        # Quyền admin của tài khoản có thể đổi giữa phiên (bố mẹ hạ quyền cho trẻ) nên kiểm tra
        # lại định kỳ thay vì chỉ một lần lúc khởi động.
        self.admin_fn = admin_fn
        self.user_is_admin: bool | None = None
        self._admin_checked_at = 0.0
        self._refresh_admin_flag()

    # Đọc lại quyền admin của người dùng phiên tối đa mỗi ADMIN_RECHECK_SEC giây (lỗi -> None)
    def _refresh_admin_flag(self) -> None:
        now = time.monotonic()
        if self._admin_checked_at and now - self._admin_checked_at < ADMIN_RECHECK_SEC:
            return
        self._admin_checked_at = now
        try:
            self.user_is_admin = self.admin_fn()
        except Exception:
            self.user_is_admin = None

    # Các bước:
    # 1. Lấy IPC token qua token_provider(); nếu không có token thì trả về None.
    # 2. Thu thập payload gồm idle_sec, foreground_process, session_locked và user_is_admin.
    # 3. Gửi HTTP POST tới /tray/heartbeat kèm header X-IPC-Token và timeout 3 giây.
    # 4. Nếu HTTP 200, đọc JSON; nếu data.get("should_lock") là True thì gọi lock_fn(), rồi trả về data.
    # 5. Nếu status != 200 hoặc gặp ngoại lệ, ghi log debug (khi lỗi) và trả về None.
    def send_heartbeat_once(self) -> dict | None:
        """Gửi một nhịp telemetry lên ``POST /tray/heartbeat`` và khóa máy nếu ``should_lock=True``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"ok": True, "should_lock": False} (hoặc None nếu lỗi/thiếu token)
        """
        token = self.token_provider()
        if not token:
            return None
        self._refresh_admin_flag()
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

    # Các bước:
    # 1. Lưu ipc_base_url và khởi tạo TrayTelemetryBridge cùng NotificationPoller (use_tk=True).
    # 2. Khởi tạo _stop_event, icon = None, _icon_state = "healthy" và bộ đệm _icon_cache.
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

    def _http(self) -> requests.Session:
        """Lấy hoặc khởi tạo requests.Session dùng lại cho kết nối IPC loopback."""
        if getattr(self, "session", None) is None:
            self.session = requests.Session()
        return self.session

    # Các bước:
    # 1. Đọc IPC token bằng read_ipc_token() và trả về dict header {"X-IPC-Token": ...}.
    def _headers(self) -> dict[str, str]:
        """Tạo header xác thực ``X-IPC-Token`` cho các yêu cầu HTTP tới Service.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"X-IPC-Token": "a8f5f167..."}
        """
        return {"X-IPC-Token": read_ipc_token()}

    # Các bước:
    # 1. Gửi HTTP GET tới /status kèm header xác thực và timeout 2.5 giây.
    # 2. Nếu HTTP 200 thì trả về trường "data" từ JSON (hoặc {}); nếu lỗi thì ghi log debug và trả về {}.
    def _fetch_status(self) -> dict[str, Any]:
        """Lấy dữ liệu trạng thái thiết bị từ endpoint ``GET /status``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"quota_used_min": 20, "quota_remaining_min": 100.0, ...}
        """
        try:
            res = self._http().get(
                f"{self.ipc_base_url}/status", headers=self._headers(), timeout=2.5
            )
            if res.status_code == 200:
                return res.json().get("data") or {}
        except Exception as exc:
            logger.debug("Không đọc được /status: %s", exc)
        return {}

    # Các bước:
    # 1. Gửi HTTP GET tới /today-usage kèm header xác thực và timeout 2.5 giây.
    # 2. Nếu HTTP 200 thì trả về danh sách "items" trong "data" (hoặc []); nếu lỗi thì ghi log debug và trả về [].
    def _fetch_today_usage(self) -> list[dict[str, Any]]:
        """Lấy danh sách nhật ký sử dụng ứng dụng/web trong ngày từ ``GET /today-usage``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: [{"type": "app_usage", "subject": "chrome.exe", "total_sec": 600}]
        """
        try:
            res = self._http().get(
                f"{self.ipc_base_url}/today-usage", headers=self._headers(), timeout=2.5
            )
            if res.status_code == 200:
                return (res.json().get("data") or {}).get("items") or []
        except Exception as exc:
            logger.debug("Không đọc được /today-usage: %s", exc)
        return []

    # Các bước:
    # 1. Gửi HTTP POST tới /request-extra-time với payload {"minutes": int(minutes)}.
    # 2. Nếu HTTP 429 (hết lượt), lấy thông báo lỗi, gọi show_popup_async(...) và trả về False.
    # 3. Trả về True nếu HTTP 200; nếu gặp ngoại lệ thì ghi log cảnh báo và trả về False.
    def _submit_extra_time(self, minutes: int = 15) -> bool:
        """Gửi yêu cầu xin thêm ``minutes`` phút sử dụng tới ``POST /request-extra-time``.

        Ví dụ Input: minutes=15
        Ví dụ Output: True (nếu HTTP 200)
        """
        try:
            res = self._http().post(
                f"{self.ipc_base_url}/request-extra-time",
                headers=self._headers(),
                json={"minutes": int(minutes)},
                timeout=3.0,
            )
            if res.status_code == 429:
                err_msg = (res.json() or {}).get("error") or "Hôm nay em đã hết lượt xin thêm giờ."
                show_popup_async(
                    "⏱ Hết lượt xin thêm giờ",
                    err_msg,
                    use_tk=True,
                    notif_type="quota_warning",
                )
                return False
            return res.status_code == 200
        except Exception as exc:
            logger.warning("Gửi yêu cầu thêm giờ lỗi: %s", exc)
            return False

    # Các bước:
    # 1. Gọi show_kid_dashboard_window() và truyền các hàm lấy trạng thái, usage và xử lý thao tác từ Tray.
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

    # Các bước:
    # 1. Đọc IPC token bằng read_ipc_token().
    # 2. Mở URL /transparency?token=... trên trình duyệt mặc định bằng webbrowser.open().
    def action_open_transparency(self, *_args) -> None:
        """Mở trang web minh bạch hoạt động hôm nay trên trình duyệt mặc định.

        Ví dụ Input: *_args=()
        Ví dụ Output: None
        """
        tok = read_ipc_token()
        webbrowser.open(f"{self.ipc_base_url}/transparency?token={tok}")

    # Các bước:
    # 1. Gọi _submit_extra_time(15) để gửi yêu cầu xin thêm 15 phút.
    # 2. Nếu gửi thành công, gọi show_popup_async() để hiện pop-up xác nhận cho trẻ.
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

    # Các bước:
    # 1. Định nghĩa hàm nội bộ _send_domain để gửi tên miền bị chặn nhầm lên Service.
    # 2. Gọi show_wrong_block_dialog(_send_domain) để mở hộp thoại nhập tên miền cho trẻ.
    def action_report_wrong_block(self, *_args) -> None:
        """Mở hộp thoại cho phép trẻ nhập và gửi tên miền bị chặn nhầm tới phụ huynh.

        Ví dụ Input: *_args=()
        Ví dụ Output: None
        """

        # Các bước:
        # 1. Gửi HTTP POST tới /report-wrong-block với payload {"subject": domain}.
        # 2. Nếu HTTP 200, gọi show_popup_async() để thông báo đã gửi cho bố mẹ.
        # 3. Nếu gặp ngoại lệ, ghi log cảnh báo.
        def _send_domain(domain: str) -> None:
            """Gửi tên miền ``domain`` lên ``POST /report-wrong-block`` và hiện Toast xác nhận.

            Ví dụ Input: domain="hocmai.vn"
            Ví dụ Output: None
            """
            try:
                res = self._http().post(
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

    # Các bước:
    # 1. Gửi HTTP GET tới /diagnostics và đọc JSON phản hồi.
    # 2. Gọi show_diagnostics_dialog() với dữ liệu từ trường "data"; ghi log cảnh báo nếu lỗi.
    def action_check_diagnostics(self, *_args) -> None:
        """Gọi ``GET /diagnostics`` và mở hộp thoại chẩn đoán kết nối mạng cho trẻ.

        Ví dụ Input: *_args=()
        Ví dụ Output: None
        """
        try:
            res = self._http().get(
                f"{self.ipc_base_url}/diagnostics", headers=self._headers(), timeout=5.0
            ).json()
            show_diagnostics_dialog(res.get("data") or {})
        except Exception as exc:
            logger.warning("Chẩn đoán mạng lỗi: %s", exc)

    def _fetch_reward_tasks(self) -> dict[str, Any]:
        """Lấy danh sách nhiệm vụ từ ``GET /reward-tasks`` (rỗng nếu lỗi)."""
        try:
            res = self._http().get(
                f"{self.ipc_base_url}/reward-tasks", headers=self._headers(), timeout=5.0
            )
            if res.status_code == 200:
                return res.json().get("data") or {}
        except Exception as exc:
            logger.debug("Lấy nhiệm vụ lỗi: %s", exc)
        return {"items": [], "online": False}

    def _send_reward_action(self, task_id: str, action: str) -> tuple[bool, str]:
        """Gửi thao tác nhiệm vụ qua ``POST /reward-tasks/action``; trả về (thành công, lỗi)."""
        try:
            res = self._http().post(
                f"{self.ipc_base_url}/reward-tasks/action",
                headers=self._headers(),
                json={"task_id": task_id, "action": action},
                timeout=15.0,
            )
            data = res.json()
            if res.status_code == 200 and data.get("ok"):
                return True, ""
            return False, str(data.get("error") or "Không gửi được")
        except Exception as exc:
            logger.warning("Gửi thao tác nhiệm vụ lỗi: %s", exc)
            return False, "Không kết nối được OpenGuard trên máy"

    def action_open_reward_tasks(self, *_args) -> None:
        """Mở cửa sổ "Nhiệm vụ của em" (lịch sử, trạng thái, nút Làm/Từ chối/Hoàn thành/Bỏ qua)."""
        show_reward_tasks_window(self._fetch_reward_tasks, self._send_reward_action)

    # Các bước:
    # 1. Gửi HTTP GET tới /safesearch-check và đọc JSON phản hồi.
    # 2. Gọi show_safesearch_dialog() với dữ liệu từ trường "data"; ghi log cảnh báo nếu lỗi.
    def action_check_safesearch(self, *_args) -> None:
        """Gọi ``GET /safesearch-check`` và mở hộp thoại ✅/❌ cho Google, YouTube, Bing, DuckDuckGo.

        Ví dụ Input: *_args=()
        Ví dụ Output: None
        """
        try:
            res = self._http().get(
                f"{self.ipc_base_url}/safesearch-check", headers=self._headers(), timeout=15.0
            ).json()
            show_safesearch_dialog(res.get("data") or {})
        except Exception as exc:
            logger.warning("Kiểm tra SafeSearch lỗi: %s", exc)

    # Các bước:
    # 1. Thoát sớm nếu self.icon chưa được khởi tạo.
    # 2. Gọi _fetch_status() và derive_tray_visual_state() để lấy (new_state, tooltip).
    # 3. Cập nhật self.icon.title; nếu trạng thái icon thay đổi thì lấy/vẽ icon mới từ _icon_cache và gán cho self.icon.icon.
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

    # Các bước:
    # 1. Khởi tạo biến đếm tick = 0 và chờ theo chu kỳ TRAY_HEARTBEAT_INTERVAL_SEC trên _stop_event.
    # 2. Ở mỗi nhịp, gọi self.bridge.send_heartbeat_once() và tăng tick.
    # 3. Cứ mỗi TRAY_VISUAL_REFRESH_EVERY nhịp thì gọi self._refresh_tray_visuals() để làm mới icon/tooltip.
    def _heartbeat_loop(self) -> None:
        """Gửi telemetry và hỏi lệnh khóa mỗi giây; làm mới icon Tray mỗi vài giây.

        Hỏi Service mỗi 1 giây để lệnh khóa (ngoài khung giờ, lệnh khẩn) có hiệu lực dưới
        5 giây theo đề bài F1/F4; gọi IPC qua 127.0.0.1 nên chi phí không đáng kể.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        tick = 0
        while not self._stop_event.wait(TRAY_HEARTBEAT_INTERVAL_SEC):
            try:
                self.bridge.send_heartbeat_once()
            except Exception as exc:
                # Một lỗi đo lường không được làm chết luồng: mất telemetry thì Service không biết
                # phiên đã khóa và sẽ trừ giờ liên tục.
                logger.warning("Heartbeat Tray lỗi, sẽ thử lại: %s", exc)
            tick += 1
            if tick % TRAY_VISUAL_REFRESH_EVERY == 0:
                self._refresh_tray_visuals()

    # Các bước:
    # 1. Import pystray, tạo pystray.Menu gồm 5 mục tương tác (không có Quit/Exit).
    # 2. Vẽ icon ban đầu trạng thái "healthy", lưu vào _icon_cache và tạo đối tượng pystray.Icon.
    # 3. Khởi động NotificationPoller và luồng nền _heartbeat_loop.
    # 4. Định nghĩa hàm _setup(icon) rồi chạy vòng lặp sự kiện self.icon.run(setup=_setup).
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
            pystray.MenuItem(TRAY_MENU_LABELS[6], self.action_open_reward_tasks),
            pystray.MenuItem(TRAY_MENU_LABELS[3], self.action_report_wrong_block),
            pystray.MenuItem(TRAY_MENU_LABELS[4], self.action_check_diagnostics),
            pystray.MenuItem(TRAY_MENU_LABELS[5], self.action_check_safesearch),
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

        # Các bước:
        # 1. Bật hiển thị biểu tượng Tray (icon.visible = True).
        # 2. Gửi thông báo khởi động bằng icon.notify(...) và gọi _refresh_tray_visuals() lần đầu.
        def _setup(icon) -> None:
            """Hiển thị biểu tượng Tray, bắn thông báo khởi động và cập nhật trạng thái lần đầu.

            Ví dụ Input: icon=pystray.Icon(...)
            Ví dụ Output: None
            """
            icon.visible = True
            icon.notify(STARTUP_NOTIFY_MESSAGE, STARTUP_NOTIFY_TITLE)
            self._refresh_tray_visuals()

        self.icon.run(setup=_setup)


# Các bước:
# 1. Khởi tạo OpenGuardTrayApp và gọi phương thức run() để chạy ứng dụng khay hệ thống.
def main() -> None:
    """Điểm vào khởi chạy ứng dụng OpenGuardTrayApp trong User Session.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: None
    """
    OpenGuardTrayApp().run()


if __name__ == "__main__":
    main()
