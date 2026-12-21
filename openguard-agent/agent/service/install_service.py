"""Trình cài đặt, cấu hình khôi phục SCM và gỡ bỏ Windows Service OGKAgent."""

import os
import subprocess
import sys

from agent.core.logger import get_logger

logger = get_logger("install_service")
# Tên định danh Windows Service của OpenGuard Kids Agent trong SCM.
SERVICE_NAME = "OGKAgent"
# Số lần thử xóa thư mục khi tự gỡ (mỗi lần cách ~2s, tổng ~30s chờ file exe nhả khóa)
SELF_UNINSTALL_RMDIR_RETRIES = 15


# Các bước:
# 1. Chạy lệnh `sc failure` cấu hình tự khởi động lại sau 10 giây (tối đa 3 lần, reset sau 86400s); ném RuntimeError nếu lỗi.
# 2. Chạy `sc failureflag <service_name> 1` và ghi log xác nhận hoàn tất.
def configure_recovery_actions(
    service_name: str = SERVICE_NAME,
    runner=subprocess.run,
) -> None:
    """Cấu hình SCM tự khởi động lại service (mỗi lần sau 10s) khi tiến trình bị kill.

    Ví dụ Input: service_name="OGKAgent", runner=subprocess.run
    Ví dụ Output: None (hoặc ném RuntimeError nếu lệnh ``sc failure`` thất bại)
    """
    cmd_failure = [
        "sc",
        "failure",
        service_name,
        "reset=",
        "86400",
        "actions=",
        "restart/10000/restart/10000/restart/10000",
    ]
    res = runner(cmd_failure, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"sc failure thất bại ({res.returncode}): {res.stderr or res.stdout}")

    cmd_flag = ["sc", "failureflag", service_name, "1"]
    flag_res = runner(cmd_flag, capture_output=True, text=True, check=False)
    if flag_res.returncode != 0:
        logger.warning("sc failureflag trả về %s: %s", flag_res.returncode, flag_res.stderr)

    logger.info("Đã cấu hình Service Recovery 10s (tối đa 3 lần) cho %s", service_name)


# Các bước:
# 1. Gọi `win32serviceutil.HandleCommandLine` để cài đặt `OGKAgentService` với chế độ khởi động `auto`.
# 2. Cấu hình chính sách khôi phục SCM qua `configure_recovery_actions` rồi khởi chạy service bằng lệnh `start`.
def install_and_start_service(service_name: str = SERVICE_NAME) -> None:
    """Cài đặt OGKAgent dưới tài khoản LocalSystem, gắn SCM recovery và khởi chạy ngay.

    Ví dụ Input: service_name="OGKAgent"
    Ví dụ Output: None
    """
    import win32serviceutil

    from agent.service.windows_service import OGKAgentService

    win32serviceutil.HandleCommandLine(
        OGKAgentService,
        argv=[sys.argv[0], "--startup", "auto", "install"],
    )
    configure_recovery_actions(service_name=service_name)
    win32serviceutil.HandleCommandLine(
        OGKAgentService,
        argv=[sys.argv[0], "start"],
    )


# Các bước:
# 1. Thử gửi lệnh `stop` tới `OGKAgentService` (ghi log nếu service không đang chạy).
# 2. Gọi `win32serviceutil.HandleCommandLine` với tham số `remove` để gỡ service.
def uninstall_service(service_name: str = SERVICE_NAME) -> None:
    """Dừng và gỡ cài đặt Windows Service OGKAgent bằng quyền Admin bình thường.

    Ví dụ Input: service_name="OGKAgent"
    Ví dụ Output: None
    """
    import win32serviceutil

    from agent.service.windows_service import OGKAgentService

    try:
        win32serviceutil.HandleCommandLine(
            OGKAgentService,
            argv=[sys.argv[0], "stop"],
        )
    except Exception as exc:
        logger.info("Service %s không đang chạy khi stop: %s", service_name, exc)

    win32serviceutil.HandleCommandLine(
        OGKAgentService,
        argv=[sys.argv[0], "remove"],
    )


