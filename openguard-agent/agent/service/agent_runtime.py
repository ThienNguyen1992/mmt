"""Bộ điều phối vòng đời cốt lõi của OpenGuard Kids Agent trong Service hoặc console."""

import argparse
import threading
import time

from agent.core.config import load_config
from agent.core.event_queue import count_pending
from agent.core.local_store import (
    clear_all_local_data,
    get_state_int,
    init_schema,
    purge_synced_events,
)
from agent.core.logger import get_logger
from agent.core.policy_enforcer import PolicyEnforcer

logger = get_logger("agent_runtime")


class AgentRuntime:
    """Bộ điều phối vòng đời Agent chạy trong Windows Service OGKAgent hoặc console."""

    # Các bước:
    # 1. Nạp cấu hình cục bộ và lưu thông tin thiết bị, trẻ, URL server và đường dẫn chứng chỉ.
    # 2. Khởi tạo cờ dừng, trạng thái khóa, phút thưởng thêm và các biến telemetry từ Tray.
    # 3. Khởi tạo PolicyEnforcer, thành phần tùy chọn OfflineTracker/FailMode và danh sách worker.
    def __init__(self, start_network: bool = True, start_dns: bool | None = None):
        """Khởi tạo AgentRuntime, nạp cấu hình cục bộ và chuẩn bị các thành phần giám sát.

        Ví dụ Input: start_network=True, start_dns=False
        Ví dụ Output: AgentRuntime(start_network=True, start_dns=False, ...)
        """
        self.config = load_config()
        self.start_network = start_network
        self.start_dns = start_network if start_dns is None else start_dns
        self.start_watchdog = start_network
        self.device_id = self.config.get("device_id")
        self.child_id = self.config.get("child_id", "unknown")
        self.server_base_url = (
            f"https://{self.config.get('server_host', '127.0.0.1')}:"
            f"{self.config.get('server_port', 8443)}"
        )
        self.verify_cert_path = self.config.get("ca_cert_path", "./certs/ca.crt")
        self.pinned_cert_path = self.config.get("pinned_cert_path", "./certs/server.crt")

        self._stop_event = threading.Event()
        self._lock_flag = False
        self._lock_reason = ""
        self._extra_minutes_today = 0

        # Telemetry từ Tray UI (giải quyết Session 0 Isolation)
        self._user_idle_sec: float | None = None
        self._user_fg_process: str | None = None
        self._user_session_locked: bool | None = None
        self._user_telemetry_at: float | None = None
        # Tài khoản Windows đang đăng nhập có thuộc Administrators không (Tray báo, None = chưa rõ)
        self._user_is_admin: bool | None = None
        self._clock_tamper_detected: bool = False
        # Cờ sự cố một lần gửi kèm heartbeat (xóa sau khi Server nhận)
        self._tray_stopped_pending: bool = False
        self._tray_resumed_pending: bool = False
        self._unexpected_exit_pending: bool = False

        self.enforcer = PolicyEnforcer(device_id=self.device_id)
        self.offline_tracker = self._init_optional("agent.core.offline_tracker", "OfflineTracker")
        self.fail_mode = self._init_fail_mode()

        self.workers: list = []
        self.ipc_server = None
        self.screen_time = None
        self.reward_tasks = None
        self.app_controller_worker = None
        self.dns_proxy_worker = None
        self.tray_watchdog = None

    # Các bước:
    # 1. Import động module theo `module_name` và lấy thuộc tính `attr_name`.
    # 2. Gọi khởi tạo đối tượng và trả về; trả về None nếu ImportError.
    @staticmethod
    def _init_optional(module_name: str, attr_name: str):
        """Khởi tạo động một thành phần tùy chọn nếu module tồn tại, ngược lại trả về None.

        Ví dụ Input: module_name="agent.core.offline_tracker", attr_name="OfflineTracker"
        Ví dụ Output: OfflineTracker() (hoặc None nếu ImportError)
        """
        try:
            mod = __import__(module_name, fromlist=[attr_name])
            return getattr(mod, attr_name)()
        except ImportError:
            return None

    # Các bước:
    # 1. Kiểm tra nếu `offline_tracker` là None thì trả về None.
    # 2. Import FailModeEvaluator và khởi tạo với `self.offline_tracker` (trả về None nếu ImportError).
    def _init_fail_mode(self):
        """Khởi tạo bộ đánh giá FailMode khi đã có ``offline_tracker``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: FailModeEvaluator(...) (hoặc None)
        """
        if self.offline_tracker is None:
            return None
        try:
            from agent.core.fail_mode import FailModeEvaluator

            return FailModeEvaluator(self.offline_tracker)
        except ImportError:
            return None

    # Các bước:
    # 1. Khởi tạo schema SQLite cục bộ và siết quyền ACL cho thư mục Agent.
    # 2. Xoay vòng token IPC và khởi chạy IPCServer (bỏ qua nếu không có module).
    # 3. Nếu `start_network` và có `device_id` thì bật các worker mạng; luôn bật worker thực thi.
    # 4. Nếu `start_watchdog` thì bật TrayWatchdog và chạy dọn dẹp dữ liệu cũ.
    def start(self) -> None:
        """Khởi tạo DB, siết ACL, bật IPC Server và toàn bộ các worker mạng/thực thi.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        logger.info("=== OGK-Agent khởi động ===")
        init_schema()
        try:
            from agent.core.acl_hardening import harden_agent_directories

            harden_agent_directories()
        except Exception as exc:
            logger.warning("Không thể siết ACL (có thể đang chạy dev non-admin): %s", exc)

        try:
            from agent.core.ipc_server import IPCServer
            from agent.core.ipc_token import rotate_ipc_token

            rotate_ipc_token()
            self.ipc_server = IPCServer(runtime=self)
            self.ipc_server.start()
        except ImportError:
            pass

        if self.start_network and self.device_id:
            self._start_network_workers()
        self._start_enforcement_workers()
        if self.start_watchdog:
            from agent.core.tray_watchdog import TrayWatchdog

            self.tray_watchdog = TrayWatchdog(runtime=self)
            self.tray_watchdog.start()
        self._start_housekeeping()

    # Các bước:
    # 1. Import `refresh_access_token` từ `sync_client`.
    # 2. Gọi làm mới token với `server_base_url` cùng cấu hình xác thực/pinning chứng chỉ.
    def _refresh_token(self) -> str:
        """Làm mới access token với máy chủ thông qua ``sync_client``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: "eyJhbGciOi..."
        """
        from agent.core.sync_client import refresh_access_token

        return refresh_access_token(
            self.server_base_url,
            verify_cert_path=self.verify_cert_path,
            pinned_cert_path=self.pinned_cert_path,
        )

    # Các bước:
    # 1. Khởi tạo và chạy HeartbeatWorker kèm các callback cập nhật policy, lệnh và thu hồi thiết bị.
    # 2. Khởi tạo và chạy EventSyncWorker để đồng bộ sự kiện lên Server.
    # 3. Khởi tạo và chạy CommandListener (WSS) để nhận lệnh tức thời từ phụ huynh, thêm cả 3 vào `self.workers`.
    def _start_network_workers(self) -> None:
        """Khởi chạy các worker đồng bộ mạng: Heartbeat, EventSync và CommandListener WSS.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        from agent.core.command_listener import CommandListener
        from agent.core.sync_client import EventSyncWorker, HeartbeatWorker

        hb = HeartbeatWorker(
            self.server_base_url,
            state_provider=self.get_status_snapshot,
            interval_sec=self.config.get("heartbeat_interval_sec", 5),
            verify_cert_path=self.verify_cert_path,
            pinned_cert_path=self.pinned_cert_path,
            policy_enforcer=self.enforcer,
            offline_tracker=self.offline_tracker,
            on_policy_updated=self._on_policy_updated,
            on_command=self._handle_pending_command,
            on_device_revoked=self.handle_device_removed,
            on_security_flags_sent=self.clear_sent_security_flags,
        )
        hb.start()
        self.workers.append(hb)

        ev_sync = EventSyncWorker(
            self.server_base_url,
            verify_cert_path=self.verify_cert_path,
            pinned_cert_path=self.pinned_cert_path,
            offline_tracker=self.offline_tracker,
        )
        ev_sync.start()
        self.workers.append(ev_sync)

        from agent.core.reward_tasks import RewardTaskWorker

        self.reward_tasks = RewardTaskWorker(
            self.server_base_url,
            verify_cert_path=self.verify_cert_path,
            pinned_cert_path=self.pinned_cert_path,
        )
        self.reward_tasks.start()
        self.workers.append(self.reward_tasks)

        cmd = CommandListener(
            ws_url=(
                f"wss://{self.config.get('server_host', '127.0.0.1')}:"
                f"{self.config.get('server_port', 8443)}/commands/ws/{self.device_id}"
            ),
            token_provider=lambda: load_config().get("access_token", ""),
            refresh_token_fn=self._refresh_token,
            ca_cert_path=self.verify_cert_path,
            pinned_cert_path=self.pinned_cert_path,
            on_lock_now=lambda _cmd: self.lock_device("parent_emergency_lock"),
            on_unlock=lambda cmd: self.unlock_device(
                extra_minutes=int((cmd or {}).get("minutes", 0))
            ),
            on_add_minutes=lambda mins, _cmd: self.add_extra_minutes(mins),
            on_wipe_local_cache=lambda _cmd: self.wipe_local_data(),
            on_reward_tasks_changed=lambda _cmd: self.refresh_reward_tasks(),
        )
        cmd.start()
        self.workers.append(cmd)

    # Các bước:
    # 1. Nếu có `self.screen_time`, đặt lại bộ đếm thời gian sử dụng về 0.
    # 2. Nếu thiết bị đang bị khóa do `quota_exceeded` thì mở khóa ngay.
    def _on_policy_updated(self, _content: dict) -> None:
        """Áp dụng Policy mới mà GIỮ NGUYÊN thời gian trẻ đã dùng hôm nay.

        Số phút còn lại = hạn mức mới - thời gian đã dùng. Nếu máy đang khóa vì hết giờ và hạn
        mức mới còn dư thì mở khóa; nếu vẫn hết thì giữ khóa. Trước đây hàm này đưa bộ đếm về 0,
        nên mỗi lần phụ huynh lưu một luật bất kỳ trẻ lại có đủ giờ từ đầu.

        Ví dụ Input: _content={"quota_weekday_min": 120} khi trẻ đã dùng 95 phút
        Ví dụ Output: None (còn 25 phút; nếu đang khóa vì hết giờ thì được mở khóa)
        """
        if not self.screen_time:
            return
        if (
            self._lock_flag
            and self._lock_reason == "quota_exceeded"
            and self.screen_time.get_quota_remaining_sec() > 0
        ):
            self.unlock_device()

    # Các bước:
    # 1. Đọc loại lệnh `type` từ `cmd` và điều phối khóa, mở khóa, cộng phút hoặc xóa dữ liệu cục bộ.
    # 2. Với các lệnh thông báo (`notify`, `policy_updated`, `request_rejected`), đẩy thông báo qua `notifier`.
    def _handle_pending_command(self, cmd: dict) -> None:
        """Xử lý lệnh điều khiển từ xa nhận được qua heartbeat hoặc hàng đợi máy chủ.

        Ví dụ Input: cmd={"type": "add_minutes", "minutes": 15}
        Ví dụ Output: None
        """
        ctype = cmd.get("type")
        if ctype == "lock_now":
            self.lock_device("parent_emergency_lock")
        elif ctype == "unlock":
            self.unlock_device(extra_minutes=int(cmd.get("minutes", 0)))
        elif ctype == "add_minutes":
            self.add_extra_minutes(int(cmd.get("minutes", 15)))
        elif ctype == "wipe_local_cache":
            self.wipe_local_data()
        elif ctype in ("reward_task_new", "reward_task_cancelled"):
            self.refresh_reward_tasks()
        elif ctype in ("notify", "policy_updated", "request_rejected"):
            try:
                from agent.core.notifier import push_notification

                push_notification("parent_reply", {"message": cmd.get("message", "")})
            except ImportError:
                pass

    def refresh_reward_tasks(self) -> None:
        """Hỏi lại Server danh sách nhiệm vụ ngay (khi có lệnh nhiệm vụ mới/bị hủy)."""
        if self.reward_tasks is not None:
            self.reward_tasks.refresh_now()

    def get_reward_tasks(self) -> dict:
        """Danh sách nhiệm vụ cho Tray: {"items": [...], "online": bool}."""
        if self.reward_tasks is None:
            return {"items": [], "online": False}
        return self.reward_tasks.get_snapshot()

    def reward_task_action(
        self, task_id: str, action: str, child_note: str | None = None
    ) -> tuple[int, dict]:
        """Chuyển thao tác Làm/Từ chối/Hoàn thành/Bỏ qua của trẻ lên Server."""
        if self.reward_tasks is None:
            return 503, {"error": "Máy chưa kết nối máy chủ của bố mẹ"}
        return self.reward_tasks.act(task_id, action, child_note)

    # Các bước:
    # 1. Khởi tạo và chạy ScreenTimeCounter và AppControllerWorker, thêm vào `self.workers`.
    # 2. Nếu `self.start_dns` bật, khởi chạy DNSProxyWorker và ghi log cảnh báo nếu cổng 53 lỗi.
    def _start_enforcement_workers(self) -> None:
        """Khởi chạy các worker thực thi giám sát: ScreenTime, AppController và DNSProxyWorker.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        from agent.core.app_controller import AppControllerWorker
        from agent.core.dns_proxy.worker import DNSProxyWorker
        from agent.core.screen_time import ScreenTimeCounter

        self.screen_time = ScreenTimeCounter(runtime=self)
        self.screen_time.start()
        self.workers.append(self.screen_time)

        self.app_controller_worker = AppControllerWorker(runtime=self)
        self.app_controller_worker.start()
        self.workers.append(self.app_controller_worker)

        if self.start_dns:
            try:
                dns_worker = DNSProxyWorker(runtime=self)
                dns_worker.start()
                self.dns_proxy_worker = dns_worker
                self.workers.append(dns_worker)
            except Exception as exc:
                logger.warning(
                    "Không thể bật DNSProxyWorker (có thể đang chạy dev non-admin/port 53 bận): %s",
                    exc,
                )
                self.dns_proxy_worker = None

    # Các bước:
    # 1. Gọi `purge_synced_events(older_than_days=7)` để xóa sự kiện đã đồng bộ quá 7 ngày.
    # 2. Ghi log cảnh báo nếu quá trình dọn dẹp gặp ngoại lệ.
    def _start_housekeeping(self) -> None:
        """Dọn dẹp các sự kiện đã đồng bộ quá 7 ngày khỏi cơ sở dữ liệu cục bộ.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        try:
            purge_synced_events(older_than_days=7)
        except Exception as exc:
            logger.warning("Housekeeping purge_synced_events lỗi: %s", exc)

    # Các bước:
    # 1. Duyệt qua ScreenTimeCounter, AppControllerWorker và DNSProxyWorker.
    # 2. Gọi `stop()` trên từng worker đang tồn tại và ghi log cảnh báo nếu có lỗi.
    def stop_enforcement_only(self) -> None:
        """Dùng cho TrayWatchdog (NT1/F5): dừng giám sát nếu Tray tắt, giữ IPC để log/restart.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        for w in (self.screen_time, self.app_controller_worker, self.dns_proxy_worker):
            if w:
                try:
                    w.stop()
                except Exception as exc:
                    logger.warning("Lỗi dừng worker %s: %s", type(w).__name__, exc)

    # Các bước:
    # 1. Đặt cờ `_stop_event` và dừng các worker thực thi thông qua `stop_enforcement_only()`.
    # 2. Lần lượt gọi `stop()` trên toàn bộ `self.workers`, `tray_watchdog` và `ipc_server`.
    def stop(self) -> None:
        """Dừng toàn bộ worker, watchdog và IPC server của AgentRuntime.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        self._stop_event.set()
        self.stop_enforcement_only()
        extra = ([self.tray_watchdog] if self.tray_watchdog else []) + (
            [self.ipc_server] if self.ipc_server else []
        )
        for w in self.workers + extra:
            if w:
                try:
                    w.stop()
                except Exception as exc:
                    logger.warning("Lỗi dừng %s: %s", type(w).__name__, exc)

    # Các bước:
    # 1. Chờ `self._stop_event` được kích hoạt trong tối đa `timeout` giây và trả về kết quả bool.
    def wait(self, timeout: float | None = None) -> bool:
        """Chờ sự kiện dừng của runtime trong khoảng ``timeout`` giây.

        Ví dụ Input: timeout=1.0
        Ví dụ Output: False (hoặc True nếu đã nhận tín hiệu dừng)
        """
        return self._stop_event.wait(timeout=timeout)

    # Các bước:
    # 1. Cập nhật thời gian rảnh, tiến trình foreground, trạng thái khóa phiên và quyền admin từ Tray.
    # 2. Ghi nhận mốc thời gian monotonic `self._user_telemetry_at` để đánh giá độ mới dữ liệu.
    def update_tray_telemetry(
        self,
        idle_sec: float | None,
        fg_process: str | None,
        session_locked: bool | None,
        user_is_admin: bool | None = None,
    ) -> None:
        """Cập nhật trạng thái rảnh, tiến trình đang mở và trạng thái khóa từ Tray User Session.

        Ví dụ Input: idle_sec=12.5, fg_process="chrome.exe", session_locked=False
        Ví dụ Output: None
        """
        self._user_idle_sec = idle_sec
        self._user_fg_process = fg_process
        self._user_session_locked = session_locked
        self._user_is_admin = user_is_admin if isinstance(user_is_admin, bool) else None
        self._user_telemetry_at = time.monotonic()

    # Các bước:
    # 1. Kiểm tra telemetry từ Tray có còn mới trong ngưỡng `TRAY_TELEMETRY_MAX_AGE_SEC` không.
    # 2. Nếu còn mới và `_user_is_admin` là True, thêm `FLAG_CHILD_ACCOUNT_IS_ADMIN` vào danh sách cờ trả về.
    def on_tray_lost(self) -> None:
        """Tray bị tắt giữa phiên đăng nhập (vd: End task): báo phụ huynh ở heartbeat tới."""
        self._tray_resumed_pending = False
        self._tray_stopped_pending = True

    def on_tray_resumed(self) -> None:
        """Tray đã chạy lại sau sự cố: Server ghi "đã mở lại lúc ..." lên thẻ cảnh báo."""
        self._tray_resumed_pending = True

    def mark_unexpected_exit(self) -> None:
        """Lần chạy trước của Service không tắt đúng cách (bị End task/kill hoặc lỗi)."""
        self._unexpected_exit_pending = True

    def resume_enforcement(self) -> None:
        """Bật lại đếm giờ, chặn ứng dụng, lọc DNS sau khi Tray chạy lại.

        Trước đây watchdog chỉ dừng mà không bật lại, nên trẻ End task Tray là máy hết bị
        quản lý tới khi khởi động lại dịch vụ.
        """
        if self._stop_event.is_set():
            return
        old = [w for w in (self.screen_time, self.app_controller_worker, self.dns_proxy_worker) if w]
        self.workers = [w for w in self.workers if w not in old]
        self.screen_time = None
        self.app_controller_worker = None
        self.dns_proxy_worker = None
        self._start_enforcement_workers()

    def mark_clock_tamper(self) -> None:
        """Đánh dấu đã phát hiện gian lận đồng hồ để gửi cờ an ninh trong heartbeat."""
        self._clock_tamper_detected = True

    def clear_sent_security_flags(self, sent: list[str]) -> None:
        """Cờ sự cố một lần (chỉnh đồng hồ) đã tới Server thì xóa để không báo lại mãi.

        Cờ tài khoản admin là tình trạng kéo dài nên giữ nguyên; Server tự tránh báo lặp.
        """
        if "clock_tamper_detected" in sent:
            self._clock_tamper_detected = False
        if "tray_stopped" in sent:
            self._tray_stopped_pending = False
        if "tray_resumed" in sent:
            self._tray_resumed_pending = False
        if "agent_unexpected_exit" in sent:
            self._unexpected_exit_pending = False

    def get_security_flags(self) -> list[str]:
        """Danh sách cờ an ninh gửi kèm heartbeat để Server cảnh báo phụ huynh.

        Chỉ dựa trên telemetry Tray còn mới (≤ 30 giây) để không báo theo phiên đã đăng xuất.

        Ví dụ Output: ["child_account_is_admin"]
        """
        from agent.core.account_check import FLAG_CHILD_ACCOUNT_IS_ADMIN
        from agent.core.screen_time import TRAY_TELEMETRY_MAX_AGE_SEC

        at = self._user_telemetry_at
        fresh = at is not None and time.monotonic() - at <= TRAY_TELEMETRY_MAX_AGE_SEC
        flags: list[str] = []
        if fresh and self._user_is_admin is True:
            flags.append(FLAG_CHILD_ACCOUNT_IS_ADMIN)
        if getattr(self, "_clock_tamper_detected", False):
            flags.append("clock_tamper_detected")
        if getattr(self, "_unexpected_exit_pending", False):
            flags.append("agent_unexpected_exit")
        # Thứ tự quan trọng: "bị tắt" trước "đã mở lại" khi cả hai cùng chờ gửi (mất mạng)
        if getattr(self, "_tray_stopped_pending", False):
            flags.append("tray_stopped")
        if getattr(self, "_tray_resumed_pending", False):
            flags.append("tray_resumed")
        return flags

    # Các bước:
    # 1. Bật `_lock_flag` và lưu lý do khóa `_lock_reason`.
    # 2. Đẩy thông báo `lock_screen` cho UI (nếu có `notifier`) và ghi log trạng thái khóa.
    def lock_device(self, reason: str) -> None:
        """Chuyển thiết bị sang trạng thái khóa và đẩy thông báo màn hình khóa cho trẻ.

        Ví dụ Input: reason="quota_exceeded"
        Ví dụ Output: None
        """
        self._lock_flag = True
        self._lock_reason = reason
        try:
            from agent.core.notifier import push_notification

            push_notification(
                "lock_screen",
                {"reason": reason, "message": f"Device temporarily locked ({reason})."},
            )
        except ImportError:
            pass
        logger.info("Thiết bị chuyển sang trạng thái LOCKED: %s", reason)

    # Các bước:
    # 1. Tắt `_lock_flag`, xóa `_lock_reason` và cộng dồn `extra_minutes` hợp lệ vào `_extra_minutes_today`.
    # 2. Nếu có `self.screen_time`, gọi `grant_unlock_window(mins)` và ghi log mở khóa.
    def unlock_device(self, extra_minutes: int = 0) -> None:
        """Mở khóa thiết bị theo lệnh phụ huynh và cấp thêm thời gian nới lỏng nếu có.

        Ví dụ Input: extra_minutes=15
        Ví dụ Output: None
        """
        self._lock_flag = False
        self._lock_reason = ""
        mins = max(0, int(extra_minutes))
        if mins > 0:
            self._extra_minutes_today += mins
        if self.screen_time:
            self.screen_time.grant_unlock_window(mins)
        logger.info("Thiết bị được MỞ KHÓA theo lệnh phụ huynh (extra_minutes=%s)", mins)

    # Các bước:
    # 1. Cộng thêm `minutes` vào `_extra_minutes_today` và tự mở khóa nếu đang bị khóa do `quota_exceeded`.
    # 2. Gửi thông báo `override_granted` tới giao diện người dùng qua `notifier`.
    def add_extra_minutes(self, minutes: int) -> None:
        """Cộng thêm số phút sử dụng trong ngày và tự mở khóa nếu đang bị khóa do hết giờ.

        Ví dụ Input: minutes=15
        Ví dụ Output: None
        """
        self._extra_minutes_today += int(minutes)
        if self._lock_flag and self._lock_reason == "quota_exceeded":
            self.unlock_device()
        try:
            from agent.core.notifier import push_notification

            push_notification(
                "override_granted",
                {"minutes": minutes, "message": f"Parent granted {minutes} extra minute(s)!"},
            )
        except ImportError:
            pass

    # Các bước:
    # 1. Xóa toàn bộ dữ liệu cục bộ bằng `clear_all_local_data()`.
    # 2. Nếu có `self.screen_time`, gọi `reset_counters()` để đặt lại bộ đếm.
    def wipe_local_data(self) -> None:
        """Xóa sạch dữ liệu cục bộ và đặt lại bộ đếm thời gian sử dụng.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        clear_all_local_data()
        if self.screen_time:
            self.screen_time.reset_counters()

    # Các bước:
    # 1. Kiểm tra cờ `_device_removed` để tránh chạy lặp lại; nếu chưa thì đánh dấu và ghi log cảnh báo.
    # 2. Mở khóa thiết bị (nếu đang khóa), dừng runtime và xóa sạch dữ liệu cục bộ.
    # 3. Gọi `trigger_self_uninstall()` để gỡ bỏ dịch vụ và tệp cài đặt.
    def handle_device_removed(self) -> None:
        """Dừng toàn bộ thực thi, xóa dữ liệu cục bộ và tự gỡ cài đặt khi thiết bị bị xóa trên Dashboard.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        if getattr(self, "_device_removed", False):
            return
        self._device_removed = True
        logger.warning(
            "Thiết bị đã bị xóa khỏi Dashboard — mở khóa, dừng giám sát, xóa dữ liệu và tự gỡ cài đặt."
        )
        if self._lock_flag:
            self.unlock_device()
        self.stop()
        self.wipe_local_data()
        try:
            from agent.service.install_service import trigger_self_uninstall

            trigger_self_uninstall()
        except Exception as exc:
            logger.warning("Không thể kích hoạt tự gỡ cài đặt: %s", exc)

    # Các bước:
    # 1. Trả về giá trị hiện tại của `self._lock_flag`.
    def is_locked(self) -> bool:
        """Trả về True nếu thiết bị đang ở trạng thái khóa thực thi.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: False
        """
        return self._lock_flag

    # Các bước:
    # 1. Lấy nội dung chính sách hiện tại từ `self.enforcer.get_content()`.
    # 2. Nếu có `self.fail_mode`, đánh giá và trả về kết quả từ `fail_mode.evaluate(content)`, ngược lại trả về bản sao dict.
    def get_effective_policy(self) -> dict:
        """Lấy nội dung chính sách hiệu lực sau khi đánh giá điều kiện FailMode ngoại tuyến.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"daily_limit_minutes": 120, "fail_mode_active": False}
        """
        content = self.enforcer.get_content()
        if self.fail_mode is not None:
            return self.fail_mode.evaluate(content)
        return dict(content or {})

    # Các bước:
    # 1. Lấy chính sách hiệu lực, tính số phút còn lại và số ngày/trạng thái ngoại tuyến.
    # 2. Đọc bộ đếm sử dụng từ SQLite, số sự kiện chờ đồng bộ, cờ khóa và cờ an ninh rồi trả về dict snapshot.
    def get_status_snapshot(self) -> dict:
        """Tổng hợp ảnh chụp trạng thái thiết bị hiện tại cho Heartbeat và Tray IPC.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"device_id": "dev-1", "quota_used_min": 30, "is_locked": False, ...}
        """
        eff = self.get_effective_policy()
        remaining_min = (
            self.screen_time.get_quota_remaining_sec() / 60.0 if self.screen_time else 0.0
        )
        offline_days = (
            round(self.offline_tracker.get_offline_duration_days(), 2)
            if self.offline_tracker
            else 0.0
        )
        is_online = not self.offline_tracker.is_offline() if self.offline_tracker else True
        used_sec = get_state_int("quota_used_sec", 0)
        return {
            "device_id": self.device_id,
            "policy_version": self.enforcer.get_current_version(),
            "quota_used_min": used_sec // 60,
            "quota_used_sec": used_sec,
            "quota_remaining_min": round(remaining_min, 1),
            "quota_remaining_sec": int(round(remaining_min * 60.0)),
            "is_locked": self._lock_flag,
            "lock_reason": self._lock_reason,
            "pending_events": count_pending(),
            "online": is_online,
            "offline_days": offline_days,
            "fail_mode_active": eff.get("fail_mode_active", False),
            "fail_mode_reason": eff.get("reason", ""),
            "security_flags": self.get_security_flags(),
        }


# Các bước:
# 1. Phân tích tham số dòng lệnh (`--no-dns`) để quyết định bật/tắt DNSProxyWorker.
# 2. Khởi tạo và bật `AgentRuntime`, chờ tín hiệu dừng cho tới khi nhận Ctrl+C rồi gọi `rt.stop()`.
def main(argv: list[str] | None = None) -> None:
    """Chạy AgentRuntime trực tiếp trong console (hữu ích cho dev và demo Hyper-V VM).

    Ví dụ Input: argv=["--no-dns"]
    Ví dụ Output: None
    """
    parser = argparse.ArgumentParser(description="Chạy OpenGuard Kids AgentRuntime")
    parser.add_argument(
        "--no-dns",
        action="store_true",
        help="Không bật DNSProxyWorker (tránh đổi DNS máy thật khi dev)",
    )
    args = parser.parse_args(argv)

    rt = AgentRuntime(start_network=True, start_dns=not args.no_dns)
    rt.start()
    try:
        while not rt.wait(timeout=1.0):
            pass
    except KeyboardInterrupt:
        logger.info("Nhận Ctrl+C — đang dừng AgentRuntime...")
    finally:
        rt.stop()


if __name__ == "__main__":
    main()
