"""Client giao tiếp HTTP loopback giữa Tray UI (User Session) và OGKAgent Service (Session 0)."""

import requests

from agent.core.network_constants import IPC_PORT


# Các bước:
# 1. Thử import read_ipc_token từ agent.core.ipc_token và gọi để lấy token.
# 2. Nếu không import được (ImportError), trả về chuỗi rỗng "".
def _read_token() -> str:
    """Đọc mã xác thực IPC dùng chung từ tệp token cục bộ (trả về chuỗi rỗng nếu thiếu module).

    Ví dụ Input: Không có tham số.
    Ví dụ Output: "a8f5f167f44f4964..."
    """
    try:
        from agent.core.ipc_token import read_ipc_token

        return read_ipc_token()
    except ImportError:
        return ""


class IPCClient:
    """Client cho Tray UI (user session) giao tiếp với OGKAgent Service (Session 0)."""

    # Các bước:
    # 1. Chuẩn hóa base_url bằng cách bỏ dấu "/" ở cuối và lưu lại.
    # 2. Lưu token truyền tường minh (nếu có) và thời gian chờ timeout.
    def __init__(
        self,
        base_url: str = f"http://127.0.0.1:{IPC_PORT}",
        token: str | None = None,
        timeout: float = 3.0,
    ):
        """Khởi tạo IPCClient với địa chỉ loopback IPC, token xác thực và thời gian chờ.

        Ví dụ Input: base_url="http://127.0.0.1:47200", token="secret", timeout=3.0
        Ví dụ Output: IPCClient(base_url="http://127.0.0.1:47200", ...)
        """
        self.base_url = base_url.rstrip("/")
        self._explicit_token = token
        self.timeout = timeout

    # Các bước:
    # 1. Chọn token truyền tường minh nếu có, ngược lại gọi _read_token().
    # 2. Trả về dict chứa header "X-IPC-Token" nếu token không rỗng, ngược lại trả về dict rỗng.
    def _headers(self) -> dict[str, str]:
        """Tạo header HTTP ``X-IPC-Token`` để xác thực mọi yêu cầu gửi tới IPC Server.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"X-IPC-Token": "a8f5f167f44f4964..."}
        """
        tok = self._explicit_token if self._explicit_token is not None else _read_token()
        return {"X-IPC-Token": tok} if tok else {}

    # Các bước:
    # 1. Gửi yêu cầu HTTP GET tới endpoint /status kèm header xác thực và timeout.
    # 2. Gọi raise_for_status() để kiểm tra lỗi HTTP.
    # 3. Trích xuất và trả về trường "data" từ JSON phản hồi.
    def get_status(self) -> dict:
        """Lấy ảnh chụp trạng thái hoạt động hiện tại của thiết bị từ endpoint ``GET /status``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"quota_used_min": 25, "quota_remaining_min": 95.0, "is_locked": False}
        """
        resp = requests.get(
            f"{self.base_url}/status",
            headers=self._headers(),
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()["data"]

    # Các bước:
    # 1. Gửi yêu cầu HTTP GET tới endpoint /notifications kèm header xác thực và timeout.
    # 2. Gọi raise_for_status() để kiểm tra lỗi HTTP.
    # 3. Trích xuất và trả về danh sách ở trường "notifications" từ JSON phản hồi.
    def pop_notifications(self) -> list[dict]:
        """Lấy và rút các thông báo NT4 đang chờ hiển thị từ endpoint ``GET /notifications``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: [{"type": "domain_blocked", "domain": "facebook.com", ...}]
        """
        resp = requests.get(
            f"{self.base_url}/notifications",
            headers=self._headers(),
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()["notifications"]

    # Các bước:
    # 1. Gửi yêu cầu HTTP GET tới endpoint /today-usage kèm header xác thực và timeout.
    # 2. Gọi raise_for_status() để kiểm tra lỗi HTTP.
    # 3. Trích xuất và trả về trường "data" từ JSON phản hồi.
    def get_today_usage(self) -> dict:
        """Lấy thống kê ứng dụng và tên miền đã dùng hôm nay từ endpoint ``GET /today-usage``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"items": [{"type": "app_usage", "subject": "chrome.exe", ...}]}
        """
        resp = requests.get(
            f"{self.base_url}/today-usage",
            headers=self._headers(),
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()["data"]

    # Các bước:
    # 1. Gửi yêu cầu HTTP POST tới /tray/heartbeat với payload gồm idle_sec, foreground_process và session_locked.
    # 2. Gọi raise_for_status() để kiểm tra lỗi HTTP.
    # 3. Trả về toàn bộ JSON phản hồi từ server.
    def send_tray_heartbeat(
        self,
        idle_sec: float | None = None,
        foreground_process: str | None = None,
        session_locked: bool | None = None,
    ) -> dict:
        """Gửi telemetry phiên người dùng (idle, foreground app, lock) tới ``POST /tray/heartbeat``.

        Ví dụ Input: idle_sec=5.0, foreground_process="chrome.exe", session_locked=False
        Ví dụ Output: {"ok": True, "should_lock": False}
        """
        resp = requests.post(
            f"{self.base_url}/tray/heartbeat",
            json={
                "idle_sec": idle_sec,
                "foreground_process": foreground_process,
                "session_locked": session_locked,
            },
            headers=self._headers(),
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    # Các bước:
    # 1. Gửi yêu cầu HTTP POST tới /request-extra-time với payload {"minutes": minutes} và header xác thực.
    # 2. Gọi raise_for_status() để kiểm tra lỗi HTTP.
    # 3. Trả về toàn bộ JSON phản hồi từ server.
    def request_extra_time(self, minutes: int = 15) -> dict:
        """Gửi yêu cầu xin thêm thời gian sử dụng tới phụ huynh qua ``POST /request-extra-time``.

        Ví dụ Input: minutes=15
        Ví dụ Output: {"ok": True, "queued": True}
        """
        resp = requests.post(
            f"{self.base_url}/request-extra-time",
            json={"minutes": minutes},
            headers=self._headers(),
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    # Các bước:
    # 1. Gửi yêu cầu HTTP POST tới /report-wrong-block với payload {"subject": subject} và header xác thực.
    # 2. Gọi raise_for_status() để kiểm tra lỗi HTTP.
    # 3. Trả về toàn bộ JSON phản hồi từ server.
    def report_wrong_block(self, subject: str) -> dict:
        """Gửi phản hồi báo trang web hoặc ứng dụng bị chặn nhầm qua ``POST /report-wrong-block``.

        Ví dụ Input: subject="hocmai.vn"
        Ví dụ Output: {"ok": True, "subject": "hocmai.vn"}
        """
        resp = requests.post(
            f"{self.base_url}/report-wrong-block",
            json={"subject": subject},
            headers=self._headers(),
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()
