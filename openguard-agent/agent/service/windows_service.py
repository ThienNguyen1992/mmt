"""Điểm khởi chạy Windows Service OGKAgent, giới hạn tự khởi động lại và chế độ console."""

import json
import os
import sys
import time
from typing import TYPE_CHECKING

from agent.core import config as agent_config
from agent.core.logger import get_logger
from agent.service.agent_runtime import AgentRuntime

logger = get_logger("windows_service")
# Số lần tối đa cho phép Windows SCM tự khởi động lại service khi bị kill bất thường.
MAX_AUTO_RESTARTS = 3
# Cửa sổ thời gian (giây, tương đương 24 giờ) để đặt lại bộ đếm tự khởi động lại.
RESTART_RESET_WINDOW_SEC = 86400
# Lần chạy trước không tắt đúng cách (bị End task/kill hoặc lỗi); đặt trong _record_service_start
_last_start_unclean = False

try:
    import servicemanager  # pyright: ignore[reportMissingModuleSource,reportMissingImports]
    import win32event  # pyright: ignore[reportMissingModuleSource,reportMissingImports]
    import win32service  # pyright: ignore[reportMissingModuleSource,reportMissingImports]
    import win32serviceutil  # pyright: ignore[reportMissingModuleSource,reportMissingImports]

    # Cờ cho biết thư viện pywin32 khả dụng để chạy Windows Service thực thụ.
    HAS_PYWIN32 = True
except ImportError:
    servicemanager = None  # type: ignore[assignment]
    win32event = None  # type: ignore[assignment]
    win32service = None  # type: ignore[assignment]
    win32serviceutil = None  # type: ignore[assignment]
    # Cờ đánh dấu pywin32 không khả dụng (ví dụ môi trường dev không cài pywin32).
    HAS_PYWIN32 = False


if TYPE_CHECKING:
    from win32serviceutil import (  # pyright: ignore[reportMissingModuleSource,reportMissingImports]
        ServiceFramework as _ServiceBase,
    )
else:
    _ServiceBase = win32serviceutil.ServiceFramework if win32serviceutil is not None else object


