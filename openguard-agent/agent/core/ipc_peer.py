"""Xác minh tiến trình gọi IPC cục bộ: chỉ ``OGKAgentTray.exe`` đã cài mới được gửi telemetry.

Token IPC nằm trong ``IPC_DIR`` (Users chỉ đọc) vì Tray chạy bằng chính tài khoản của trẻ nên
trẻ cũng đọc được token. Nếu chỉ dựa vào token, một script của trẻ có thể POST ``idle_sec`` giả để
dừng bộ đếm giờ. Vì vậy Service còn xác minh TIẾN TRÌNH ở đầu kia kết nối loopback: tra bảng kết nối
TCP để biết PID sở hữu cổng nguồn, rồi so đường dẫn exe với ``OGKAgentTray.exe`` nằm cùng thư mục
với Service (thư mục cài đặt trong Program Files, tài khoản trẻ không ghi được nên không thể đặt
bản giả vào đó).

Chỉ bật khi chạy bản đóng gói (``sys.frozen``) hoặc khi đặt ``OGK_IPC_STRICT_PEER=1``; chạy từ mã
nguồn (python.exe) thì bỏ qua để việc phát triển và test không bị chặn.
"""

from __future__ import annotations

import os
import sys

import psutil

from agent.core.logger import get_logger

logger = get_logger("ipc_peer")

# Tên tệp exe hợp lệ của Tray (không phân biệt hoa thường).
TRAY_EXE_NAME = "ogkagenttray.exe"
STRICT_ENV_VAR = "OGK_IPC_STRICT_PEER"


def peer_check_enabled() -> bool:
    """Có bắt buộc xác minh tiến trình gọi IPC không (bản đóng gói hoặc bật bằng biến môi trường).

    Ví dụ Output: True (khi chạy OGKAgent.exe đã đóng gói)
    """
    env = os.environ.get(STRICT_ENV_VAR, "").strip().lower()
    if env in ("0", "false", "no"):
        return False
    return bool(getattr(sys, "frozen", False)) or env in ("1", "true", "yes")


def _norm(path: str) -> str:
    """Chuẩn hóa đường dẫn để so sánh (đường dẫn thật, không phân biệt hoa thường).

    Ví dụ Input: "C:/Program Files/OpenGuardKids/OGKAgentTray.exe"
    Ví dụ Output: "c:\\program files\\openguardkids\\ogkagenttray.exe"
    """
    return os.path.normcase(os.path.realpath(path))


def find_peer_pid(client_port: int, server_port: int) -> int | None:
    """Tìm PID của tiến trình đang giữ cổng nguồn ``client_port`` kết nối tới ``server_port``.

    Ví dụ Input: client_port=51234, server_port=17321
    Ví dụ Output: 4812 (hoặc None nếu không tìm thấy)
    """
    for conn in psutil.net_connections(kind="tcp"):
        if not conn.laddr or not conn.raddr or conn.pid is None:
            continue
        if conn.laddr.port == client_port and conn.raddr.port == server_port:
            return int(conn.pid)
    return None


def is_trusted_tray_exe(exe_path: str | None, service_exe: str | None = None) -> bool:
    """Đường dẫn exe có đúng là ``OGKAgentTray.exe`` nằm cùng thư mục với Service không.

    Ví dụ Input: exe_path="C:/Program Files/OpenGuardKids/OGKAgentTray.exe",
                 service_exe="C:/Program Files/OpenGuardKids/OGKAgent.exe"
    Ví dụ Output: True (còn bản sao ở thư mục khác, hoặc python.exe thì False)
    """
    if not exe_path:
        return False
    service_exe = service_exe or sys.executable
    peer = _norm(exe_path)
    if os.path.basename(peer) != TRAY_EXE_NAME:
        return False
    return os.path.dirname(peer) == os.path.dirname(_norm(service_exe))


def is_trusted_peer(client_port: int, server_port: int) -> bool:
    """Kết nối loopback này có đến từ Tray thật không (không xác minh được thì từ chối).

    Ví dụ Input: client_port=51234, server_port=17321
    Ví dụ Output: True nếu cổng nguồn thuộc OGKAgentTray.exe đã cài
    """
    try:
        pid = find_peer_pid(client_port, server_port)
        if pid is None:
            logger.warning("Không xác định được tiến trình gọi IPC (cổng %s)", client_port)
            return False
        exe = psutil.Process(pid).exe()
    except (psutil.Error, OSError) as exc:
        logger.warning("Không đọc được tiến trình gọi IPC: %s", exc)
        return False
    trusted = is_trusted_tray_exe(exe)
    if not trusted:
        logger.warning("Từ chối IPC từ tiến trình lạ: pid=%s exe=%s", pid, exe)
    return trusted
