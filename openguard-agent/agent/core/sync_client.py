"""Client đồng bộ HTTPS với Server: enroll thiết bị, heartbeat, tải policy và đẩy sự kiện."""

import hashlib
import platform
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from contextlib import contextmanager

import requests

from agent.core.app_name_registry import get_pending_names, mark_names_synced
from agent.core.backoff import compute_backoff_with_jitter
from agent.core.cert_pinning import build_pinned_session, load_expected_fingerprint
from agent.core.config import DEFAULT_CONFIG, load_config, save_config
from agent.core.event_queue import (
    get_pending_batch,
    increment_retry,
    mark_synced,
    quarantine_events,
)
from agent.core.logger import get_logger
from agent.core.policy_enforcer import PolicyEnforcer

logger = get_logger("sync_client")
_refresh_lock = threading.Lock()

# Mã 4xx có thể hết khi thử lại (xác thực, timeout, rate limit) nên không coi là từ chối vĩnh viễn
_RETRYABLE_4XX = {401, 403, 408, 409, 425, 429}


# Các bước:
# 1. Lấy `status_code` từ `resp`.
# 2. Trả về True nếu là mã lỗi 4xx và không nằm trong `_RETRYABLE_4XX`.
def _is_permanent_rejection(resp: requests.Response) -> bool:
    """Kiểm tra Server có từ chối nội dung request vĩnh viễn (4xx không thể thử lại) hay không.

    Ví dụ Input: resp=<Response [422]>
    Ví dụ Output: True (gửi lại y nguyên vẫn sẽ bị 422)
    """
    code = getattr(resp, "status_code", None)
    return isinstance(code, int) and 400 <= code < 500 and code not in _RETRYABLE_4XX


# Các bước:
# 1. Ghép chuỗi tên node, kiến trúc máy và bộ xử lý từ `platform`.
# 2. Băm SHA-256 và cắt lấy 32 ký tự hex đầu tiên.
def get_device_fingerprint() -> str:
    """Sinh mã định danh phần cứng 32 ký tự hex ổn định cho thiết bị hiện tại.

    Ví dụ Output: "9f86d081884c7d659a2feaa0c55ad015"
    """
    raw = f"{platform.node()}-{platform.machine()}-{platform.processor()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


# Các bước:
# 1. Nếu đã truyền sẵn `session`, trả về ngay session đó.
# 2. Nếu chưa có `pinned_cert_path`, đọc `pinned_cert_sha256` từ config rồi tạo `build_pinned_session`.
def _get_session(
    verify_cert_path: str | None = None,
    pinned_cert_path: str | None = None,
    session: requests.Session | None = None,
) -> requests.Session:
    """Tạo hoặc tái sử dụng `requests.Session` có bật TLS 1.2+ và Certificate Pinning.

    Ví dụ Input: verify_cert_path="./certs/ca.crt", pinned_cert_path="./certs/server.crt"
    Ví dụ Output: Đối tượng requests.Session đã cấu hình SSL pinning
    """
    if session is not None:
        return session
    pinned_fp = None if pinned_cert_path else load_config().get("pinned_cert_sha256")
    return build_pinned_session(
        pinned_cert_path=pinned_cert_path,
        ca_cert_path=verify_cert_path,
        expected_fingerprint=pinned_fp,
    )


@contextmanager
def _session_scope(
    verify_cert_path: str | None = None,
    pinned_cert_path: str | None = None,
    session: requests.Session | None = None,
):
    """Dùng session truyền vào hoặc tạo phiên TLS tạm và tự đóng khi xong."""
    if session is not None:
        yield session
        return
    http = _get_session(verify_cert_path, pinned_cert_path, None)
    try:
        yield http
    finally:
        http.close()


