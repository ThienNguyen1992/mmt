"""Transparent NT4 notification formatting, modern Toast popups & Kid Mini Dashboard."""

from __future__ import annotations

import queue
import threading
from typing import Any, Callable

from agent.core.logger import get_logger

logger = get_logger("tray.popup_ui")

# Palette matched with OpenGuard Web Console (dark slate + soft neon accents)
_BG_DARK = "#0f172a"
_CARD_BG = "#1e293b"
_CARD_ALT = "#263349"
_BORDER = "#334155"
_TEXT_MAIN = "#f8fafc"
_TEXT_MUTED = "#94a3b8"
_ACCENT_BLUE = "#38bdf8"
_ACCENT_INDIGO = "#6366f1"
_ACCENT_GREEN = "#34d399"
_ACCENT_AMBER = "#fbbf24"
_ACCENT_RED = "#f87171"

_TYPE_STYLES: dict[str, tuple[str, str]] = {
    "blocked_app": (_ACCENT_RED, "CHẶN ỨNG DỤNG"),
    "domain_blocked": (_ACCENT_RED, "CHẶN TRANG WEB"),
    "quota_warning": (_ACCENT_AMBER, "NHẮC THỜI GIAN"),
    "grace_period": (_ACCENT_RED, "SẮP KHÓA MÁY"),
    "lock_screen": (_ACCENT_INDIGO, "TẠM KHÓA"),
    "override_granted": (_ACCENT_GREEN, "ĐƯỢC THÊM GIỜ"),
    "parent_reply": (_ACCENT_BLUE, "TIN TỪ PHỤ HUYNH"),
}


def format_nt4_popup(notif: dict) -> tuple[str, str]:
    """Format notification payload into clear title & Vietnamese explanation (NT4)."""
    ntype = str(notif.get("type", ""))
    if ntype == "blocked_app":
        app_name = notif.get("app_name") or notif.get("subject") or "Ứng dụng"
        reason = notif.get("reason", "Ứng dụng nằm trong danh sách hạn chế.")
        owner = notif.get("rule_owner", "Phụ huynh")
        body = (
            notif.get("message")
            or f"Ứng dụng '{app_name}' đã bị đóng.\nLý do: {reason}\nLuật do {owner} cài đặt."
        )
        return f"Ứng dụng '{app_name}' bị chặn", body

    if ntype == "domain_blocked":
        domain = notif.get("domain") or notif.get("subject") or "trang web"
        reason = notif.get("reason", "Trang web thuộc danh mục bị hạn chế.")
        owner = notif.get("rule_owner", "Phụ huynh")
        body = (
            notif.get("message")
            or f"Trang '{domain}' đã bị chặn.\nLý do: {reason}\nLuật do {owner} cài đặt."
        )
        return f"Trang '{domain}' bị chặn", body

    if ntype == "quota_warning":
        mins = notif.get("minutes_left") or notif.get("remaining_min", "")
        msg = notif.get("message") or f"Còn {mins} phút sử dụng máy hôm nay!"
        return "Nhắc nhở thời gian (OpenGuard Kids)", msg

    if ntype == "grace_period":
        msg = notif.get("message") or "Hết giờ! Hãy lưu bài làm trước khi máy khóa."
        return "Sắp khóa máy (60 giây)", msg

    if ntype == "lock_screen":
        msg = notif.get("message") or "Thiết bị đang được khóa theo lịch / thời lượng."
        return "OpenGuard Kids — Tạm khóa", msg

    return "Thông báo OpenGuard Kids", str(notif.get("message") or ntype)


