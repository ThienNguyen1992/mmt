"""HTTP IPC server nội bộ tại localhost để giao tiếp an toàn giữa Service và Tray UI."""

import json
import math
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from agent.core.dns_proxy.domain_matcher import normalize_reported_domain
from agent.core.event_queue import enqueue_event
from agent.core.ipc_peer import is_trusted_peer, peer_check_enabled
from agent.core.local_store import get_connection
from agent.core.logger import get_logger
from agent.core.network_constants import IPC_PORT
from agent.core.notifier import pop_pending_notifications
from agent.shared_utils.tracking_domains import is_hidden_from_reports

logger = get_logger("ipc_server")
_last_tray_heartbeat = {"ts": 0.0}

# Số trang web tối đa trả về cho màn hình "Hôm nay em đã dùng gì?" (mỗi nhóm có hạn mức riêng).
TODAY_SITES_LIMIT = 50
# Số mục mỗi trang cho phần lịch sử trên trang minh bạch.
PAGE_SIZE = 10


# Đăng ký hàm SQL `ogk_hidden(subject)` cho kết nối SQLite hiện tại:
# 1. Trả 1 nếu tên miền là quảng cáo/theo dõi/CDN (không phải trang trẻ chủ động mở), ngược lại 0.
# 2. Dùng để ẩn cả những bản ghi đã lưu trước khi DNS Proxy có bộ lọc.
def _register_hidden_domain_fn(conn) -> None:
    """Thêm hàm `ogk_hidden` vào kết nối để lọc tên miền ngay trong câu SQL.

    Ví dụ: SELECT ogk_hidden('googleapis.com') -> 1; SELECT ogk_hidden('vnexpress.net') -> 0
    """
    conn.create_function(
        "ogk_hidden", 1, lambda subject: 1 if is_hidden_from_reports(subject) else 0
    )


# Các bước:
# 1. Lấy mốc thời gian hiện tại (hoặc `now`) theo múi giờ máy cục bộ.
# 2. Xác định mốc 00:00:00 đầu ngày và mốc đầu ngày kế tiếp (`+1 day`).
# 3. Đổi cả hai mốc sang UTC và định dạng `%Y-%m-%d %H:%M:%S` để trả về.
def _local_day_bounds_utc(now: datetime | None = None) -> tuple[str, str]:
    """Trả về [đầu ngày, cuối ngày) theo giờ máy, đổi sang UTC để so với cột `ts`.

    Sự kiện được lưu bằng UTC; "hôm nay" của trẻ phải tính theo đồng hồ máy của trẻ.

    Ví dụ Input: now=datetime(2026, 12, 14, 9, 0, tzinfo=+07:00)
    Ví dụ Output: ("2026-12-13 17:00:00", "2026-12-14 17:00:00")
    """
    local = (now or datetime.now()).astimezone()
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    fmt = "%Y-%m-%d %H:%M:%S"
    return (
        start.astimezone(timezone.utc).strftime(fmt),
        end.astimezone(timezone.utc).strftime(fmt),
    )


# Các bước:
# 1. Phân tích chuỗi thời gian ISO (thay `Z` bằng `+00:00`), gắn múi giờ UTC nếu thiếu và chuyển sang giờ máy.
# 2. Nếu lỗi phân tích kiểu hoặc giá trị thì trả về nguyên chuỗi ban đầu.
# 3. Định dạng chuỗi kết quả theo `HH:MM dd/mm/yyyy` hoặc `HH:MM` tùy `with_date`.
def _format_local_time(ts: str, with_date: bool = False) -> str:
    """Đổi mốc thời gian ISO (UTC) sang giờ máy, dạng "HH:MM" hoặc "HH:MM dd/mm/yyyy".

    Ví dụ Input: ts="2026-12-14T05:19:50+00:00", with_date=False
    Ví dụ Output: "12:19" (nếu máy ở UTC+7)
    """
    try:
        moment = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        moment = moment.astimezone()
    except (TypeError, ValueError):
        return str(ts)
    return moment.strftime("%H:%M %d/%m/%Y" if with_date else "%H:%M")