# Các bước:
# 1. Tạo session HTTP có SSL pinning và gửi POST `/enroll/device` kèm mã enroll, fingerprint và tên máy.
# 2. Kiểm tra lỗi HTTP, lưu `device_id`, `child_id`, cặp token, khóa công khai Ed25519 và fingerprint vào config.
def enroll(
    server_base_url: str,
    code: str,
    verify_cert_path: str | None = None,
    pinned_cert_path: str | None = None,
    device_name: str | None = None,
    session: requests.Session | None = None,
) -> dict:
    """Ghép đôi Agent với Server bằng mã 8 ký tự và lưu tokens + public key Ed25519.

    Ví dụ Input: server_base_url="https://127.0.0.1:8443", code="AB12CD34"
    Ví dụ Output: {"device_id": "dev-1", "child_id": "child-1", "access_token": "..."}
    """
    with _session_scope(verify_cert_path, pinned_cert_path, session) as http:
        resp = http.post(
            f"{server_base_url.rstrip('/')}/enroll/device",
            json={
                "code": code,
                "fingerprint": get_device_fingerprint(),
                "device_name": device_name or platform.node(),
            },
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()

    cfg = load_config()
    cfg.update(
        {
            "device_id": data["device_id"],
            "child_id": data["child_id"],
            "access_token": data["access_token"],
            "refresh_token": data["refresh_token"],
            "policy_public_key_pem": data["policy_public_key_pem"],
            "heartbeat_interval_sec": DEFAULT_CONFIG["heartbeat_interval_sec"],
            "enrolled": True,
        }
    )
    if pinned_cert_path:
        cfg["pinned_cert_sha256"] = load_expected_fingerprint(pinned_cert_path)
    cfg["installed_at"] = datetime.now(timezone.utc).isoformat()
    save_config(cfg)
    _start_counting_from_install()
    logger.info("Enroll thành công device_id=%s child_id=%s", data["device_id"], data["child_id"])
    return data


# Bắt đầu đếm web/app từ lúc cài xong:
# 1. Xóa sự kiện còn sót của lần cài trước trong DB cục bộ (lỗi DB không được làm hỏng việc ghép đôi).
def _start_counting_from_install() -> None:
    """Xóa lịch sử web/app cục bộ của lần cài trước sau khi ghép đôi thành công.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: None (log số sự kiện cũ đã xóa)
    """
    try:
        from agent.core.local_store import clear_activity_for_new_install, clear_policy_cache

        clear_policy_cache()
        removed = clear_activity_for_new_install()
        if removed:
            logger.info("Đã xóa %d sự kiện của lần cài trước, bắt đầu đếm lại", removed)
    except Exception as exc:  # pragma: no cover - chỉ ghi log, không chặn cài đặt
        logger.warning("Không xóa được lịch sử cũ khi cài lại: %s", exc)


# Các bước:
# 1. Giữ `_refresh_lock`, kiểm tra nếu token hiện tại đã được luồng khác đổi mới so với `expected_old_token` thì trả về ngay.
# 2. Gửi POST `/enroll/refresh` với `refresh_token`, cập nhật `access_token` mới vào config và trả về.
def refresh_access_token(
    server_base_url: str,
    verify_cert_path: str | None = None,
    pinned_cert_path: str | None = None,
    session: requests.Session | None = None,
    expected_old_token: str | None = None,
) -> str:
    """Làm mới access token an toàn đa luồng dưới Lock, tránh 2 worker refresh đè nhau.

    Ví dụ Input: server_base_url="https://127.0.0.1:8443", expected_old_token="old.jwt"
    Ví dụ Output: "new.jwt.token"
    """
    with _refresh_lock:
        cfg = load_config()
        current_token = cfg.get("access_token")
        if expected_old_token is not None and current_token and current_token != expected_old_token:
            return current_token

        with _session_scope(verify_cert_path, pinned_cert_path, session) as http:
            resp = http.post(
                f"{server_base_url.rstrip('/')}/enroll/refresh",
                json={"refresh_token": cfg["refresh_token"]},
                timeout=10,
            )
            resp.raise_for_status()
            new_token = resp.json()["access_token"]
            cfg["access_token"] = new_token
            save_config(cfg)
            return new_token


# Các bước:
# 1. Nạp `access_token` hiện tại gắn vào header `Authorization: Bearer ...` rồi gửi request bằng `http`.
# 2. Nếu nhận 401 (và không có header `X-Device-Revoked: 1`), gọi `refresh_access_token` rồi gửi lại request 1 lần.
def call_with_auto_refresh(
    method_name: str,
    url: str,
    server_base_url: str,
    verify_cert_path: str | None = None,
    pinned_cert_path: str | None = None,
    session: requests.Session | None = None,
    **kwargs,
) -> requests.Response:
    """Gửi HTTP request với Bearer token; tự động refresh token và retry 1 lần nếu gặp 401.

    Ví dụ Input: method_name="get", url="https://127.0.0.1:8443/policy/dev-1",
        server_base_url="https://127.0.0.1:8443"
    Ví dụ Output: Đối tượng requests.Response với status_code=200
    """
    with _session_scope(verify_cert_path, pinned_cert_path, session) as http:
        cfg = load_config()
        current_token = cfg.get("access_token", "")
        headers = dict(kwargs.pop("headers", {}))
        headers["Authorization"] = f"Bearer {current_token}"

        req_fn = getattr(http, method_name.lower())
        resp = req_fn(url, headers=headers, **kwargs)
        if resp.status_code == 401:
            headers_map = getattr(resp, "headers", None) or {}
            if headers_map.get("X-Device-Revoked") == "1":
                return resp
            new_token = refresh_access_token(
                server_base_url,
                verify_cert_path=verify_cert_path,
                pinned_cert_path=pinned_cert_path,
                session=http,
                expected_old_token=current_token,
            )
            headers["Authorization"] = f"Bearer {new_token}"
            resp = req_fn(url, headers=headers, **kwargs)
        return resp


# Các bước:
# 1. Đọc `device_id` từ config (ném ValueError nếu chưa enroll) và dựng payload heartbeat.
# 2. Gửi POST `/policy/heartbeat/{device_id}` qua `call_with_auto_refresh` và trả về JSON phản hồi.
def send_heartbeat(
    server_base_url: str,
    policy_version: int,
    quota_used_min: int,
    is_locked: bool = False,
    offline_since_iso: str | None = None,
    verify_cert_path: str | None = None,
    pinned_cert_path: str | None = None,
    session: requests.Session | None = None,
    security_flags: list[str] | None = None,
    offline_used_sec: int | None = None,
) -> dict:
    """Gửi heartbeat 60 giây kèm trạng thái khóa và thời lượng đã dùng lên Server.

    Ví dụ Input: server_base_url="https://127.0.0.1:8443", policy_version=5, quota_used_min=30
    Ví dụ Output: {"server_policy_version": 5, "policy_update_available": False, ...}
    """
    cfg = load_config()
    device_id = cfg.get("device_id")
    if not device_id:
        raise ValueError("Thiết bị chưa được enroll (thiếu device_id)")

    url = f"{server_base_url.rstrip('/')}/policy/heartbeat/{device_id}"
    payload = {
        "policy_version": policy_version,
        "quota_used_min": quota_used_min,
        "is_locked": is_locked,
        "offline_since_iso": offline_since_iso,
    }
    if security_flags:
        payload["security_flags"] = list(security_flags)[:8]
    if offline_since_iso and offline_used_sec is not None:
        payload["offline_used_sec"] = max(0, int(offline_used_sec))
    resp = call_with_auto_refresh(
        "post",
        url,
        server_base_url,
        verify_cert_path=verify_cert_path,
        pinned_cert_path=pinned_cert_path,
        session=session,
        json=payload,
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


# Các bước:
# 1. Đọc `device_id` từ config (ném ValueError nếu chưa enroll) và dựng payload `{reason, detail}`.
# 2. Gửi POST `/policy/disconnect/{device_id}` qua `call_with_auto_refresh` với `timeout` ngắn và trả về JSON.
def send_disconnect_notice(
    server_base_url: str,
    reason: str = "service_stopped",
    detail: str | None = None,
    verify_cert_path: str | None = None,
    pinned_cert_path: str | None = None,
    session: requests.Session | None = None,
    timeout: float = 3.0,
) -> dict:
    """Gửi thông báo ngắt kết nối tức thì lên Server khi service dừng hoặc mất tín hiệu Tray.

    Ví dụ Input: server_base_url="https://127.0.0.1:8443", reason="service_stopped"
    Ví dụ Output: {"ok": True}
    """
    cfg = load_config()
    device_id = cfg.get("device_id")
    if not device_id:
        raise ValueError("Thiết bị chưa được enroll (thiếu device_id)")

    url = f"{server_base_url.rstrip('/')}/policy/disconnect/{device_id}"
    payload = {"reason": reason, "detail": detail}
    resp = call_with_auto_refresh(
        "post",
        url,
        server_base_url,
        verify_cert_path=verify_cert_path,
        pinned_cert_path=pinned_cert_path,
        session=session,
        json=payload,
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()


# Các bước:
# 1. Xác định `device_id` từ config hoặc `policy_enforcer`, gọi GET `/policy/{device_id}` qua `call_with_auto_refresh`.
# 2. Chuyển `version`, `content`, `signature`, `policy_id` cho `policy_enforcer.apply_new_policy` và trả về kết quả.
def fetch_and_apply_latest_policy(
    server_base_url: str,
    policy_enforcer: PolicyEnforcer,
    verify_cert_path: str | None = None,
    pinned_cert_path: str | None = None,
    session: requests.Session | None = None,
) -> bool:
    """Tải GET /policy/{device_id}, xác thực chữ ký Ed25519 và áp dụng policy mới ngay.

    Ví dụ Input: server_base_url="https://127.0.0.1:8443", policy_enforcer=enforcer
    Ví dụ Output: True (tải và xác thực thành công) hoặc False
    """
    cfg = load_config()
    device_id = cfg.get("device_id") or policy_enforcer.device_id
    if not device_id:
        raise ValueError("Thiết bị chưa được enroll (thiếu device_id)")

    url = f"{server_base_url.rstrip('/')}/policy/{device_id}"
    resp = call_with_auto_refresh(
        "get",
        url,
        server_base_url,
        verify_cert_path=verify_cert_path,
        pinned_cert_path=pinned_cert_path,
        session=session,
        timeout=10,
    )
    resp.raise_for_status()
    payload = resp.json()
    bound_signature = payload.get("bound_signature")
    if not bound_signature:
        # Không được lùi về chữ ký chỉ phủ content: kẻ chen giữa chỉ cần xóa trường này là phát
        # lại được chính sách cũ.
        logger.error(
            "TỪ CHỐI policy version=%s: server không gửi bound_signature (cần cập nhật server)",
            payload.get("version"),
        )
        return False
    return policy_enforcer.apply_new_policy(
        version=payload["version"],
        content=payload["content"],
        signature=bound_signature,
        policy_id=payload.get("policy_id", ""),
    )


class HeartbeatWorker(threading.Thread):
    """Worker gửi heartbeat định kỳ mỗi 5s với exponential backoff + jitter khi lỗi."""

    # Các bước:
    # 1. Khởi tạo `threading.Thread` ở chế độ daemon.
    # 2. Lưu các tham số kết nối, callback cập nhật policy/lệnh/thu hồi và biến theo dõi RTT/lỗi.
    def __init__(
        self,
        server_base_url: str,
        state_provider: Callable[[], dict],
        interval_sec: float = 5.0,
        max_backoff_sec: float = 300.0,
        verify_cert_path: str | None = None,
        pinned_cert_path: str | None = None,
        session: requests.Session | None = None,
        policy_enforcer: PolicyEnforcer | None = None,
        on_policy_updated: Callable[[dict | None], None] | None = None,
        offline_tracker=None,
        on_command: Callable[[dict], None] | None = None,
        on_device_revoked: Callable[[], None] | None = None,
        on_security_flags_sent: Callable[[list[str]], None] | None = None,
    ):
        """Khởi tạo worker gửi heartbeat định kỳ kèm xử lý cập nhật policy và lệnh chờ.

        Ví dụ Input: server_base_url="https://127.0.0.1:8443", state_provider=get_state_fn
        Ví dụ Output: None
        """
        super().__init__(daemon=True, name="OGK-HeartbeatWorker")
        self.server_base_url = server_base_url
        self.state_provider = state_provider
        self.interval_sec = interval_sec
        self.max_backoff_sec = max_backoff_sec
        self.verify_cert_path = verify_cert_path
        self.pinned_cert_path = pinned_cert_path
        self.session = session
        self.policy_enforcer = policy_enforcer
        self.on_policy_updated = on_policy_updated
        self.offline_tracker = offline_tracker
        self.on_command = on_command
        self.on_device_revoked = on_device_revoked
        self.on_security_flags_sent = on_security_flags_sent
        self.stop_event = threading.Event()
        self.last_rtt_ms: float | None = None
        self.consecutive_failures = 0
        self._owned_session: requests.Session | None = None
        self._owned_session_fp: str | None = None

    def _worker_session(self) -> requests.Session:
        """Tái sử dụng một requests.Session (TLS keep-alive) cho các lần heartbeat định kỳ."""
        if self.session is not None:
            return self.session
        expected_fp = None if self.pinned_cert_path else load_config().get("pinned_cert_sha256")
        if self._owned_session is None or expected_fp != self._owned_session_fp:
            if self._owned_session is not None:
                self._owned_session.close()
            self._owned_session = build_pinned_session(
                pinned_cert_path=self.pinned_cert_path,
                ca_cert_path=self.verify_cert_path,
                expected_fingerprint=expected_fp,
            )
            self._owned_session_fp = expected_fp
        return self._owned_session

    # Các bước:
    # 1. Lấy trạng thái từ `state_provider`, gửi heartbeat và cập nhật RTT, bộ đếm lỗi, `offline_tracker`.
    # 2. Nếu phiên bản policy trên Server khác cục bộ, tải và áp dụng policy mới rồi gọi `on_policy_updated`.
    # 3. Thực thi từng lệnh trong `pending_commands` qua `on_command`; xử lý HTTP 404/410/revoked hoặc lỗi mạng.
    def tick_once(self) -> dict | None:
        """Thực hiện một lần gửi heartbeat, đồng bộ policy mới nếu lệch version và chạy lệnh chờ.

        Ví dụ Output: {"server_policy_version": 5, "pending_commands": []} (hoặc None nếu lỗi)
        """
        state = self.state_provider()
        offline_since = state.get("offline_since_iso")
        if offline_since is None and self.offline_tracker is not None:
            offline_since = self.offline_tracker.get_offline_since_iso()
        offline_used = state.get("offline_used_sec")
        if offline_since and offline_used is None and self.offline_tracker is not None:
            offline_used = self.offline_tracker.get_offline_used_sec()
        started = time.perf_counter()
        active_session = self._worker_session()
        try:
            data = send_heartbeat(
                self.server_base_url,
                policy_version=state.get("policy_version", 0),
                quota_used_min=state.get("quota_used_min", 0),
                is_locked=state.get("is_locked", False),
                offline_since_iso=offline_since,
                verify_cert_path=self.verify_cert_path,
                pinned_cert_path=self.pinned_cert_path,
                session=active_session,
                security_flags=state.get("security_flags") or None,
                offline_used_sec=offline_used if offline_since else None,
            )
            self.last_rtt_ms = (time.perf_counter() - started) * 1000.0
            self.consecutive_failures = 0
            if self.offline_tracker is not None:
                self.offline_tracker.record_success()
            sent_flags = list(state.get("security_flags") or [])
            if sent_flags and self.on_security_flags_sent is not None:
                try:
                    self.on_security_flags_sent(sent_flags)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("Xử lý cờ an ninh đã gửi lỗi: %s", exc)

            if self.policy_enforcer is not None:
                server_ver = data.get("server_policy_version", 0)
                needs_sync = bool(data.get("policy_update_available")) or (
                    server_ver != self.policy_enforcer.get_current_version()
                )
                if needs_sync and server_ver > 0:
                    applied = fetch_and_apply_latest_policy(
                        self.server_base_url,
                        self.policy_enforcer,
                        verify_cert_path=self.verify_cert_path,
                        pinned_cert_path=self.pinned_cert_path,
                        session=active_session,
                    )
                    if applied and self.on_policy_updated is not None:
                        self.on_policy_updated(self.policy_enforcer.get_content())

            if self.on_command is not None:
                for cmd in data.get("pending_commands") or []:
                    try:
                        self.on_command(cmd)
                    except Exception as exc:
                        logger.warning("Lỗi xử lý pending_command %s: %s", cmd, exc)

            return data
        except requests.HTTPError as exc:
            resp = getattr(exc, "response", None)
            resp_headers = getattr(resp, "headers", None) or {} if resp is not None else {}
            if resp is not None and (
                resp.status_code in (404, 410)
                or resp_headers.get("X-Device-Revoked") == "1"
            ):
                logger.warning(
                    "Thiết bị đã bị xóa/thu hồi trên Server (HTTP %s). Dừng theo dõi.",
                    resp.status_code,
                )
                self.stop()
                if self.on_device_revoked is not None:
                    try:
                        self.on_device_revoked()
                    except Exception as cb_exc:
                        logger.error("Lỗi xử lý thu hồi thiết bị: %s", cb_exc)
                return None
            self.consecutive_failures += 1
            if self.offline_tracker is not None:
                self.offline_tracker.record_failure()
            logger.warning("Heartbeat lỗi (lần %s): %s", self.consecutive_failures, exc)
            return None
        except Exception as exc:
            self.consecutive_failures += 1
            if self.offline_tracker is not None:
                self.offline_tracker.record_failure()
            logger.warning("Heartbeat lỗi (lần %s): %s", self.consecutive_failures, exc)
            return None

    # Các bước:
    # 1. Nếu `consecutive_failures == 0`, trả về `self.interval_sec`.
    # 2. Ngược lại tính thời gian chờ bằng `compute_backoff_with_jitter` (base 5s, tối đa `max_backoff_sec`).
    def next_wait_seconds(self) -> float:
        """Tính thời gian ngủ trước lần heartbeat tiếp theo (chu kỳ chuẩn hoặc backoff+jitter).

        Ví dụ Output: 60.0 (khi bình thường) hoặc 11.2 (khi đang lỗi liên tiếp)
        """
        if self.consecutive_failures == 0:
            return self.interval_sec
        return compute_backoff_with_jitter(
            attempt=self.consecutive_failures,
            base_sec=5.0,
            max_sec=self.max_backoff_sec,
            jitter_ratio=0.2,
        )

    # Các bước:
    # 1. Lặp cho tới khi `stop_event` được bật: gọi `tick_once()` và ngủ theo `next_wait_seconds()`.
    def run(self) -> None:
        """Vòng lặp chính gửi heartbeat định kỳ cho tới khi nhận tín hiệu dừng."""
        while not self.stop_event.is_set():
            self.tick_once()
            self.stop_event.wait(timeout=self.next_wait_seconds())

    # Các bước:
    # 1. Bật `self.stop_event` để dừng vòng lặp `HeartbeatWorker`.
    def stop(self) -> None:
        """Báo hiệu dừng luồng HeartbeatWorker và đóng session nếu tự quản lý."""
        self.stop_event.set()
        if self._owned_session is not None:
            self._owned_session.close()
            self._owned_session = None


class EventSyncWorker(threading.Thread):
    """Đồng bộ lô 50 event kèm idempotency_key, backoff + jitter (tối đa 600s)."""

    # Các bước:
    # 1. Khởi tạo `threading.Thread` ở chế độ daemon.
    # 2. Lưu cấu hình URL, kích thước lô, giới hạn retry, TLS pinning và bộ đếm lỗi.
    def __init__(
        self,
        server_base_url: str,
        interval_sec: float = 30.0,
        batch_size: int = 50,
        max_retries: int = 10,
        max_backoff_sec: float = 600.0,
        verify_cert_path: str | None = None,
        pinned_cert_path: str | None = None,
        session: requests.Session | None = None,
        offline_tracker=None,
    ):
        """Khởi tạo worker đồng bộ hàng đợi sự kiện cục bộ theo từng lô lên Server.

        Ví dụ Input: server_base_url="https://127.0.0.1:8443", interval_sec=30.0, batch_size=50
        Ví dụ Output: None
        """
        super().__init__(daemon=True, name="OGK-EventSyncWorker")
        self.server_base_url = server_base_url
        self.interval_sec = interval_sec
        self.batch_size = batch_size
        self.max_retries = max_retries
        self.max_backoff_sec = max_backoff_sec
        self.verify_cert_path = verify_cert_path
        self.pinned_cert_path = pinned_cert_path
        self.session = session
        self.offline_tracker = offline_tracker
        self.stop_event = threading.Event()
        self.consecutive_failures = 0
        self._owned_session: requests.Session | None = None
        self._owned_session_fp: str | None = None

    def _worker_session(self) -> requests.Session:
        """Tái sử dụng một requests.Session (TLS keep-alive) cho các lần đồng bộ sự kiện."""
        if self.session is not None:
            return self.session
        expected_fp = None if self.pinned_cert_path else load_config().get("pinned_cert_sha256")
        if self._owned_session is None or expected_fp != self._owned_session_fp:
            if self._owned_session is not None:
                self._owned_session.close()
            self._owned_session = build_pinned_session(
                pinned_cert_path=self.pinned_cert_path,
                ca_cert_path=self.verify_cert_path,
                expected_fingerprint=expected_fp,
            )
            self._owned_session_fp = expected_fp
        return self._owned_session

    # Các bước:
    # 1. Lặp lấy từng lô sự kiện chờ đồng bộ (`get_pending_batch`) cho tới khi hết hoặc dừng.
    # 2. Gửi POST `/events/batch`; nếu bị từ chối vĩnh viễn 4xx thì chuyển sang `_sync_individually`, ngược lại đánh dấu `mark_synced`.
    # 3. Nếu lỗi mạng thì tăng retry và ghi nhận thất bại; nếu đồng bộ sạch thì gọi `_sync_app_names()`.
    def sync_once(self) -> int:
        """Đẩy lần lượt từng lô tối đa `batch_size` sự kiện chưa đồng bộ lên Server.

        Ví dụ Output: 50 (tổng số sự kiện đã đồng bộ thành công trong lượt chạy)
        """
        total_synced = 0
        url = f"{self.server_base_url.rstrip('/')}/events/batch"

        active_session = self._worker_session()
        while not self.stop_event.is_set():
            batch = get_pending_batch(limit=self.batch_size, max_retries=self.max_retries)
            if not batch:
                break

            keys = [item["idempotency_key"] for item in batch]
            try:
                resp = call_with_auto_refresh(
                    "post",
                    url,
                    self.server_base_url,
                    verify_cert_path=self.verify_cert_path,
                    pinned_cert_path=self.pinned_cert_path,
                    session=active_session,
                    json={"events": batch},
                    timeout=15,
                )
                if _is_permanent_rejection(resp):
                    # Server vẫn liên lạc được nhưng từ chối nội dung lô (vd 422): tách lẻ
                    # từng event để chỉ cách ly event lỗi, không làm mất cả lô hợp lệ.
                    total_synced += self._sync_individually(url, batch, session=active_session)
                    self.consecutive_failures = 0
                    if self.offline_tracker is not None:
                        self.offline_tracker.record_success()
                    continue
                resp.raise_for_status()
                mark_synced(keys)
                total_synced += len(keys)
                self.consecutive_failures = 0
                if self.offline_tracker is not None:
                    self.offline_tracker.record_success()
            except Exception as exc:
                self.consecutive_failures += 1
                increment_retry(keys)
                if self.offline_tracker is not None:
                    self.offline_tracker.record_failure()
                logger.warning("EventSync lỗi (lần %s): %s", self.consecutive_failures, exc)
                break

        if self.consecutive_failures == 0 and not self.stop_event.is_set():
            self._sync_app_names(session=active_session)
        return total_synced

    # Các bước:
    # 1. Lấy tối đa 100 tên ứng dụng chưa đồng bộ từ `get_pending_names`.
    # 2. Gửi POST `/events/app-names`; nếu cả lô bị 4xx vĩnh viễn thì tách gửi lẻ từng mục và đánh dấu đã đồng bộ.
    def _sync_app_names(self, session: requests.Session | None = None) -> int:
        """Gửi danh bạ tên app (đọc từ file .exe) lên Server; lỗi mạng chỉ thử lại lượt sau.

        Ví dụ Output: 2 (số cặp tên đã gửi xong)
        """
        sent = 0
        url = f"{self.server_base_url.rstrip('/')}/events/app-names"
        try:
            pending = get_pending_names(limit=100)
            if not pending:
                return 0
            options = {
                "verify_cert_path": self.verify_cert_path,
                "pinned_cert_path": self.pinned_cert_path,
                "session": session if session is not None else self.session,
                "timeout": 15,
            }
            resp = call_with_auto_refresh(
                "post", url, self.server_base_url, json={"names": pending}, **options
            )
            if _is_permanent_rejection(resp):
                # Chỉ một cặp tên xấu cũng làm cả lô bị 422: gửi lẻ để bỏ đúng cặp lỗi
                for item in pending:
                    one = call_with_auto_refresh(
                        "post", url, self.server_base_url, json={"names": [item]}, **options
                    )
                    if _is_permanent_rejection(one):
                        logger.warning("Server từ chối tên app %s, bỏ qua", item["process_name"])
                    else:
                        one.raise_for_status()
                        sent += 1
                    mark_names_synced([item["process_name"]])
                return sent
            resp.raise_for_status()
            mark_names_synced([item["process_name"] for item in pending])
            return len(pending)
        except Exception as exc:
            logger.debug("Đồng bộ tên app lỗi (sẽ thử lại): %s", exc)
            return sent

    # Các bước:
    # 1. Duyệt từng sự kiện trong `batch` và gửi POST đơn lẻ lên `/events/batch`.
    # 2. Nếu bị 4xx vĩnh viễn thì gọi `quarantine_events` để cách ly; ngược lại gọi `mark_synced`.
    def _sync_individually(
        self, url: str, batch: list[dict], session: requests.Session | None = None
    ) -> int:
        """Gửi lại từng event của lô bị từ chối; event bị 4xx vĩnh viễn sẽ bị cách ly.

        Ví dụ Input: batch=[event_hop_le, event_subject_la_url]
        Ví dụ Output: 1 (event hợp lệ đã đồng bộ, event lỗi bị cách ly khỏi hàng đợi)
        """
        synced = 0
        active_session = session if session is not None else self.session
        for item in batch:
            key = item["idempotency_key"]
            resp = call_with_auto_refresh(
                "post",
                url,
                self.server_base_url,
                verify_cert_path=self.verify_cert_path,
                pinned_cert_path=self.pinned_cert_path,
                session=active_session,
                json={"events": [item]},
                timeout=15,
            )
            if _is_permanent_rejection(resp):
                quarantine_events([key], max_retries=self.max_retries)
                logger.warning(
                    "Server từ chối event %s (type=%s, HTTP %s), đã cách ly",
                    key,
                    item.get("type"),
                    resp.status_code,
                )
                continue
            resp.raise_for_status()
            mark_synced([key])
            synced += 1
        return synced

    # Các bước:
    # 1. Nếu `consecutive_failures == 0`, trả về `self.interval_sec`.
    # 2. Ngược lại tính thời gian chờ bằng `compute_backoff_with_jitter` (base 10s, tối đa `max_backoff_sec`).
    def next_wait_seconds(self) -> float:
        """Tính thời gian chờ cho lần đồng bộ sự kiện kế tiếp (chu kỳ chuẩn hoặc backoff).

        Ví dụ Output: 30.0 (khi bình thường) hoặc 22.5 (khi gặp lỗi mạng)
        """
        if self.consecutive_failures == 0:
            return self.interval_sec
        return compute_backoff_with_jitter(
            attempt=self.consecutive_failures,
            base_sec=10.0,
            max_sec=self.max_backoff_sec,
            jitter_ratio=0.2,
        )

    # Các bước:
    # 1. Lặp cho tới khi `stop_event` được bật: gọi `sync_once()` và ngủ theo `next_wait_seconds()`.
    def run(self) -> None:
        """Vòng lặp nền đồng bộ sự kiện định kỳ cho tới khi gọi `stop()`."""
        while not self.stop_event.is_set():
            self.sync_once()
            self.stop_event.wait(timeout=self.next_wait_seconds())

    # Các bước:
    # 1. Bật `self.stop_event` để dừng vòng lặp `EventSyncWorker`.
    def stop(self) -> None:
        """Báo hiệu dừng luồng EventSyncWorker và đóng session nếu tự quản lý."""
        self.stop_event.set()
        if self._owned_session is not None:
            self._owned_session.close()
            self._owned_session = None
