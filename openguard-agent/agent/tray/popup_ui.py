"""Transparent NT4 notification formatting and user-session toast/popup helpers."""

from __future__ import annotations

import threading
from typing import Callable

from agent.core.logger import get_logger

logger = get_logger("tray.popup_ui")


def format_nt4_popup(notif: dict) -> tuple[str, str]:
    """Format notification payload into clear title & Vietnamese explanation (NT4)."""
    ntype = str(notif.get("type", ""))
    if ntype == "blocked_app":
        app_name = notif.get("app_name", "Ứng dụng")
        reason = notif.get("reason", "Ứng dụng nằm trong danh sách hạn chế.")
        owner = notif.get("rule_owner", "Phụ huynh")
        body = (
            notif.get("message")
            or f"Ứng dụng '{app_name}' đã bị đóng.\nLý do: {reason}\nLuật do {owner} cài đặt."
        )
        return f"Ứng dụng '{app_name}' bị chặn", body

    if ntype == "domain_blocked":
        domain = notif.get("domain", "trang web")
        reason = notif.get("reason", "Trang web thuộc danh mục bị hạn chế.")
        owner = notif.get("rule_owner", "Phụ huynh")
        body = (
            notif.get("message")
            or f"Trang '{domain}' đã bị chặn.\nLý do: {reason}\nLuật do {owner} cài đặt."
        )
        return f"Trang '{domain}' bị chặn", body

    if ntype == "quota_warning":
        mins = notif.get("minutes_left", "")
        msg = notif.get("message") or f"Còn {mins} phút sử dụng máy hôm nay!"
        return "Nhắc nhở thời gian (OpenGuard Kids)", msg

    if ntype == "grace_period":
        msg = notif.get("message") or "Hết giờ! Hãy lưu bài làm trước khi máy khóa."
        return "Sắp khóa máy (60 giây)", msg

    if ntype == "lock_screen":
        msg = notif.get("message") or "Thiết bị đang được khóa theo lịch / thời lượng."
        return "OpenGuard Kids — Tạm khóa", msg

    return "Thông báo OpenGuard Kids", str(notif.get("message") or ntype)


def show_popup_async(
    title: str,
    message: str,
    use_tk: bool = False,
    on_shown: Callable[[str, str], None] | None = None,
) -> None:
    """Display notification non-blockingly cleanly logging NT4 message."""
    logger.info("Popup [%s]: %s", title, message.replace("\n", " | "))
    if on_shown:
        on_shown(title, message)
        return
    if not use_tk:
        return

    def _run_tk() -> None:
        try:
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            messagebox.showinfo(title, message, parent=root)
            root.destroy()
        except Exception as exc:
            logger.debug("Không thể mở hộp thoại Tkinter: %s", exc)

    threading.Thread(target=_run_tk, daemon=True).start()