# Các bước:
# 1. Đọc và trả về giá trị timestamp heartbeat mới nhất từ biến `_last_tray_heartbeat`.
def get_last_tray_heartbeat() -> float:
    """Trả về Unix timestamp lần cuối nhận được tín hiệu heartbeat từ Tray UI.

    Ví dụ Output: 1734012345.12 (hoặc 0.0 nếu chưa từng nhận heartbeat)
    """
    return _last_tray_heartbeat["ts"]


# Các bước:
# 1. Thử nạp `run_full_diagnostics` từ `agent.core.network_diag` và thực thi chẩn đoán mạng.
# 2. Nếu chưa có mô-đun (`ImportError`), trả về dict trạng thái chờ `pending_e10_network_diag`.
def handle_diagnostics_request() -> dict:
    """Chẩn đoán mạng qua IPC (ARP, Ping gateway/WAN, kiểm tra cổng TCP máy chủ).

    Ví dụ Output: {"status": "healthy", "gateway_ip": "192.168.1.1", ...}
    """
    try:
        from agent.core.network_diag import run_full_diagnostics

        return run_full_diagnostics()
    except ImportError:
        return {"status": "diagnostics_ready", "details": "pending_e10_network_diag"}


# Các bước:
# 1. Đọc cài đặt `safesearch_enforce` trong policy hiệu lực (mặc định bật).
# 2. Gọi `run_safesearch_check` để hỏi DNS của máy và so IP với IP SafeSearch.
def handle_safesearch_check_request(runtime: Any) -> dict:
    """Kiểm tra SafeSearch (Google, YouTube, Bing, DuckDuckGo) cho nút trên Tray của trẻ.

    Ví dụ Output: {"status": "pass", "enforced": True, "rows": [...]}
    """
    from agent.core.safesearch_check import run_safesearch_check

    enforced = True
    try:
        get_policy = getattr(runtime, "get_effective_policy", None)
        policy = get_policy() if callable(get_policy) else {}
        domain_rules = (policy or {}).get("domain_rules") or {}
        enforced = bool(domain_rules.get("safesearch_enforce", True))
    except Exception as exc:  # noqa: BLE001 - không để lỗi policy làm hỏng nút kiểm tra
        logger.debug("Không đọc được safesearch_enforce: %s", exc)
    return run_safesearch_check(enforced=enforced)


# Các bước:
# 1. Thử nạp `verify_ipc_token` từ `agent.core.ipc_token` và xác thực chuỗi `token`.
# 2. Nếu không nạp được mô-đun (`ImportError`) thì TỪ CHỐI (fail-closed), không bao giờ cho qua.
def _verify_token(token: str) -> bool:
    """Xác thực chuỗi X-IPC-Token nhận được từ Tray UI thông qua `ipc_token`.

    Ví dụ Input: token="abc123..."
    Ví dụ Output: True (hợp lệ) hoặc False (kể cả khi không nạp được mô-đun kiểm tra token)
    """
    try:
        from agent.core.ipc_token import verify_ipc_token

        return verify_ipc_token(token)
    except ImportError:
        logger.error("Không nạp được ipc_token: từ chối mọi yêu cầu IPC (fail-closed)")
        return False


# Giới hạn hợp lý cho telemetry do Tray báo (giây): chặn giá trị phi lý như 1e18 hoặc NaN.
MAX_TELEMETRY_IDLE_SEC = 7 * 24 * 3600
MAX_PROCESS_NAME_LEN = 260