def format_diagnostics_summary(diag: dict[str, Any]) -> tuple[str, list[tuple[str, bool, str]]]:
    """Convert raw network diagnostic dict into clear Vietnamese headline + check rows."""
    status = str(diag.get("status") or "unknown")
    headline_map = {
        "healthy": "Kết nối mạng và máy chủ ổn định",
        "lan_down": "Không kết nối được tới Router / Gateway",
        "wan_down": "Mạng nội bộ ổn, nhưng chưa ra được Internet",
        "server_down": "Có Internet, nhưng máy chủ OpenGuard chưa phản hồi",
    }
    headline = headline_map.get(status, f"Trạng thái mạng: {status}")

    gw_ip = diag.get("gateway_ip") or "Chưa phát hiện"
    gw_probe = diag.get("gateway_probe") or {}
    gw_ok = bool(gw_probe.get("reachable"))
    gw_ms = gw_probe.get("avg_ms")
    gw_detail = f"{gw_ip} ({int(gw_ms)} ms)" if gw_ok and gw_ms is not None else str(gw_ip)

    wan_probe = diag.get("internet_probe") or {}
    wan_ok = bool(wan_probe.get("reachable"))
    wan_ms = wan_probe.get("avg_ms")
    wan_detail = f"8.8.8.8 ({int(wan_ms)} ms)" if wan_ok and wan_ms is not None else "8.8.8.8"

    srv_probe = diag.get("server_probe") or {}
    srv_ok = bool(srv_probe.get("reachable"))
    srv_host = srv_probe.get("host") or "server"
    srv_port = srv_probe.get("port") or 8443
    srv_ms = srv_probe.get("latency_ms")
    srv_detail = (
        f"{srv_host}:{srv_port} ({round(float(srv_ms), 1)} ms)"
        if srv_ok and srv_ms is not None
        else f"{srv_host}:{srv_port}"
    )

    rows = [
        ("Gateway / Router", gw_ok, gw_detail),
        ("Internet (DNS 8.8.8.8)", wan_ok, wan_detail),
        ("Máy chủ OpenGuard", srv_ok, srv_detail),
    ]
    return headline, rows


def _infer_style(title: str, ntype: str = "") -> tuple[str, str]:
    if ntype in _TYPE_STYLES:
        return _TYPE_STYLES[ntype]
    low = title.lower()
    if "chặn" in low or "khóa" in low:
        return (_ACCENT_RED, "BẢO VỆ")
    if "nhắc" in low or "ngoại tuyến" in low:
        return (_ACCENT_AMBER, "CHÚ Ý")
    if "thêm giờ" in low or "hoạt động" in low:
        return (_ACCENT_GREEN, "OPEN GUARD KIDS")
    return (_ACCENT_BLUE, "OPEN GUARD KIDS")


def show_popup_async(
    title: str,
    message: str,
    use_tk: bool = False,
    on_shown: Callable[[str, str], None] | None = None,
    notif_type: str = "",
    duration_ms: int = 8000,
) -> None:
    """Display a modern bottom-right Toast card non-blockingly while logging NT4 message."""
    logger.info("Popup [%s]: %s", title, message.replace("\n", " | "))
    if on_shown:
        on_shown(title, message)
        return
    if not use_tk:
        return

    accent, badge_text = _infer_style(title, notif_type)

    def _run_toast() -> None:
        try:
            import tkinter as tk

            root = tk.Tk()
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.configure(bg=_BORDER)

            width = 370
            card = tk.Frame(root, bg=_CARD_BG, padx=0, pady=0)
            card.pack(fill="both", expand=True, padx=1, pady=1)

            stripe = tk.Frame(card, bg=accent, width=5)
            stripe.pack(side="left", fill="y")

            body = tk.Frame(card, bg=_CARD_BG, padx=14, pady=12)
            body.pack(side="left", fill="both", expand=True)

            top_row = tk.Frame(body, bg=_CARD_BG)
            top_row.pack(fill="x")
            tk.Label(
                top_row,
                text=f"● {badge_text}",
                bg=_CARD_BG,
                fg=accent,
                font=("Segoe UI", 8, "bold"),
            ).pack(side="left")

            close_btn = tk.Button(
                top_row,
                text="✕",
                command=root.destroy,
                bg=_CARD_BG,
                fg=_TEXT_MUTED,
                activebackground=_CARD_ALT,
                activeforeground=_TEXT_MAIN,
                relief="flat",
                bd=0,
                font=("Segoe UI", 9, "bold"),
                cursor="hand2",
            )
            close_btn.pack(side="right")

            tk.Label(
                body,
                text=title,
                bg=_CARD_BG,
                fg=_TEXT_MAIN,
                font=("Segoe UI", 10, "bold"),
                anchor="w",
                justify="left",
                wraplength=width - 48,
            ).pack(fill="x", pady=(4, 4))

            tk.Label(
                body,
                text=message,
                bg=_CARD_BG,
                fg="#cbd5e1",
                font=("Segoe UI", 9),
                anchor="w",
                justify="left",
                wraplength=width - 48,
            ).pack(fill="x", pady=(0, 8))

            foot = tk.Frame(body, bg=_CARD_BG)
            foot.pack(fill="x")
            tk.Button(
                foot,
                text="Đã hiểu",
                command=root.destroy,
                bg=_CARD_ALT,
                fg=_TEXT_MAIN,
                activebackground=_BORDER,
                activeforeground=_TEXT_MAIN,
                relief="flat",
                bd=0,
                padx=10,
                pady=3,
                font=("Segoe UI", 8, "bold"),
                cursor="hand2",
            ).pack(side="right")

            root.update_idletasks()
            req_h = max(120, root.winfo_reqheight())
            sw = root.winfo_screenwidth()
            sh = root.winfo_screenheight()
            x = max(16, sw - width - 18)
            y = max(16, sh - req_h - 60)
            root.geometry(f"{width}x{req_h}+{x}+{y}")

            root.after(duration_ms, root.destroy)
            root.mainloop()
        except Exception as exc:
            logger.debug("Không thể mở Toast Tkinter: %s", exc)

    threading.Thread(target=_run_toast, daemon=True, name="tray-toast").start()


