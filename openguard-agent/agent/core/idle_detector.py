"""Phát hiện thời gian rảnh của người dùng Windows, hỗ trợ tràn bộ đếm 32-bit và Session 0."""

from __future__ import annotations

import ctypes
import sys

# Ngưỡng không có thao tác chuột/phím (giây) để coi là đang rảnh (5 phút = 300 giây)
IDLE_THRESHOLD_SEC = 300


class _LastInputInfo(ctypes.Structure):
    """Cấu trúc LASTINPUTINFO ánh xạ từ Win32 API GetLastInputInfo."""

    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwTime", ctypes.c_uint),
    ]


def compute_idle_seconds_32bit(now_tick32: int, last_input_tick32: int) -> float:
    """Tính số giây không tương tác và xử lý tràn số 32-bit của GetTickCount sau ~49.7 ngày.

    Ví dụ Input: now_tick32=1000, last_input_tick32=0xFFFFF000
    Ví dụ Output: 5.096
    """
    diff_ms = (int(now_tick32) - int(last_input_tick32)) & 0xFFFFFFFF
    return diff_ms / 1000.0


def get_os_idle_seconds() -> float:
    """Lấy số giây idle qua Win32 GetLastInputInfo; trả về 0.0 an toàn khi chạy trong Session 0.

    Ví dụ Output: 42.5 (hoặc 0.0 nếu ngoài Windows / trong Session 0)
    """
    if sys.platform != "win32":
        return 0.0
    from agent.core.session_lock_monitor import is_session_zero

    if is_session_zero():
        # Service không thấy chuột/phím của người dùng: GetLastInputInfo ở Session 0
        # luôn báo idle rất lâu, nên coi như đang dùng máy (fail-closed).
        return 0.0
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        lii = _LastInputInfo()
        lii.cbSize = ctypes.sizeof(_LastInputInfo)
        if not user32.GetLastInputInfo(ctypes.byref(lii)):
            return 0.0
        now_tick = int(kernel32.GetTickCount()) & 0xFFFFFFFF
        return compute_idle_seconds_32bit(now_tick, int(lii.dwTime))
    except Exception:
        return 0.0


class IdleDetector:
    """Phát hiện trạng thái không hoạt động, ưu tiên dữ liệu telemetry từ IPC rồi mới tới Win32."""

    def __init__(self, threshold_sec: int = IDLE_THRESHOLD_SEC) -> None:
        """Khởi tạo bộ phát hiện idle với ngưỡng thời gian quy định.

        Ví dụ Input: threshold_sec=30
        Ví dụ Output: None
        """
        self.threshold_sec = int(threshold_sec)

    def get_idle_seconds(self, override_idle_sec: float | None = None) -> float:
        """Trả về số giây người dùng không thao tác, ưu tiên giá trị truyền qua IPC Tray.

        Ví dụ Input: override_idle_sec=25.0
        Ví dụ Output: 25.0
        """
        if override_idle_sec is not None:
            return max(0.0, float(override_idle_sec))
        return get_os_idle_seconds()

    def is_idle(self, override_idle_sec: float | None = None) -> bool:
        """Kiểm tra người dùng có đang rảnh vượt quá hoặc bằng ngưỡng `threshold_sec` không.

        Ví dụ Input: override_idle_sec=20.0
        Ví dụ Output: False (vì 20.0 < 30)
        """
        return self.get_idle_seconds(override_idle_sec) >= self.threshold_sec