# Các bước:
# 1. `idle_sec`: chỉ nhận số hữu hạn (không phải bool) trong [0, 7 ngày], ngoài ra là None.
# 2. `foreground_process`: chỉ nhận tên tệp (không đường dẫn, không ký tự điều khiển) dài <= 260.
# 3. `session_locked`, `user_is_admin`: chỉ nhận đúng kiểu bool, ngoài ra là None.
def sanitize_tray_telemetry(body: dict) -> dict:
    """Làm sạch dữ liệu telemetry do Tray gửi để Service không tin giá trị sai kiểu/phi lý.

    Ví dụ Input: {"idle_sec": "9999", "foreground_process": "C:/x/game.exe", "session_locked": 1}
    Ví dụ Output: {"idle_sec": None, "fg_process": None, "session_locked": None, ...}
    """
    idle = body.get("idle_sec")
    if (
        isinstance(idle, bool)
        or not isinstance(idle, (int, float))
        or not math.isfinite(idle)
        or not 0 <= idle <= MAX_TELEMETRY_IDLE_SEC
    ):
        idle = None

    fg = body.get("foreground_process")
    if isinstance(fg, str):
        fg = fg.strip()
        if (
            not fg
            or len(fg) > MAX_PROCESS_NAME_LEN
            or any(ch in fg for ch in ("/", "\\", ":"))
            or any(ord(ch) < 32 for ch in fg)
        ):
            fg = None
    else:
        fg = None

    def _flag(value):
        return value if isinstance(value, bool) else None

    return {
        "idle_sec": float(idle) if idle is not None else None,
        "fg_process": fg,
        "session_locked": _flag(body.get("session_locked")),
        "user_is_admin": _flag(body.get("user_is_admin")),
    }