def show_wrong_block_dialog(on_submit: Callable[[str], None]) -> None:
    """Hiển thị hộp thoại báo trang web bị chặn nhầm với giao diện hiện đại."""

    def _run() -> None:
        try:
            import tkinter as tk

            root = tk.Tk()
            root.title("OpenGuard Kids — Báo trang bị chặn nhầm")
            root.configure(bg=_BG_DARK)
            root.resizable(False, False)
            root.attributes("-topmost", True)

            container = tk.Frame(root, bg=_BG_DARK, padx=20, pady=18)
            container.pack(fill="both", expand=True)

            tk.Label(
                container,
                text="🌐 Con nghĩ trang web này bị chặn nhầm?",
                bg=_BG_DARK,
                fg=_TEXT_MAIN,
                font=("Segoe UI", 11, "bold"),
                anchor="w",
            ).pack(fill="x")

            tk.Label(
                container,
                text="Nhập tên miền trang học tập hoặc trang web cần phụ huynh xem xét mở lại:",
                bg=_BG_DARK,
                fg=_TEXT_MUTED,
                font=("Segoe UI", 9),
                anchor="w",
                wraplength=360,
                justify="left",
            ).pack(fill="x", pady=(6, 12))

            entry = tk.Entry(
                container,
                bg=_CARD_BG,
                fg=_TEXT_MAIN,
                insertbackground=_TEXT_MAIN,
                relief="flat",
                font=("Segoe UI", 10),
                highlightthickness=1,
                highlightbackground=_BORDER,
                highlightcolor=_ACCENT_BLUE,
            )
            entry.pack(fill="x", ipady=7)
            entry.insert(0, "vd: hocmai.vn")
            entry.select_range(0, "end")
            entry.focus_set()

            err_var = tk.StringVar(value="")
            tk.Label(
                container,
                textvariable=err_var,
                bg=_BG_DARK,
                fg=_ACCENT_RED,
                font=("Segoe UI", 8),
                anchor="w",
            ).pack(fill="x", pady=(6, 8))

            def _submit(_event=None) -> None:
                raw = entry.get().strip()
                if not raw or raw.startswith("vd:"):
                    err_var.set("Hãy nhập tên miền hợp lệ (ví dụ: hocmai.vn).")
                    return
                root.destroy()
                threading.Thread(target=lambda: on_submit(raw), daemon=True).start()

            entry.bind("<Return>", _submit)

            btn_row = tk.Frame(container, bg=_BG_DARK)
            btn_row.pack(fill="x")
            tk.Button(
                btn_row,
                text="Gửi cho phụ huynh",
                command=_submit,
                bg=_ACCENT_INDIGO,
                fg="#ffffff",
                activebackground="#4f46e5",
                activeforeground="#ffffff",
                relief="flat",
                bd=0,
                padx=14,
                pady=6,
                font=("Segoe UI", 9, "bold"),
                cursor="hand2",
            ).pack(side="right")

            tk.Button(
                btn_row,
                text="Hủy",
                command=root.destroy,
                bg=_CARD_BG,
                fg=_TEXT_MUTED,
                activebackground=_CARD_ALT,
                activeforeground=_TEXT_MAIN,
                relief="flat",
                bd=0,
                padx=12,
                pady=6,
                font=("Segoe UI", 9),
                cursor="hand2",
            ).pack(side="right", padx=(0, 8))

            root.update_idletasks()
            w, h = 400, max(200, root.winfo_reqheight())
            x = (root.winfo_screenwidth() - w) // 2
            y = (root.winfo_screenheight() - h) // 2
            root.geometry(f"{w}x{h}+{x}+{y}")
            root.mainloop()
        except Exception as exc:
            logger.debug("Lỗi mở dialog báo chặn nhầm: %s", exc)

    threading.Thread(target=_run, daemon=True, name="tray-wrong-block").start()


