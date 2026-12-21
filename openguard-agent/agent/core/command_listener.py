"""Lắng nghe lệnh khẩn từ Server qua WebSocket thời gian thực, hỗ trợ TLS 1.2+ và ghim cert."""

import json
import ssl
import threading
from collections.abc import Callable
from urllib.parse import urlparse

import websocket

from agent.core.backoff import compute_backoff_with_jitter
from agent.core.cert_pinning import (
    compute_cert_fingerprint,
    create_pinned_ssl_context,
    load_expected_fingerprint,
)
from agent.core.config import load_config
from agent.core.logger import get_logger

logger = get_logger("command_listener")


class CommandListener(threading.Thread):
    """WebSocket listener nhận lệnh khẩn (< 5s), tự refresh JWT khi 4401 & TLS 1.2+."""

    # Các bước:
    # 1. Khởi tạo `threading.Thread` ở chế độ daemon với tên `OGK-CommandListener`.
    # 2. Lưu URL WebSocket, hàm cung cấp/làm mới token, đường dẫn CA và fingerprint chứng chỉ kỳ vọng.
    # 3. Lưu các callback xử lý lệnh (`on_lock_now`, `on_unlock`, `on_add_minutes`, `on_wipe_local_cache`), thông số backoff/ping và biến trạng thái.
    def __init__(
        self,
        ws_url: str,
        token_provider: Callable[[], str] | None = None,
        refresh_token_fn: Callable[[], str] | None = None,
        ca_cert_path: str | None = None,
        pinned_cert_path: str | None = None,
        expected_fingerprint: str | None = None,
        on_lock_now: Callable[[dict], None] | None = None,
        on_unlock: Callable[[dict], None] | None = None,
        on_add_minutes: Callable[[int, dict], None] | None = None,
        on_wipe_local_cache: Callable[[dict], None] | None = None,
        on_reward_tasks_changed: Callable[[dict], None] | None = None,
        initial_backoff_sec: float = 2.0,
        max_backoff_sec: float = 60.0,
        ping_interval: int = 25,
        ping_timeout: int = 10,
    ):
        """Khởi tạo luồng lắng nghe WebSocket với callback xử lý lệnh và thông số backoff.

        Ví dụ Input: ws_url="wss://127.0.0.1:8443/ws/agent/dev-1", on_lock_now=handle_lock
        Ví dụ Output: None
        """
        super().__init__(daemon=True, name="OGK-CommandListener")
        self.ws_url = ws_url
        self.token_provider = token_provider or (lambda: load_config().get("access_token", ""))
        self.refresh_token_fn = refresh_token_fn
        self.ca_cert_path = ca_cert_path
        self.expected_fingerprint = (
            expected_fingerprint.lower()
            if expected_fingerprint
            else (load_expected_fingerprint(pinned_cert_path) if pinned_cert_path else None)
        )
        self.on_lock_now = on_lock_now
        self.on_unlock = on_unlock
        self.on_add_minutes = on_add_minutes
        self.on_wipe_local_cache = on_wipe_local_cache
        self.on_reward_tasks_changed = on_reward_tasks_changed
        self.initial_backoff_sec = initial_backoff_sec
        self.max_backoff_sec = max_backoff_sec
        self.ping_interval = ping_interval
        self.ping_timeout = ping_timeout

        self.stop_event = threading.Event()
        self._current_ws: websocket.WebSocketApp | None = None
        self._last_close_code: int | None = None
        self._backoff = initial_backoff_sec

    # Các bước:
    # 1. Kiểm tra nếu `ws_url` không bắt đầu bằng `wss://` thì trả về `None`.
    # 2. Tạo `SSLContext` ép TLS 1.2+ qua `create_pinned_ssl_context` và cấu hình `cert_reqs=ssl.CERT_REQUIRED`.
    # 3. Gắn thêm `ca_certs` nếu có `self.ca_cert_path` và trả về dict `sslopt`.
    def _build_sslopt(self) -> dict | None:
        """Tạo cấu hình `sslopt` cho kết nối `wss://` với TLS 1.2+ và xác thực chứng chỉ.

        Ví dụ Output: {"context": <SSLContext>, "cert_reqs": ssl.CERT_REQUIRED} (hoặc None)
        """
        if not self.ws_url.startswith("wss://"):
            return None
        ctx = create_pinned_ssl_context(self.ca_cert_path)
        sslopt: dict = {
            "context": ctx,
            "cert_reqs": ssl.CERT_REQUIRED,
        }
        if self.ca_cert_path:
            sslopt["ca_certs"] = self.ca_cert_path
        return sslopt

    # Các bước:
    # 1. Bỏ qua và trả `True` nếu không cấu hình `expected_fingerprint` hoặc socket chưa hỗ trợ `getpeercert`.
    # 2. Lấy chứng chỉ peer dạng nhị phân DER và tính SHA-256 fingerprint thực tế.
    # 3. So sánh với `expected_fingerprint`; ghi log cảnh báo MITM và trả `False` nếu không khớp, ngược lại trả `True`.
    def _verify_pinned_peer_cert(self, ws) -> bool:
        """Kiểm tra SHA-256 fingerprint của chứng chỉ peer WebSocket để chống tấn công MITM.

        Ví dụ Input: ws=<WebSocketApp>
        Ví dụ Output: True (khớp fingerprint hoặc không cấu hình pin) hoặc False
        """
        if not self.expected_fingerprint:
            return True
        sock = getattr(ws, "sock", None)
        inner_sock = getattr(sock, "sock", None) if sock is not None else None
        if inner_sock is None or not hasattr(inner_sock, "getpeercert"):
            return True
        cert_der = inner_sock.getpeercert(binary_form=True)
        if not cert_der:
            return False
        live_fp = compute_cert_fingerprint(cert_der)
        if live_fp != self.expected_fingerprint:
            logger.error(
                "CẢNH BÁO MITM WebSocket (%s): cert %s != pinned %s",
                urlparse(self.ws_url).netloc,
                live_fp,
                self.expected_fingerprint,
            )
            return False
        return True

    # Các bước:
    # 1. Giải mã chuỗi JSON `raw_message` và kiểm tra kết quả là một `dict`.
    # 2. Xử lý các loại lệnh `pong`, `lock_now`, `unlock`, `add_minutes`, `wipe_local_cache` và gọi callback tương ứng.
    # 3. Ghi log cảnh báo và trả về `False` nếu lệnh không hợp lệ hoặc không được hỗ trợ.
    def dispatch_command(self, raw_message: str) -> bool:
        """Giải mã JSON từ WebSocket và gọi callback tương ứng với loại lệnh khẩn.

        Ví dụ Input: raw_message='{"type": "add_minutes", "minutes": 15}'
        Ví dụ Output: True (lệnh hợp lệ và đã xử lý) hoặc False
        """
        try:
            cmd = json.loads(raw_message)
        except json.JSONDecodeError:
            logger.warning("Bỏ qua message WebSocket không phải JSON hợp lệ")
            return False

        if not isinstance(cmd, dict):
            return False

        cmd_type = cmd.get("type")
        if cmd_type == "pong":
            return True
        if cmd_type == "lock_now":
            if self.on_lock_now:
                self.on_lock_now(cmd)
            return True
        if cmd_type == "unlock":
            if self.on_unlock:
                self.on_unlock(cmd)
            return True
        if cmd_type == "add_minutes":
            minutes = int(cmd.get("minutes", 15))
            if self.on_add_minutes:
                self.on_add_minutes(minutes, cmd)
            return True
        if cmd_type == "wipe_local_cache":
            if self.on_wipe_local_cache:
                self.on_wipe_local_cache(cmd)
            return True
        if cmd_type in ("reward_task_new", "reward_task_cancelled"):
            if self.on_reward_tasks_changed:
                self.on_reward_tasks_changed(cmd)
            return True

        logger.warning("Nhận loại lệnh WebSocket không hỗ trợ: %s", cmd_type)
        return False

    # Các bước:
    # 1. Tính thời gian chờ `delay` có jitter dựa trên `self._backoff` và `self.max_backoff_sec`.
    # 2. Nhân đôi `self._backoff` (giới hạn tối đa `self.max_backoff_sec`) cho lần thử kế tiếp và trả về `delay`.
    def next_reconnect_delay(self) -> float:
        """Tính thời gian chờ kết nối lại theo exponential backoff kèm jitter [0, 0.2 * backoff].

        Ví dụ Output: 2.34 (giây)
        """
        delay = compute_backoff_with_jitter(
            attempt=1,
            base_sec=self._backoff,
            max_sec=self.max_backoff_sec,
            jitter_ratio=0.2,
        )
        self._backoff = min(self.max_backoff_sec, self._backoff * 2.0)
        return delay

    # Các bước:
    # 1. Nếu mã đóng là `4401` và có `refresh_token_fn`, gọi làm mới JWT, đặt lại backoff và trả về `0.1` giây.
    # 2. Nếu làm mới token lỗi hoặc không phải mã `4401`, tính thời gian chờ qua `next_reconnect_delay()`.
    def handle_disconnect(self, close_status_code: int | None) -> float:
        """Xử lý sau khi WebSocket đóng: mã 4401 tự refresh JWT ngay, lỗi khác chờ backoff.

        Ví dụ Input: close_status_code=4401
        Ví dụ Output: 0.1 (giây trước khi kết nối lại ngay bằng token mới)
        """
        if close_status_code == 4401 and self.refresh_token_fn is not None:
            try:
                self.refresh_token_fn()
                self._backoff = self.initial_backoff_sec
                return 0.1
            except Exception as exc:
                logger.error("Refresh JWT sau 4401 thất bại: %s", exc)
        return self.next_reconnect_delay()

    # Các bước:
    # 1. Đặt lại `_last_close_code`, lấy access token hiện tại và tạo header `Authorization: Bearer`.
    # 2. Định nghĩa các callback `_on_open`, `_on_message`, `_on_error`, `_on_close` cho `WebSocketApp`.
    # 3. Khởi tạo `WebSocketApp`, chạy `run_forever` với `sslopt`/ping và trả về `_last_close_code`.
    def connect_once(self) -> int | None:
        """Mở một phiên kết nối WebSocket tới Server và chạy vòng lặp nhận tin nhắn tới khi đóng.

        Ví dụ Output: 1000 (mã đóng WebSocket hoặc None nếu chưa nhận được close frame)
        """
        self._last_close_code = None
        token = self.token_provider()
        headers = [f"Authorization: Bearer {token}"]

        # Các bước:
        # 1. Kiểm tra chứng chỉ ghim qua `_verify_pinned_peer_cert(ws)`; nếu sai thì đóng kết nối ngay.
        # 2. Đặt lại `self._backoff` về giá trị ban đầu và ghi log kết nối thành công.
        def _on_open(ws):
            """Xác thực cert ghim khi vừa mở WebSocket và đặt lại thời gian backoff ban đầu.

            Ví dụ Input: ws=<WebSocketApp>
            Ví dụ Output: None
            """
            if not self._verify_pinned_peer_cert(ws):
                ws.close()
                return
            self._backoff = self.initial_backoff_sec
            logger.info("Kết nối WebSocket CommandListener thành công")

        # Các bước:
        # 1. Chuyển chuỗi `message` nhận được cho `self.dispatch_command` xử lý.
        def _on_message(_ws, message: str):
            """Nhận chuỗi thông điệp từ Server và chuyển cho `dispatch_command` xử lý.

            Ví dụ Input: _ws=<WebSocketApp>, message='{"type": "lock_now"}'
            Ví dụ Output: None
            """
            self.dispatch_command(message)

        # Các bước:
        # 1. Ghi log cảnh báo chi tiết lỗi kết nối WebSocket.
        def _on_error(_ws, error):
            """Ghi nhật ký cảnh báo khi kết nối WebSocket gặp lỗi.

            Ví dụ Input: _ws=<WebSocketApp>, error=OSError("Connection refused")
            Ví dụ Output: None
            """
            logger.warning("WebSocket lỗi: %s", error)

        # Các bước:
        # 1. Lưu `close_status_code` vào `self._last_close_code` khi kết nối đóng.
        def _on_close(_ws, close_status_code, _close_msg):
            """Lưu mã trạng thái đóng kết nối để quyết định chiến lược kết nối lại.

            Ví dụ Input: _ws=<WebSocketApp>, close_status_code=4401, _close_msg="Unauthorized"
            Ví dụ Output: None
            """
            self._last_close_code = close_status_code

        ws_app = websocket.WebSocketApp(
            self.ws_url,
            header=headers,
            on_open=_on_open,
            on_message=_on_message,
            on_error=_on_error,
            on_close=_on_close,
        )
        self._current_ws = ws_app
        ws_app.run_forever(
            sslopt=self._build_sslopt(),
            ping_interval=self.ping_interval,
            ping_timeout=self.ping_timeout,
        )
        return self._last_close_code

    # Các bước:
    # 1. Lặp chừng nào `stop_event` chưa bật: gọi `connect_once()` để duy trì kết nối WebSocket.
    # 2. Nếu chưa dừng sau khi ngắt kết nối, tính thời gian chờ qua `handle_disconnect(close_code)` và đợi trên `stop_event`.
    def run(self) -> None:
        """Vòng lặp chính giữ kết nối WebSocket liên tục với backoff cho tới khi gọi `stop()`."""
        while not self.stop_event.is_set():
            close_code = self.connect_once()
            if self.stop_event.is_set():
                break
            wait_sec = self.handle_disconnect(close_code)
            self.stop_event.wait(timeout=wait_sec)

    # Các bước:
    # 1. Bật cờ `self.stop_event` để kết thúc vòng lặp `run`.
    # 2. Nếu đang có phiên `_current_ws`, thử gọi `close()` để ngắt kết nối ngay.
    def stop(self) -> None:
        """Báo hiệu dừng luồng CommandListener và đóng phiên WebSocket hiện tại nếu có."""
        self.stop_event.set()
        if self._current_ws is not None:
            try:
                self._current_ws.close()
            except Exception:
                pass