class IPCHandler(BaseHTTPRequestHandler):
    """Bộ xử lý HTTP request nội bộ phục vụ trạng thái, thông báo và báo lỗi từ Tray UI."""

    runtime = None  # được gắn trên class con bởi IPCServer

    # Các bước:
    # 1. Bỏ qua không ghi log HTTP mặc định để tránh lỗi stdout trong Windows Service.
    def log_message(self, format, *args):  # noqa: A002
        """Tắt ghi log HTTP mặc định ra stdout nhằm tránh lỗi trong Windows Service.

        Ví dụ Input: format="%s %s %s", args=("GET", "/status", "200")
        Ví dụ Output: None
        """
        # tránh ghi stdout trong Windows Service

    # Các bước:
    # 1. Tuần tự hóa `body` thành chuỗi JSON UTF-8.
    # 2. Gửi mã trạng thái HTTP `code`, header `Content-Type` và `Content-Length`.
    # 3. Ghi toàn bộ payload byte ra `self.wfile`.
    def _drain_small_body(self) -> None:
        """Đọc bỏ body nhỏ trên POST trước khi đóng kết nối lỗi để tránh TCP RST trên Windows."""
        if self.command != "POST":
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return
        if 0 < length <= 65536:
            self.rfile.read(length)

    def _send_json(self, code: int, body: dict) -> None:
        """Gửi phản hồi JSON UTF-8 kèm HTTP status code và header Content-Length.

        Ví dụ Input: code=200, body={"ok": True, "data": {}}
        Ví dụ Output: None
        """
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        if code >= 400:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(raw)

    # Các bước:
    # 1. Đọc token từ header `X-IPC-Token`; nếu thiếu và `allow_query_token=True` thì lấy từ query `?token=`.
    # 2. Gọi `_verify_token(token)`; nếu không hợp lệ thì trả HTTP 401 và `False`.
    # 3. Trả về `True` khi xác thực thành công.
    def _check_auth(self, allow_query_token: bool = False) -> bool:
        """Kiểm tra xác thực `X-IPC-Token` (hoặc `?token=` nếu cho phép); trả 401 nếu sai.

        Ví dụ Input: allow_query_token=True
        Ví dụ Output: True (được phép truy cập) hoặc False (đã trả lỗi 401)
        """
        token = self.headers.get("X-IPC-Token", "")
        if not token and allow_query_token:
            qs = parse_qs(urlparse(self.path).query)
            token = (qs.get("token") or [""])[0]
        if not _verify_token(token):
            self._drain_small_body()
            self._send_json(401, {"ok": False, "error": "IPC token không hợp lệ"})
            return False
        return True

    # Các bước:
    # 1. Phân tích đường dẫn URL; nếu là `/transparency` thì kiểm tra auth (cho phép query token) và trả trang HTML.
    # 2. Với các endpoint còn lại, kiểm tra auth qua header `X-IPC-Token`.
    # 3. Định tuyến tới `/status`, `/notifications`, `/today-usage`, `/diagnostics` hoặc trả 404 nếu không khớp.
    def do_GET(self) -> None:  # noqa: N802
        """Xử lý các endpoint GET: `/transparency`, `/status`, `/notifications`, `/today-usage`,
        và `/diagnostics`.
        """
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/transparency":
            if not self._check_auth(allow_query_token=True):
                return
            self._serve_transparency_html()
            return
        if not self._check_auth():
            return

        if path == "/status":
            self._send_json(200, {"ok": True, "data": self.runtime.get_status_snapshot()})
        elif path == "/notifications":
            self._send_json(200, {"ok": True, "notifications": pop_pending_notifications()})
        elif path == "/today-usage":
            self._send_json(200, {"ok": True, "data": self._query_today_usage()})
        elif path == "/diagnostics":
            self._send_json(200, {"ok": True, "data": handle_diagnostics_request()})
        elif path == "/reward-tasks":
            get_tasks = getattr(self.runtime, "get_reward_tasks", None)
            data = get_tasks() if callable(get_tasks) else {"items": [], "online": False}
            self._send_json(200, {"ok": True, "data": data})
        elif path == "/safesearch-check":
            self._send_json(
                200, {"ok": True, "data": handle_safesearch_check_request(self.runtime)}
            )
        else:
            self._send_json(404, {"ok": False, "error": "Không tìm thấy endpoint IPC"})

    # Các bước:
    # 1. Kiểm tra xác thực IPC token, đọc `Content-Length` và parse JSON body (trả 400 nếu lỗi JSON).
    # 2. Nếu `/tray/heartbeat`: cập nhật timestamp heartbeat, telemetry trên runtime và trả về trạng thái khóa.
    # 3. Nếu `/request-extra-time`: kiểm tra số phút hợp lệ, đếm số lượt đã xin trong ngày theo giới hạn và ghi sự kiện `unlock_request`.
    # 4. Nếu `/report-wrong-block`: chuẩn hóa tên miền, ghi sự kiện `wrong_block:<domain>` hoặc trả 404 nếu sai endpoint.
    def do_POST(self) -> None:  # noqa: N802
        """Xử lý các endpoint POST: `/tray/heartbeat`, `/request-extra-time`,
        và `/report-wrong-block`.
        """
        if not self._check_auth():
            return
        # Token chỉ chứng minh "ai đó trên máy này đọc được tệp token" (trẻ cũng đọc được), nên
        # mọi thao tác ghi còn phải đến từ đúng OGKAgentTray.exe đã cài (chặn script giả telemetry).
        if peer_check_enabled() and not is_trusted_peer(
            self.client_address[1], self.server.server_address[1]
        ):
            self._send_json(403, {"ok": False, "error": "Tiến trình gọi IPC không được phép"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"ok": False, "error": "Content-Length không hợp lệ"})
            return
        if length < 0 or length > 65536:
            self._send_json(413, {"ok": False, "error": "Payload IPC quá lớn"})
            return
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            self._send_json(400, {"ok": False, "error": "JSON không hợp lệ"})
            return

        path = urlparse(self.path).path
        if path == "/tray/heartbeat":
            _last_tray_heartbeat["ts"] = time.time()
            self.runtime.update_tray_telemetry(**sanitize_tray_telemetry(body))
            self._send_json(
                200,
                {
                    "ok": True,
                    "should_lock": self.runtime.is_locked(),
                    "lock_reason": self.runtime._lock_reason,
                },
            )
        elif path == "/request-extra-time":
            from agent.shared_utils.request_limits import max_extra_time_requests_for_time

            try:
                minutes = min(max(int(body.get("minutes", 15)), 1), 240)
            except (TypeError, ValueError):
                self._send_json(400, {"ok": False, "error": "Số phút không hợp lệ"})
                return
            local_now = datetime.now().astimezone()
            max_allowed = max_extra_time_requests_for_time(local_now)
            start, end = _local_day_bounds_utc()
            with get_connection() as conn:
                used_today = int(
                    conn.execute(
                        "SELECT COUNT(*) AS n FROM pending_events "
                        "WHERE type='unlock_request' AND subject LIKE 'extra_time_%' "
                        "AND datetime(ts) >= ? AND datetime(ts) < ?",
                        (start, end),
                    ).fetchone()["n"]
                    or 0
                )
            if used_today >= max_allowed:
                msg = (
                    "Đã quá 23:45, không đủ 15 phút trong ngày để xin thêm giờ."
                    if max_allowed == 0
                    else f"Hôm nay em đã xin thêm giờ {used_today}/{max_allowed} lần rồi."
                )
                self._send_json(429, {"ok": False, "error": msg, "remaining": 0})
                return
            enqueue_event(
                "unlock_request",
                subject=f"extra_time_{minutes}min",
                device_id=self.runtime.device_id,
                child_id=self.runtime.child_id,
                ts=local_now.astimezone(timezone.utc).isoformat(),
            )
            self._send_json(
                200,
                {
                    "ok": True,
                    "submitted": True,
                    "used_today": used_today + 1,
                    "max_today": max_allowed,
                },
            )
        elif path == "/report-wrong-block":
            domain = normalize_reported_domain(body.get("subject"))
            if not domain:
                self._send_json(
                    400, {"ok": False, "error": "Tên miền không hợp lệ (ví dụ: hocmai.vn)"}
                )
                return
            enqueue_event(
                "unlock_request",
                subject=f"wrong_block:{domain}",
                device_id=self.runtime.device_id,
                child_id=self.runtime.child_id,
            )
            self._send_json(200, {"ok": True, "submitted": True})
        elif path == "/reward-tasks/action":
            task_id = body.get("task_id")
            action = body.get("action")
            note = body.get("child_note")
            if (
                not isinstance(task_id, str)
                or not 0 < len(task_id) <= 64
                or not all(ch.isalnum() or ch == "-" for ch in task_id)
                or action not in ("accept", "decline", "skip", "complete")
                or (note is not None and not isinstance(note, str))
            ):
                self._send_json(400, {"ok": False, "error": "Yêu cầu nhiệm vụ không hợp lệ"})
                return
            act = getattr(self.runtime, "reward_task_action", None)
            if not callable(act):
                self._send_json(503, {"ok": False, "error": "Chưa sẵn sàng"})
                return
            code, data = act(task_id, action, note)
            if code == 200:
                self._send_json(200, {"ok": True, "data": data})
            else:
                self._send_json(code, {"ok": False, "error": data.get("error", "Lỗi")})
        else:
            self._send_json(404, {"ok": False, "error": "Không tìm thấy endpoint IPC"})

    # Các bước:
    # 1. Mở kết nối SQLite và truy vấn `pending_events` trong ngày hôm nay theo 3 nhóm riêng biệt.
    # 2. Gộp bằng `UNION ALL` nhóm ứng dụng (top 30 theo thời lượng), tên miền (top 50 theo số lần) và mục bị chặn (top 30).
    # 3. Chuyển các dòng kết quả thành list dict và trả về dưới khóa `items`.
    def _query_today_usage(self) -> dict:
        """Truy vấn hoạt động trong ngày từ `pending_events`, mỗi nhóm có hạn mức RIÊNG.

        Trước đây một truy vấn chung ``LIMIT 10`` xếp theo số giây khiến tên miền (0 giây) và
        lượt chặn bị ứng dụng chen mất khi bé dùng từ 10 ứng dụng trở lên. Nay tách 3 nhóm:
        ứng dụng (theo thời lượng), trang web đã vào và mục bị chặn (theo số lần).

        Ví dụ Output: {"items": [{"type": "app_stop", "subject": "chrome.exe", "total_sec": 600}]}
        """
        today = "date(ts, 'localtime') = date('now', 'localtime')"
        select = "SELECT type, subject, SUM(duration_sec) AS total_sec, COUNT(*) AS cnt"
        with get_connection() as conn:
            _register_hidden_domain_fn(conn)
            rows = conn.execute(f"""
                SELECT * FROM (
                    {select} FROM pending_events
                    WHERE {today} AND type IN ('app_start', 'app_stop', 'app_usage')
                    GROUP BY type, subject ORDER BY total_sec DESC, cnt DESC LIMIT 30)
                UNION ALL
                SELECT * FROM (
                    {select} FROM pending_events
                    WHERE {today} AND type = 'domain_query' AND NOT ogk_hidden(subject)
                    GROUP BY type, subject ORDER BY cnt DESC LIMIT {TODAY_SITES_LIMIT})
                UNION ALL
                SELECT * FROM (
                    {select} FROM pending_events
                    WHERE {today} AND type IN ('blocked_app', 'blocked_domain')
                      AND NOT (type = 'blocked_domain' AND ogk_hidden(subject))
                    GROUP BY type, subject ORDER BY cnt DESC LIMIT 30)
                """).fetchall()
        return {"items": [dict(r) for r in rows]}

    # Các bước:
    # 1. Lấy khoảng thời gian `[start, end)` của ngày hôm nay theo giờ máy đổi sang UTC.
    # 2. Đếm tổng số tên miền `domain_query` duy nhất để tính tổng số trang và chuẩn hóa `page`.
    # 3. Truy vấn danh sách tên miền theo trang (sắp xếp theo lượt giảm dần), định dạng `last_label` và trả về dict phân trang.
    def _query_today_sites(self, page: int = 1) -> dict:
        """Đếm lượt vào từng trang web trong NGÀY HÔM NAY (giờ máy), có phân trang.

        Ví dụ Output: {"page": 1, "pages": 2, "total": 14,
                       "items": [{"name": "bing.com", "count": 20, "last": "2026-12-14T..."}]}
        """
        start, end = _local_day_bounds_utc()
        with get_connection() as conn:
            _register_hidden_domain_fn(conn)
            total = conn.execute(
                "SELECT COUNT(DISTINCT subject) AS n FROM pending_events "
                "WHERE type='domain_query' AND NOT ogk_hidden(subject) "
                "AND datetime(ts) >= ? AND datetime(ts) < ?",
                (start, end),
            ).fetchone()["n"]
            pages = max(1, math.ceil(int(total or 0) / PAGE_SIZE))
            page = min(max(1, int(page)), pages)
            rows = conn.execute(
                """
                SELECT subject, COUNT(*) AS cnt, MAX(ts) AS last_ts
                FROM pending_events
                WHERE type='domain_query' AND NOT ogk_hidden(subject)
                  AND datetime(ts) >= ? AND datetime(ts) < ?
                GROUP BY subject
                ORDER BY cnt DESC, datetime(last_ts) DESC, subject ASC
                LIMIT ? OFFSET ?
                """,
                (start, end, PAGE_SIZE, (page - 1) * PAGE_SIZE),
            ).fetchall()
        return {
            "page": page,
            "pages": pages,
            "total": int(total or 0),
            "items": [
                {
                    "name": r["subject"],
                    "count": int(r["cnt"]),
                    "last": r["last_ts"],
                    "last_label": _format_local_time(r["last_ts"], with_date=False),
                }
                for r in rows
            ],
        }

    # Các bước:
    # 1. Xây dựng điều kiện lọc `blocked_app`/`blocked_domain` cho toàn bộ lịch sử hoặc chỉ trong ngày hôm nay.
    # 2. Đếm tổng số bản ghi, tính số trang và truy vấn danh sách lượt chặn mới nhất theo `LIMIT`/`OFFSET`.
    # 3. Giải mã tên hiển thị ứng dụng (nếu là `blocked_app`), định dạng nhãn thời gian và trả về dict phân trang.
    def _query_today_blocked(self, page: int = 1, all_time: bool = False) -> dict:
        """Lấy từng lượt bị chặn, mới nhất trước, có phân trang.

        ``all_time=False`` chỉ lấy NGÀY HÔM NAY (giờ máy); ``all_time=True`` lấy toàn bộ lịch sử
        và ghi kèm ngày tháng ở nhãn.

        Ví dụ Output: {"page": 1, "pages": 2, "total": 16,
                       "items": [{"name": "dotabuff.com", "subject": "dotabuff.com",
                                  "label": "Trang web · 17:39"}]}
        """
        from agent.core.app_display import resolve_local_display_name

        visible = "NOT (type = 'blocked_domain' AND ogk_hidden(subject))"
        if all_time:
            where = f"type IN ('blocked_app', 'blocked_domain') AND {visible}"
            params: tuple = ()
        else:
            start, end = _local_day_bounds_utc()
            where = (
                f"type IN ('blocked_app', 'blocked_domain') AND {visible} "
                "AND datetime(ts) >= ? AND datetime(ts) < ?"
            )
            params = (start, end)
        with get_connection() as conn:
            _register_hidden_domain_fn(conn)
            total = conn.execute(
                f"SELECT COUNT(*) AS n FROM pending_events WHERE {where}", params
            ).fetchone()["n"]
            pages = max(1, math.ceil(int(total or 0) / PAGE_SIZE))
            page = min(max(1, int(page)), pages)
            rows = conn.execute(
                f"SELECT ts, type, subject FROM pending_events WHERE {where} "
                "ORDER BY datetime(ts) DESC, rowid DESC LIMIT ? OFFSET ?",
                (*params, PAGE_SIZE, (page - 1) * PAGE_SIZE),
            ).fetchall()
        items = []
        for r in rows:
            subject = str(r["subject"] or "")
            is_app = r["type"] == "blocked_app"
            items.append(
                {
                    "subject": subject,
                    "name": resolve_local_display_name(subject) if is_app else subject,
                    "label": f"{'Ứng dụng' if is_app else 'Trang web'} · "
                    f"{_format_local_time(r['ts'], with_date=all_time)}",
                }
            )
        return {"page": page, "pages": pages, "total": int(total or 0), "items": items}

    # Các bước:
    # 1. Lấy lịch sử policy của `device_id` từ SQLite và lọc các bản ghi có `content_json` hợp lệ.
    # 2. Tính phân trang và lấy lát cắt các bản ghi thuộc trang `page`.
    # 3. So sánh từng bản ghi với phiên bản liền trước qua `summarize_policy_change` và trả về danh sách thay đổi.
    def _query_policy_history(self, page: int = 1) -> dict:
        """Lấy lịch sử đổi luật của bố mẹ (toàn bộ thời gian), mới nhất trước, 10 mục/trang.

        Ví dụ Output: {"page": 1, "pages": 1, "total": 3,
                       "items": [{"when": "17:39 13/12/2026",
                                  "changes": [("⏰", "Ngày thường ...")]}]}
        """
        from agent.core.local_store import list_policy_history
        from agent.tray.kid_text import summarize_policy_change

        device_id = getattr(self.runtime, "device_id", "") or ""
        rows = list_policy_history(device_id) if device_id else []
        parsed: list[tuple[dict, dict]] = []
        for row in rows:
            try:
                content = json.loads(row["content_json"])
            except (TypeError, ValueError):
                continue
            if isinstance(content, dict):
                parsed.append((row, content))

        raw_total = len(parsed)
        summarized: list[dict] = []
        for idx, (row, content) in enumerate(parsed):
            old = parsed[idx + 1][1] if idx + 1 < raw_total else None
            changes = summarize_policy_change(old, content)
            if not changes:
                continue
            summarized.append(
                {
                    "when": _format_local_time(row["applied_at"], with_date=True),
                    "changes": changes,
                }
            )

        total = len(summarized)
        pages = max(1, math.ceil(total / PAGE_SIZE))
        page = min(max(1, int(page)), pages)
        start = (page - 1) * PAGE_SIZE
        items = summarized[start : start + PAGE_SIZE]
        return {"page": page, "pages": pages, "total": total, "items": items}

    # Các bước:
    # 1. Phân tích query string của URL để lấy số trang cho `sites_page`, `blocked_page`, `policy_page` và token xác thực.
    # 2. Truy vấn dữ liệu lịch sử trang web, mục bị chặn, lịch sử policy và dữ liệu sử dụng hôm nay.
    # 3. Kết xuất HTML bằng `render_today_page`, mã hóa UTF-8 và gửi phản hồi HTTP 200.
    def _serve_transparency_html(self) -> None:
        """Kết xuất trang "Hôm nay em đã dùng gì?" cho trẻ (tiếng Việt, có hình minh họa)."""
        from agent.tray.kid_text import render_today_page

        qs = parse_qs(urlparse(self.path).query)

        # Các bước:
        # 1. Đọc tham số trang `name` từ query string `qs` và ép về số nguyên >= 1 (mặc định 1 nếu lỗi).
        def page_of(name: str) -> int:
            try:
                return max(1, int((qs.get(name) or ["1"])[0]))
            except (TypeError, ValueError):
                return 1

        token = (qs.get("token") or [""])[0] or self.headers.get("X-IPC-Token", "")
        history = {
            "token": token,
            "sites": self._query_today_sites(page_of("sites_page")),
            "blocked": self._query_today_blocked(page_of("blocked_page"), all_time=True),
            "policy": self._query_policy_history(page_of("policy_page")),
        }
        page = render_today_page(
            self._query_today_usage()["items"],
            self.runtime.get_status_snapshot(),
            history=history,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)