def show_diagnostics_dialog(diag: dict[str, Any]) -> None:
    """Hiển thị kết quả chẩn đoán kết nối mạng bằng thẻ trực quan dễ hiểu."""
    headline, rows = format_diagnostics_summary(diag)
    status = str(diag.get("status") or "")
    header_color = _ACCENT_GREEN if status == "healthy" else _ACCENT_AMBER

    def _run() -> None:
        try:
            import tkinter as tk

            root = tk.Tk()
            root.title("OpenGuard Kids — Kiểm tra kết nối")
            root.configure(bg=_BG_DARK)
            root.resizable(False, False)
            root.attributes("-topmost", True)

            container = tk.Frame(root, bg=_BG_DARK, padx=20, pady=18)
            container.pack(fill="both", expand=True)

            tk.Label(
                container,
                text="🩺 Chẩn đoán kết nối mạng",
                bg=_BG_DARK,
                fg=_TEXT_MAIN,
                font=("Segoe UI", 12, "bold"),
                anchor="w",
            ).pack(fill="x")

            tk.Label(
                container,
                text=headline,
                bg=_BG_DARK,
                fg=header_color,
                font=("Segoe UI", 9, "bold"),
                anchor="w",
            ).pack(fill="x", pady=(4, 12))

            for label, ok, detail in rows:
                row = tk.Frame(
                    container,
                    bg=_CARD_BG,
                    padx=12,
                    pady=9,
                    highlightthickness=1,
                    highlightbackground=_BORDER,
                )
                row.pack(fill="x", pady=4)
                icon = "✅" if ok else "❌"
                tk.Label(
                    row,
                    text=f"{icon}  {label}",
                    bg=_CARD_BG,
                    fg=_TEXT_MAIN,
                    font=("Segoe UI", 9, "bold"),
                ).pack(side="left")
                tk.Label(
                    row,
                    text=detail,
                    bg=_CARD_BG,
                    fg=_ACCENT_GREEN if ok else _ACCENT_RED,
                    font=("Consolas", 9),
                ).pack(side="right")

            tk.Button(
                container,
                text="Đóng",
                command=root.destroy,
                bg=_ACCENT_INDIGO,
                fg="#ffffff",
                activebackground="#4f46e5",
                relief="flat",
                bd=0,
                padx=16,
                pady=6,
                font=("Segoe UI", 9, "bold"),
                cursor="hand2",
            ).pack(anchor="e", pady=(14, 0))

            root.update_idletasks()
            w, h = 420, max(250, root.winfo_reqheight())
            x = (root.winfo_screenwidth() - w) // 2
            y = (root.winfo_screenheight() - h) // 2
            root.geometry(f"{w}x{h}+{x}+{y}")
            root.mainloop()
        except Exception as exc:
            logger.debug("Lỗi mở dialog diagnostics: %s", exc)

    threading.Thread(target=_run, daemon=True, name="tray-diag").start()


_dashboard_lock = threading.Lock()
_dashboard_active = False


