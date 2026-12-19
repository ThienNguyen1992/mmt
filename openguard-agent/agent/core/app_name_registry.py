"""Danh bạ tên app trên máy của trẻ: đọc tên thật từ file .exe, xếp hàng để gửi lên Server.

Server chỉ nhận tên tiến trình (``r5apex.exe``) nên không tự biết đó là "Apex Legends".
Agent chạy trên máy có file .exe thật nên đọc được tên sản phẩm và báo lên một lần cho mỗi app.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from datetime import datetime, timezone

from agent.core.app_display import lookup_file_description
from agent.core.local_store import _write_lock, get_connection
from agent.core.logger import get_logger
from agent.shared_utils.app_names import APP_DISPLAY_NAMES

logger = get_logger("app_name_registry")

# Giới hạn khớp với schema AppNameItem trên Server (chỉ gửi tên chắc chắn được chấp nhận)
MAX_DISPLAY_NAME_LEN = 120

_checked: set[str] = set()
_checked_lock = threading.Lock()


def is_reportable_name(process_name: str, display_name: str | None) -> bool:
    """Tên đọc từ file có đáng báo lên Server không (khác tên file, sạch, không quá dài).

    Ví dụ Input: process_name="r5apex.exe", display_name="Apex Legends"
    Ví dụ Output: True (False nếu display_name chỉ lặp lại "r5apex")
    """
    if not display_name:
        return False
    name = " ".join(display_name.split())
    if not name or len(name) > MAX_DISPLAY_NAME_LEN:
        return False
    if "<" in name or ">" in name or "://" in name:
        return False
    stem = os.path.splitext(process_name)[0].lower()
    return name.lower() not in (stem, process_name.lower())


def record_app_name(
    process_name: str,
    describe: Callable[[str], str | None] = lookup_file_description,
) -> bool:
    """Đọc tên thật của app đang chạy và lưu vào hàng đợi gửi lên Server (mỗi app một lần).

    Ví dụ Input: process_name="r5apex.exe"
    Ví dụ Output: True (ghi nhận tên mới); False nếu không có gì mới
    """
    key = os.path.basename((process_name or "").strip().replace("\\", "/")).lower()
    if not key or key in APP_DISPLAY_NAMES:
        return False
    with _checked_lock:
        if key in _checked:
            return False

    desc = describe(key)
    if desc is None:
        # Chưa thấy file .exe (app vừa tắt hoặc không đọc được): để lần sau thử lại
        return False
    with _checked_lock:
        _checked.add(key)
    if not is_reportable_name(key, desc):
        return False

    name = " ".join(desc.split())
    with _write_lock, get_connection() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO app_names (process_name, display_name, synced, created_at) "
            "VALUES (?, ?, 0, ?)",
            (key, name, datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
        return cur.rowcount > 0


def get_pending_names(limit: int = 100) -> list[dict]:
    """Lấy tối đa `limit` cặp tên chưa gửi lên Server.

    Ví dụ Output: [{"process_name": "r5apex.exe", "display_name": "Apex Legends"}]
    """
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT process_name, display_name FROM app_names WHERE synced = 0 "
            "ORDER BY created_at LIMIT ?",
            (max(1, int(limit)),),
        ).fetchall()
    return [{"process_name": r[0], "display_name": r[1]} for r in rows]


def mark_names_synced(process_names: list[str]) -> int:
    """Đánh dấu các cặp tên đã gửi xong (hoặc bị Server từ chối vĩnh viễn).

    Ví dụ Input: process_names=["r5apex.exe"]
    Ví dụ Output: 1
    """
    if not process_names:
        return 0
    marks = ",".join("?" for _ in process_names)
    with _write_lock, get_connection() as conn:
        cur = conn.execute(
            f"UPDATE app_names SET synced = 1 WHERE process_name IN ({marks})", process_names
        )
        conn.commit()
        return cur.rowcount


def reset_checked_cache() -> None:
    """Xóa bộ nhớ đệm các app đã kiểm tra (dùng cho test)."""
    with _checked_lock:
        _checked.clear()