# Các bước:
# 1. Kiểm tra hệ điều hành phải là Windows (`win32`) và thử kiểm tra `is_session_zero()`.
# 2. Nếu tiến trình đang đóng gói (`sys.frozen`), chạy `sc query` để xác nhận service đã đăng ký với SCM.
def is_installed_service(service_name: str = SERVICE_NAME) -> bool:
    """Kiểm tra tiến trình hiện tại có đang chạy dưới dạng Windows Service đã cài đặt hay không.

    Ví dụ Input: service_name="OGKAgent"
    Ví dụ Output: True (nếu chạy trong Session 0 hoặc từ OGKAgent.exe đã đăng ký SCM)
    """
    if sys.platform != "win32":
        return False
    try:
        from agent.core.session_lock_monitor import is_session_zero

        if is_session_zero():
            return True
    except Exception:
        pass
    if not getattr(sys, "frozen", False):
        return False
    try:
        res = subprocess.run(
            ["sc", "query", service_name],
            capture_output=True,
            timeout=5,
            check=False,
        )
        return res.returncode == 0
    except Exception:
        return False


# Các bước:
# 1. Kiểm tra `is_installed_service`; nếu không phải chế độ Windows Service thì bỏ qua và trả về False.
# 2. Tạo chuỗi lệnh `cmd.exe /c` tách rời (dừng Tray/Service, xóa service, xóa registry/task và thư mục cài đặt) rồi chạy bằng `spawner`.
def trigger_self_uninstall(service_name: str = SERVICE_NAME, spawner=subprocess.Popen) -> bool:
    """Khởi chạy tiến trình nền tách rời để gỡ bỏ OGKAgent Service, Tray UI và thư mục cài đặt.

    Chỉ thực thi khi đang chạy dưới dạng Windows Service đã cài đặt trên Windows.

    Ví dụ Input: service_name="OGKAgent"
    Ví dụ Output: True (nếu đã phát lệnh tự gỡ) hoặc False (nếu đang chạy dev/test)
    """
    if not is_installed_service(service_name):
        logger.info("Bỏ qua self-uninstall vì không chạy ở chế độ Windows Service đã cài đặt.")
        return False

    # Thử xóa lại nhiều lần: file .exe thường còn bị khóa vài giây sau khi kill tiến trình nên một
    # lần rmdir duy nhất sẽ thất bại âm thầm và để lại thư mục. Dữ liệu cục bộ (DB sự kiện, cấu
    # hình, log, IPC) cũng bị xóa để cài lại sạch như ban đầu.
    install_dir = "%ProgramFiles%\\OpenGuardKids"
    data_dir = "%ProgramData%\\OpenGuardKids"
    remove_dirs = (
        f'for /L %i in (1,1,{SELF_UNINSTALL_RMDIR_RETRIES}) do ('
        f'(if exist "{install_dir}" rmdir /S /Q "{install_dir}" >nul 2>&1) & '
        f'(if exist "{data_dir}" rmdir /S /Q "{data_dir}" >nul 2>&1) & '
        f'(if exist "{install_dir}" ping -n 3 127.0.0.1 >nul) & '
        f'(if exist "{data_dir}" ping -n 3 127.0.0.1 >nul))'
    )

    cmd_script = (
        "ping -n 3 127.0.0.1 >nul & "
        "taskkill /F /IM OGKAgentTray.exe >nul 2>&1 & "
        f"sc stop {service_name} >nul 2>&1 & "
        "ping -n 2 127.0.0.1 >nul & "
        f"sc delete {service_name} >nul 2>&1 & "
        'reg delete "HKLM\\Software\\Microsoft\\Windows\\CurrentVersion\\Run" '
        "/v OpenGuardKidsTray /f >nul 2>&1 & "
        'schtasks /Delete /TN "OpenGuardKids_Tray" /F >nul 2>&1 & '
        'schtasks /Delete /TN "OpenGuardKids_Runtime" /F >nul 2>&1 & '
        "taskkill /F /IM OGKAgent.exe >nul 2>&1 & "
        "ping -n 3 127.0.0.1 >nul & " + remove_dirs
    )
    creationflags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NO_WINDOW", 0
    )
    spawner(
        ["cmd.exe", "/c", cmd_script],
        cwd=os.environ.get("SystemRoot", "C:\\Windows"),  # không đứng trong thư mục sắp xóa
        creationflags=creationflags,
        close_fds=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
    )
    logger.info("Đã kích hoạt tiến trình tự gỡ cài đặt %s.", service_name)
    return True