def show_kid_dashboard_window(
    fetch_status_fn: Callable[[], dict[str, Any]],
    fetch_usage_fn: Callable[[], list[dict[str, Any]]],
    on_extra_time: Callable[[int], bool],
    on_wrong_block: Callable[[], None],
    on_diagnostics: Callable[[], None],
    on_open_transparency: Callable[[], None],
) -> None:
    """Mở cửa sổ Mini Dashboard sinh động cho trẻ (single-instance, auto-refresh 5s)."""
    global _dashboard_active
    with _dashboard_lock:
        if _dashboard_active:
            return
        _dashboard_active = True

    def _run_dashboard() -> None:
        global _dashboard_active
        try:
            import tkinter as tk

            root = tk.Tk()
            root.title("OpenGuard Kids — Người bạn đồng hành")
            root.configure(bg=_BG_DARK)
            root.resizable(False, False)

            updates_q: queue.Queue[tuple[dict[str, Any], list[dict[str, Any]]]] = queue.Queue()
            feedback_q: queue.Queue[tuple[str, str]] = queue.Queue()

            # Header Card
            hdr = tk.Frame(root, bg=_CARD_BG, padx=18, pady=14)
            hdr.pack(fill="x")

            title_box = tk.Frame(hdr, bg=_CARD_BG)
            title_box.pack(side="left", fill="x", expand=True)
            tk.Label(
                title_box,
                text="🛡️ OpenGuard Kids",
                bg=_CARD_BG,
                fg=_TEXT_MAIN,
                font=("Segoe UI", 13, "bold"),
                anchor="w",
            ).pack(fill="x")
            sub_var = tk.StringVar(value="Đang đồng bộ trạng thái thiết bị...")
            tk.Label(
                title_box,
                textvariable=sub_var,
                bg=_CARD_BG,
                fg=_TEXT_MUTED,
                font=("Segoe UI", 8),
                anchor="w",
            ).pack(fill="x", pady=(2, 0))

            conn_var = tk.StringVar(value="● Đang kiểm tra")
            conn_lbl = tk.Label(
                hdr,
                textvariable=conn_var,
                bg=_CARD_ALT,
                fg=_ACCENT_BLUE,
                font=("Segoe UI", 8, "bold"),
                padx=10,
                pady=4,
            )
            conn_lbl.pack(side="right")

            body = tk.Frame(root, bg=_BG_DARK, padx=18, pady=14)
            body.pack(fill="both", expand=True)

            # Time Progress Card
            time_card = tk.Frame(
                body,
                bg=_CARD_BG,
                padx=14,
                pady=12,
                highlightthickness=1,
                highlightbackground=_BORDER,
            )
            time_card.pack(fill="x")

            time_top = tk.Frame(time_card, bg=_CARD_BG)
            time_top.pack(fill="x")
            tk.Label(
                time_top,
                text="⏱ Thời gian sử dụng hôm nay",
                bg=_CARD_BG,
                fg=_TEXT_MAIN,
                font=("Segoe UI", 10, "bold"),
            ).pack(side="left")
            rem_var = tk.StringVar(value="-- phút còn lại")
            rem_lbl = tk.Label(
                time_top,
                textvariable=rem_var,
                bg=_CARD_BG,
                fg=_ACCENT_GREEN,
                font=("Segoe UI", 10, "bold"),
            )
            rem_lbl.pack(side="right")

            bar_w = 380
            bar_canvas = tk.Canvas(
                time_card,
                width=bar_w,
                height=12,
                bg="#0b1220",
                highlightthickness=0,
            )
            bar_canvas.pack(fill="x", pady=(10, 8))
            bar_fill = bar_canvas.create_rectangle(0, 0, 0, 12, fill=_ACCENT_GREEN, width=0)

            stats_var = tk.StringVar(value="Đã dùng: 0 phút · Trạng thái: Bình thường")
            tk.Label(
                time_card,
                textvariable=stats_var,
                bg=_CARD_BG,
                fg=_TEXT_MUTED,
                font=("Segoe UI", 8),
                anchor="w",
            ).pack(fill="x")

            # Today Usage Card
            usage_card = tk.Frame(
                body,
                bg=_CARD_BG,
                padx=14,
                pady=12,
                highlightthickness=1,
                highlightbackground=_BORDER,
            )
            usage_card.pack(fill="x", pady=(12, 0))

            u_head = tk.Frame(usage_card, bg=_CARD_BG)
            u_head.pack(fill="x", pady=(0, 6))
            tk.Label(
                u_head,
                text="📊 Hoạt động hôm nay",
                bg=_CARD_BG,
                fg=_TEXT_MAIN,
                font=("Segoe UI", 10, "bold"),
            ).pack(side="left")
            tk.Button(
                u_head,
                text="Xem chi tiết ↗",
                command=lambda: threading.Thread(target=on_open_transparency, daemon=True).start(),
                bg=_CARD_BG,
                fg=_ACCENT_BLUE,
                activebackground=_CARD_ALT,
                relief="flat",
                bd=0,
                font=("Segoe UI", 8, "bold"),
                cursor="hand2",
            ).pack(side="right")

            usage_list_frame = tk.Frame(usage_card, bg=_CARD_BG)
            usage_list_frame.pack(fill="x")

            # Feedback Banner
            fb_var = tk.StringVar(value="")
            fb_lbl = tk.Label(
                body,
                textvariable=fb_var,
                bg=_BG_DARK,
                fg=_ACCENT_GREEN,
                font=("Segoe UI", 8, "bold"),
                anchor="w",
            )
            fb_lbl.pack(fill="x", pady=(10, 4))

            # Quick Action Buttons
            actions = tk.Frame(body, bg=_BG_DARK)
            actions.pack(fill="x", pady=(4, 0))

            def _send_extra() -> None:
                fb_var.set("Đang gửi yêu cầu xin thêm 15 phút...")
                fb_lbl.configure(fg=_ACCENT_BLUE)

                def _worker() -> None:
                    ok = on_extra_time(15)
                    if ok:
                        feedback_q.put(
                            (_ACCENT_GREEN, "✅ Đã gửi yêu cầu xin thêm 15 phút tới phụ huynh!")
                        )
                    else:
                        feedback_q.put(
                            (_ACCENT_RED, "❌ Không thể gửi yêu cầu lúc này (kiểm tra Agent).")
                        )

                threading.Thread(target=_worker, daemon=True).start()

            tk.Button(
                actions,
                text="⏱ Xin +15 phút",
                command=_send_extra,
                bg=_ACCENT_INDIGO,
                fg="#ffffff",
                activebackground="#4f46e5",
                relief="flat",
                bd=0,
                padx=12,
                pady=7,
                font=("Segoe UI", 9, "bold"),
                cursor="hand2",
            ).pack(side="left")

            tk.Button(
                actions,
                text="🌐 Báo chặn nhầm",
                command=on_wrong_block,
                bg=_CARD_BG,
                fg=_TEXT_MAIN,
                activebackground=_CARD_ALT,
                relief="flat",
                bd=0,
                padx=10,
                pady=7,
                font=("Segoe UI", 9),
                cursor="hand2",
            ).pack(side="left", padx=(8, 0))

            tk.Button(
                actions,
                text="🩺 Kiểm tra mạng",
                command=lambda: threading.Thread(target=on_diagnostics, daemon=True).start(),
                bg=_CARD_BG,
                fg=_TEXT_MAIN,
                activebackground=_CARD_ALT,
                relief="flat",
                bd=0,
                padx=10,
                pady=7,
                font=("Segoe UI", 9),
                cursor="hand2",
            ).pack(side="left", padx=(8, 0))

            def _trigger_fetch() -> None:
                def _worker() -> None:
                    st = fetch_status_fn()
                    us = fetch_usage_fn()
                    updates_q.put((st, us))

                threading.Thread(target=_worker, daemon=True).start()

            def _pump_queues() -> None:
                while not feedback_q.empty():
                    color, text = feedback_q.get_nowait()
                    fb_lbl.configure(fg=color)
                    fb_var.set(text)

                while not updates_q.empty():
                    st, us = updates_q.get_nowait()
                    if not st:
                        conn_var.set("● Chờ kết nối Agent")
                        conn_lbl.configure(fg=_ACCENT_AMBER)
                        sub_var.set("Không đọc được IPC từ dịch vụ nền")
                    else:
                        is_online = bool(st.get("online", st.get("is_online", False)))
                        if is_online:
                            conn_var.set("● Đang bảo vệ")
                            conn_lbl.configure(fg=_ACCENT_GREEN)
                        else:
                            days = st.get("offline_days", 0)
                            conn_var.set(f"● Ngoại tuyến ({days}d)")
                            conn_lbl.configure(fg=_ACCENT_AMBER)

                        pver = st.get("policy_version", 0)
                        pending = st.get("pending_events", 0)
                        sub_var.set(f"Luật phiên bản v{pver} · Hàng đợi đồng bộ: {pending}")

                        used_min = int(st.get("quota_used_min", 0) or 0)
                        rem_min = float(st.get("quota_remaining_min", 0) or 0)
                        total_min = max(1.0, used_min + rem_min)
                        ratio = min(1.0, max(0.0, rem_min / total_min))

                        if st.get("is_locked"):
                            bar_color = _ACCENT_RED
                            rem_var.set("Đang tạm khóa")
                        elif rem_min <= 10:
                            bar_color = _ACCENT_RED
                            rem_var.set(f"Còn {rem_min:.0f} phút")
                        elif rem_min <= 25:
                            bar_color = _ACCENT_AMBER
                            rem_var.set(f"Còn {rem_min:.0f} phút")
                        else:
                            bar_color = _ACCENT_GREEN
                            rem_var.set(f"Còn {rem_min:.0f} phút")

                        rem_lbl.configure(fg=bar_color)
                        bar_canvas.coords(bar_fill, 0, 0, max(6, int(bar_w * ratio)), 12)
                        bar_canvas.itemconfig(bar_fill, fill=bar_color)

                        lock_txt = (
                            f"Đang khóa ({st.get('lock_reason') or 'luật'})"
                            if st.get("is_locked")
                            else "Bình thường"
                        )
                        stats_var.set(f"Đã dùng hôm nay: {used_min} phút · Trạng thái: {lock_txt}")

                    for w in usage_list_frame.winfo_children():
                        w.destroy()
                    if not us:
                        tk.Label(
                            usage_list_frame,
                            text="Chưa có dữ liệu ứng dụng / trang web hôm nay.",
                            bg=_CARD_BG,
                            fg=_TEXT_MUTED,
                            font=("Segoe UI", 8),
                            anchor="w",
                        ).pack(fill="x", pady=4)
                    else:
                        for item in us[:5]:
                            row = tk.Frame(usage_list_frame, bg=_CARD_BG)
                            row.pack(fill="x", pady=2)
                            etype = str(item.get("type", ""))
                            subj = str(item.get("subject") or etype)
                            mins = round(float(item.get("total_sec") or 0) / 60.0, 1)
                            cnt = int(item.get("cnt") or 0)
                            badge = "🚫" if "blocked" in etype else "•"
                            fg_c = _ACCENT_RED if "blocked" in etype else _TEXT_MAIN
                            tk.Label(
                                row,
                                text=f"{badge} {subj}",
                                bg=_CARD_BG,
                                fg=fg_c,
                                font=("Segoe UI", 9),
                            ).pack(side="left")
                            right_txt = (
                                f"{mins} phút" if mins > 0 else f"{cnt} lần"
                            )
                            tk.Label(
                                row,
                                text=right_txt,
                                bg=_CARD_BG,
                                fg=_TEXT_MUTED,
                                font=("Segoe UI", 8),
                            ).pack(side="right")

                root.after(150, _pump_queues)

            def _auto_refresh() -> None:
                _trigger_fetch()
                root.after(5000, _auto_refresh)

            root.after(100, _pump_queues)
            root.after(50, _auto_refresh)

            root.update_idletasks()
            w, h = 445, max(410, root.winfo_reqheight() + 12)
            x = max(20, root.winfo_screenwidth() - w - 28)
            y = max(20, root.winfo_screenheight() - h - 68)
            root.geometry(f"{w}x{h}+{x}+{y}")
            root.mainloop()
        except Exception as exc:
            logger.debug("Lỗi cửa sổ Mini Dashboard Tray: %s", exc)
        finally:
            with _dashboard_lock:
                _dashboard_active = False

    threading.Thread(target=_run_dashboard, daemon=True, name="tray-dashboard").start()
