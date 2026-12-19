"""Tên hiển thị thân thiện cho app, tra cứu ngay trên máy của trẻ.

Khác với server (chỉ có tên .exe), agent/Tray chạy trên máy có file .exe thật nên đọc được
``FileDescription`` trong PE header cho những app chưa có trong bảng ``APP_DISPLAY_NAMES``.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Callable, Iterable

from agent.shared_utils.app_names import (
    APP_DISPLAY_NAMES,
    _read_windows_file_description,
    resolve_app_display_name,
)

# Thời gian (giây) nhớ rằng không tìm thấy tiến trình, tránh quét psutil liên tục
MISS_TTL_SEC = 60.0

_lock = threading.Lock()
_path_cache: dict[str, str] = {}
_miss_cache: dict[str, float] = {}


def _iter_running_processes() -> Iterable[tuple[str, str | None]]:
    """Liệt kê (tên tiến trình, đường dẫn exe) đang chạy; bỏ qua tiến trình không đọc được.

    Ví dụ Output: [("solitaire.exe", "C:/Program Files/WindowsApps/.../Solitaire.exe"), ...]
    """
    try:
        import psutil
    except Exception:
        return []
    out: list[tuple[str, str | None]] = []
    for proc in psutil.process_iter(["name", "exe"]):
        info = proc.info
        name = info.get("name")
        if name:
            out.append((str(name), info.get("exe")))
    return out


def find_exe_path(
    process_name: str,
    process_lister: Callable[[], Iterable[tuple[str, str | None]]] = _iter_running_processes,
    now_fn: Callable[[], float] = time.monotonic,
) -> str | None:
    """Tìm đường dẫn exe của một tiến trình đang chạy theo tên (có cache).

    Ví dụ Input: process_name="solitaire.exe"
    Ví dụ Output: "C:/Program Files/WindowsApps/.../Solitaire.exe" (hoặc None)
    """
    key = os.path.basename(process_name.strip().replace("\\", "/")).lower()
    if not key:
        return None
    with _lock:
        if key in _path_cache:
            return _path_cache[key]
        missed_at = _miss_cache.get(key)
        if missed_at is not None and now_fn() - missed_at < MISS_TTL_SEC:
            return None
    path: str | None = None
    try:
        for name, exe in process_lister():
            if name.lower() == key and exe:
                path = exe
                break
    except Exception:
        path = None
    with _lock:
        if path:
            _path_cache[key] = path
            _miss_cache.pop(key, None)
        else:
            _miss_cache[key] = now_fn()
    return path


def resolve_local_display_name(
    process_name: str,
    exe_path: str | None = None,
    path_finder: Callable[[str], str | None] = find_exe_path,
) -> str:
    """Tên thân thiện của app: bảng chung trước, rồi FileDescription của file .exe trên máy.

    Ví dụ Input: process_name="msedge.exe"
    Ví dụ Output: "Microsoft Edge"
    """
    raw = (process_name or "").strip()
    key = os.path.basename(raw.replace("\\", "/")).lower()
    if not key or key in APP_DISPLAY_NAMES:
        return resolve_app_display_name(raw)
    path = exe_path or path_finder(raw)
    return resolve_app_display_name(raw, path)


def lookup_file_description(
    process_name: str,
    path_finder: Callable[[str], str | None] = find_exe_path,
    reader: Callable[[str], str | None] = _read_windows_file_description,
) -> str | None:
    """Đọc tên sản phẩm thật trong file .exe của tiến trình đang chạy (None nếu không có).

    Ví dụ Input: process_name="r5apex.exe"
    Ví dụ Output: "Apex Legends" (hoặc None nếu không tìm thấy file hay file không ghi tên)
    """
    key = os.path.basename((process_name or "").strip().replace("\\", "/")).lower()
    if not key:
        return None
    path = path_finder(key)
    if not path:
        return None
    try:
        return reader(path)
    except Exception:
        return None


def clear_cache() -> None:
    """Xóa cache đường dẫn (dùng cho test)."""
    with _lock:
        _path_cache.clear()
        _miss_cache.clear()