class OGKAgentService(_ServiceBase):
    """Lớp Windows Service chính thức điều khiển vòng đời AgentRuntime qua SCM."""

    _svc_name_ = "OGKAgent"
    _svc_display_name_ = "OpenGuard Kids Agent Service"
    _svc_description_ = "Dịch vụ đồng hành bảo vệ và quản lý thời gian sử dụng máy tính cho trẻ em."

    # Các bước:
    # 1. Gọi hàm khởi tạo lớp cha `ServiceFramework`.
    # 2. Tạo sự kiện Win32 `hWaitStop` (nếu có `win32event`) và đặt `self.runtime = None`.
    def __init__(self, args):
        """Khởi tạo thực thể Windows Service và tạo đối tượng sự kiện chờ dừng hWaitStop.

        Ví dụ Input: args=["OGKAgent"]
        Ví dụ Output: OGKAgentService(...)
        """
        super().__init__(args)
        # Sự kiện Win32 dùng để chờ lệnh dừng từ Service Control Manager.
        self.hWaitStop = (
            win32event.CreateEvent(None, 0, 0, None) if win32event is not None else None
        )
        self.runtime: AgentRuntime | None = None

    # Các bước:
    # 1. Báo trạng thái `SERVICE_STOP_PENDING` cho SCM, ghi nhận dừng sạch và thông báo ngắt kết nối lên Server.
    # 2. Dừng `self.runtime` (nếu có) và kích hoạt sự kiện `self.hWaitStop`.
    def SvcStop(self):  # noqa: N802
        """Xử lý tín hiệu dừng từ Windows Service Manager, báo Server và dừng AgentRuntime.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        if win32service is None or win32event is None:
            return
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        _mark_service_clean_stop()
        # Gửi thông báo đã tắt dịch vụ về máy chủ web để phụ huynh nắm trạng thái.
        _notify_server_disconnect(reason="service_manager_stop")
        if self.runtime is not None:
            self.runtime.stop()  # Dừng các worker nội bộ bên trong agent
        if self.hWaitStop is not None:
            win32event.SetEvent(self.hWaitStop)

    def SvcShutdown(self):  # noqa: N802
        """Windows đang tắt/khởi động lại máy: ghi "tắt đúng cách", không báo phụ huynh.

        Thiếu hàm này thì SCM không báo khi tắt máy, mỗi lần khởi động lại bị tính là bị kill:
        vừa báo nhầm, vừa có thể chạm giới hạn 3 lần tự bật lại trong ngày.
        """
        _mark_service_clean_stop()
        if self.runtime is not None:
            self.runtime.stop()
        if self.hWaitStop is not None and win32event is not None:
            win32event.SetEvent(self.hWaitStop)

    # Các bước:
    # 1. Kiểm tra giới hạn số lần tự khởi động lại bằng `_record_service_start()`; nếu vượt ngưỡng thì báo Server và thoát.
    # 2. Ghi EventLog, khởi tạo và chạy `AgentRuntime`, chờ sự kiện `hWaitStop` rồi đánh dấu tắt sạch và dừng runtime.
    def SvcDoRun(self):  # noqa: N802
        """Khởi chạy vòng đời chính của service sau khi kiểm tra ngưỡng tự khởi động lại.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        if servicemanager is None or win32event is None:
            return
        if not _record_service_start():
            logger.warning(
                "Đã đạt giới hạn %d lần tự khởi động lại — dừng service OGKAgent.",
                MAX_AUTO_RESTARTS,
            )
            _notify_server_disconnect(reason="max_restarts_exceeded")
            return
        servicemanager.LogMsg(
            servicemanager.EVENTLOG_INFORMATION_TYPE,
            servicemanager.PYS_SERVICE_STARTED,
            (self._svc_name_, ""),
        )
        self.runtime = AgentRuntime()
        if _last_start_unclean:
            # Lần trước bị End task/kill: báo phụ huynh qua heartbeat (tự gửi lại nếu mất mạng)
            logger.warning("Lần chạy trước của OGKAgent không tắt đúng cách — báo phụ huynh.")
            self.runtime.mark_unexpected_exit()
        self.runtime.start()
        if self.hWaitStop is not None:
            win32event.WaitForSingleObject(self.hWaitStop, win32event.INFINITE)
        _mark_service_clean_stop()
        self.runtime.stop()


# Các bước:
# 1. Ghép `agent_config.DATA_DIR` với tên tệp `service_recovery_state.json` và trả về đường dẫn.
def _recovery_state_path() -> str:
    """Trả về đường dẫn tệp JSON lưu bộ đếm số lần service khởi động lại bất thường.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: "C:\\ProgramData\\OpenGuardKids\\service_recovery_state.json"
    """
    return os.path.join(agent_config.DATA_DIR, "service_recovery_state.json")


# Các bước:
# 1. Đảm bảo thư mục dữ liệu tồn tại và đọc trạng thái từ `service_recovery_state.json` (nếu có).
# 2. Nếu lần trước còn `running` trong cửa sổ `RESTART_RESET_WINDOW_SEC`, tăng bộ đếm `unclean_restarts`.
# 3. Nếu vượt quá `MAX_AUTO_RESTARTS` thì ghi `running=False` và trả về False; ngược lại ghi `running=True` và trả về True.
def _record_service_start(now: float | None = None) -> bool:
    """Cho phép tối đa MAX_AUTO_RESTARTS lần tự bật lại sau khi bị kill; quá giới hạn thì dừng.

    Ví dụ Input: now=1797000000.0
    Ví dụ Output: True (nếu chưa vượt quá MAX_AUTO_RESTARTS)
    """
    global _last_start_unclean
    ts = time.time() if now is None else float(now)
    agent_config.ensure_app_data_dir()
    path = _recovery_state_path()
    state = {"running": False, "unclean_restarts": 0, "last_ts": ts}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                state = json.load(f)
        except Exception:
            pass

    _last_start_unclean = bool(state.get("running"))
    if state.get("running") and (ts - float(state.get("last_ts", ts))) <= RESTART_RESET_WINDOW_SEC:
        restarts = int(state.get("unclean_restarts", 0)) + 1
    else:
        restarts = 0

    if restarts > MAX_AUTO_RESTARTS:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"running": False, "unclean_restarts": 0, "last_ts": ts}, f)
        return False

    with open(path, "w", encoding="utf-8") as f:
        json.dump({"running": True, "unclean_restarts": restarts, "last_ts": ts}, f)
    return True