class IPCServer:
    """Vỏ bọc ThreadingHTTPServer chạy IPC nội bộ trên 127.0.0.1."""

    # Các bước:
    # 1. Lưu tham chiếu `runtime` và tạo class con `BoundIPCHandler` gắn thuộc tính `runtime`.
    # 2. Khởi tạo `ThreadingHTTPServer` lắng nghe trên `127.0.0.1:port` và lưu cổng thực tế vào `self.port`.
    def __init__(self, runtime, port: int = IPC_PORT):
        """Khởi tạo HTTP server IPC gắn với `runtime` tại cổng loopback chỉ định.

        Ví dụ Input: runtime=agent_runtime, port=50555
        Ví dụ Output: None
        """
        self.runtime = runtime
        handler_cls = type("BoundIPCHandler", (IPCHandler,), {"runtime": runtime})
        self._httpd = ThreadingHTTPServer(("127.0.0.1", port), handler_cls)
        self.port = int(self._httpd.server_address[1])
        self._thread: threading.Thread | None = None

    # Các bước:
    # 1. Tạo và khởi chạy luồng daemon `IPCServer` gọi `self._httpd.serve_forever`.
    # 2. Ghi log thông báo địa chỉ lắng nghe `http://127.0.0.1:<port>`.
    def start(self) -> None:
        """Khởi động luồng daemon lắng nghe kết nối IPC HTTP."""
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            daemon=True,
            name="IPCServer",
        )
        self._thread.start()
        logger.info("IPC HTTP server lắng nghe tại http://127.0.0.1:%s", self.port)

    # Các bước:
    # 1. Gọi `self._httpd.shutdown()` để dừng vòng lặp phục vụ và `server_close()` để đóng socket.
    def stop(self) -> None:
        """Ngừng vòng lặp phục vụ và đóng socket của IPC HTTP server."""
        self._httpd.shutdown()
        self._httpd.server_close()