# Các bước:
# 1. Đảm bảo thư mục dữ liệu tồn tại qua `ensure_app_data_dir()`.
# 2. Ghi tệp `service_recovery_state.json` với `running=False` và `unclean_restarts=0`.
def _mark_service_clean_stop() -> None:
    """Ghi trạng thái tắt sạch vào ``service_recovery_state.json`` để đặt lại bộ đếm restart.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: None (ghi ``{"running": false, "unclean_restarts": 0, ...}``)
    """
    # Đảm bảo đã có thư mục dữ liệu DATA_DIR và IPC_DIR trước khi ghi tệp.
    agent_config.ensure_app_data_dir()
    with open(_recovery_state_path(), "w", encoding="utf-8") as f:
        json.dump({"running": False, "unclean_restarts": 0, "last_ts": time.time()}, f)


# Các bước:
# 1. Nạp cấu hình thiết bị; nếu chưa có `device_id` hoặc chưa `enrolled` thì trả về False.
# 2. Dựng URL Server, cấu hình chứng chỉ xác thực/pinning và gọi `send_disconnect_notice` với timeout 3s.
def _notify_server_disconnect(reason: str, detail: str | None = None) -> bool:
    """Thông báo nhanh cho Server khi Agent dừng hẳn (SvcStop hoặc quá số lần tự bật lại).

    Ví dụ Input: reason="service_manager_stop", detail=None
    Ví dụ Output: True (nếu gửi thành công lên Server)
    """
    try:
        cfg = agent_config.load_config()
        if not cfg.get("device_id") or not cfg.get("enrolled"):
            return False

        from agent.core.sync_client import send_disconnect_notice

        server_base_url = (
            f"https://{cfg.get('server_host', '127.0.0.1')}:" f"{cfg.get('server_port', 8443)}"
        )
        ca_path = cfg.get("ca_cert_path", "./certs/ca.crt")
        pinned_path = cfg.get("pinned_cert_path", "./certs/server.crt")
        verify_cert = ca_path if ca_path and os.path.exists(ca_path) else None
        pinned_cert = pinned_path if pinned_path and os.path.exists(pinned_path) else None

        send_disconnect_notice(
            server_base_url=server_base_url,
            reason=reason,
            detail=detail,
            verify_cert_path=verify_cert,
            pinned_cert_path=pinned_cert,
            timeout=3.0,
        )
        logger.info("Đã gửi cảnh báo ngắt kết nối (%s) lên Server.", reason)
        return True
    except Exception as exc:
        logger.warning("Không gửi được cảnh báo ngắt kết nối (%s): %s", reason, exc)
        return False


# Các bước:
# 1. Khởi tạo và bật `AgentRuntime()`.
# 2. Chờ tín hiệu dừng trong vòng lặp console cho tới khi nhấn Ctrl+C, sau đó gọi `runtime.stop()`.
def run_console() -> None:
    """Chạy AgentRuntime trực tiếp ở chế độ console tương tác cho đến khi nhấn Ctrl+C.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: None
    """
    runtime = AgentRuntime()
    runtime.start()
    logger.info("OGKAgent đang chạy ở chế độ console. Nhấn Ctrl+C để dừng.")
    try:
        while not runtime.wait(timeout=1.0):
            time.sleep(0.1)
    except KeyboardInterrupt:
        logger.info("Nhận tín hiệu Ctrl+C, đang dừng OGKAgent...")
    finally:
        runtime.stop()


# Các bước:
# 1. Import và gọi `harden_agent_directories()` để thiết lập quyền ACL bảo vệ thư mục Agent.
def _handle_setup_acl() -> None:
    """Thiết lập quyền truy cập ACL bảo vệ các thư mục dữ liệu của Agent.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: None
    """
    from agent.core.acl_hardening import harden_agent_directories

    harden_agent_directories()


# Các bước:
# 1. Import và gọi `install_and_start_service()` để cài đặt và khởi chạy Windows Service.
def _handle_install() -> None:
    """Cài đặt và khởi chạy Windows Service OGKAgent thông qua ``install_service``.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: None
    """
    from agent.service.install_service import install_and_start_service

    install_and_start_service()


# Các bước:
# 1. Import và gọi `uninstall_service()` để dừng và gỡ bỏ Windows Service.
def _handle_uninstall() -> None:
    """Dừng và gỡ cài đặt Windows Service OGKAgent khỏi hệ thống.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: None
    """
    from agent.service.install_service import uninstall_service

    uninstall_service()


# Các bước:
# 1. Phân tích các cờ `--code`, `--host`, `--port`, `--ca-cert`, `--pinned-cert`, `--device-name`, `--public-ca` từ `args`.
# 2. Gọi `run_enroll_mode(...)` và trả về mã thoát.
def _handle_enroll(args: list[str]) -> int:
    """Phân tích tham số dòng lệnh ``--enroll`` và thực hiện ghép nối thiết bị với Server.

    Ví dụ Input: args=["--enroll", "--code", "123456", "--host", "192.168.1.10"]
    Ví dụ Output: 0 (mã thoát thành công)
    """
    import argparse

    from agent.main import run_enroll_mode

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--code", default="")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--ca-cert", default="./certs/ca.crt")
    parser.add_argument("--pinned-cert", default="./certs/server.crt")
    parser.add_argument("--device-name", default=None)
    parser.add_argument("--public-ca", action="store_true")
    parsed, _ = parser.parse_known_args(args)
    return run_enroll_mode(
        code=parsed.code,
        host=parsed.host,
        port=parsed.port,
        ca_cert=parsed.ca_cert,
        pinned_cert=parsed.pinned_cert,
        device_name=parsed.device_name,
        public_ca=parsed.public_ca,
    )


# Các bước:
# 1. Đọc danh sách đối số và điều phối các chế độ `--enroll`, `--setup-acl`, `--install`, `--uninstall`, `console`.
# 2. Kiểm tra `pywin32`; nếu chạy không đối số thì khởi chạy ServiceCtrlDispatcher, ngược lại chuyển cho `HandleCommandLine`.
def main(argv: list[str] | None = None) -> int:
    """Điểm vào CLI/SCM của tiến trình OGKAgent (hỗ trợ install, enroll, console, service).

    Ví dụ Input: argv=["console"]
    Ví dụ Output: 0
    """
    args = list(sys.argv[1:] if argv is None else argv)

    if "--enroll" in args:
        return _handle_enroll(args)
    if "--setup-acl" in args:
        _handle_setup_acl()
        return 0
    if "--install" in args:
        _handle_install()
        return 0
    if "--uninstall" in args:
        _handle_uninstall()
        return 0
    if args == ["console"]:
        run_console()
        return 0

    if win32serviceutil is None or servicemanager is None:
        logger.error("pywin32 không khả dụng trên hệ điều hành này; dùng chế độ 'console'.")
        return 1

    if not args:
        servicemanager.Initialize()
        servicemanager.PrepareToHostSingle(OGKAgentService)
        servicemanager.StartServiceCtrlDispatcher()
        return 0

    win32serviceutil.HandleCommandLine(OGKAgentService, argv=[sys.argv[0], *args])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
