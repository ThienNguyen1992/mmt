"""Định dạng thông báo minh bạch NT4, Toast pop-up hiện đại và cửa sổ Mini Dashboard cho trẻ."""

from __future__ import annotations

import queue
import threading
from typing import Any, Callable

from agent.core.logger import get_logger
from agent.tray.kid_text import (
    blocked_summary,
    format_minutes,
    format_seconds,
    nt4_text,
    status_seconds,
    summarize_today,
    time_left_message,
    today_heading,
)

logger = get_logger("tray.popup_ui")

# Bảng màu giao diện tối (slate + neon) đồng bộ với OpenGuard Web Console.
# Màu nền chính của các cửa sổ hộp thoại và Mini Dashboard.
_BG_DARK = "#0f172a"
# Màu nền các thẻ thông tin (card).
_CARD_BG = "#1e293b"
# Màu nền phụ khi di chuột hoặc làm nổi bật nhãn trạng thái.
_CARD_ALT = "#263349"
# Màu đường viền bao quanh card và ô nhập liệu.
_BORDER = "#334155"
# Màu chữ chính có độ tương phản cao trên nền tối.
_TEXT_MAIN = "#f8fafc"
# Màu chữ phụ dùng cho mô tả và thông số thứ yếu.
_TEXT_MUTED = "#94a3b8"
# Màu nhấn xanh dương cho thông tin chung và liên kết.
_ACCENT_BLUE = "#38bdf8"
# Màu nhấn chàm cho nút hành động chính.
_ACCENT_INDIGO = "#6366f1"
# Màu nhấn xanh ngọc biểu thị trạng thái an toàn hoặc thành công.
_ACCENT_GREEN = "#34d399"
# Màu nhấn vàng hổ phách cho cảnh báo thời lượng hoặc ngoại tuyến.
_ACCENT_AMBER = "#fbbf24"
# Màu nhấn đỏ cho cảnh báo chặn hoặc khóa thiết bị.
_ACCENT_RED = "#f87171"

# Ánh xạ loại thông báo NT4 sang cặp (màu nhấn viền trái, nhãn huy hiệu tiếng Việt).
_TYPE_STYLES: dict[str, tuple[str, str]] = {
    "blocked_app": (_ACCENT_RED, "ĐÃ CHẶN ỨNG DỤNG"),
    "domain_blocked": (_ACCENT_RED, "ĐÃ CHẶN TRANG WEB"),
    "quota_warning": (_ACCENT_AMBER, "NHẮC GIỜ"),
    "grace_period": (_ACCENT_RED, "SẮP KHÓA MÁY"),
    "lock_screen": (_ACCENT_INDIGO, "MÁY ĐÃ KHÓA"),
    "override_granted": (_ACCENT_GREEN, "THÊM GIỜ"),
    "group_quota_exhausted": (_ACCENT_AMBER, "HẾT GIỜ NHÓM ỨNG DỤNG"),
    "clock_tamper": (_ACCENT_AMBER, "CHÚ Ý"),
    "parent_reply": (_ACCENT_BLUE, "TỪ BỐ MẸ"),
}


# Các bước:
# 1. Chuyển tiếp payload notif sang hàm nt4_text() để lấy cặp (tiêu đề, nội dung) tiếng Việt.
def format_nt4_popup(notif: dict) -> tuple[str, str]:
    """Định dạng payload thông báo thành cặp (tiêu đề, nội dung) tiếng Việt đơn giản cho trẻ (NT4).

    Ví dụ Input: notif={"type": "domain_blocked", "domain": "facebook.com"}
    Ví dụ Output: ("🚫 Trang facebook.com bị chặn", "Bố mẹ chưa cho phép trang này. ...")
    """
    return nt4_text(notif)


# Các bước:
# 1. Ánh xạ diag["status"] sang câu tiêu đề tiếng Việt tương ứng từ headline_map.
# 2. Trích xuất thông số và trạng thái kết nối của gateway_probe, internet_probe và server_probe.
# 3. Đóng gói 3 hàng kiểm tra (nhãn, ok, chi tiết) và trả về (headline, rows).
def format_diagnostics_summary(diag: dict[str, Any]) -> tuple[str, list[tuple[str, bool, str]]]:
    """Chuyển dữ liệu chẩn đoán mạng thô thành tiêu đề tóm tắt và danh sách hàng kiểm tra.

    Ví dụ Input: diag={"status": "healthy", "gateway_ip": "192.168.1.1", ...}
    Ví dụ Output: ("Kết nối mạng và máy chủ ổn định", [("Gateway / Router", True, ...), ...])
    """
    status = str(diag.get("status") or "unknown")
    headline_map = {
        "healthy": "😊 Mạng ổn định, mọi thứ đều kết nối tốt",
        "lan_down": "📶 Máy chưa kết nối được tới Wi-Fi / Router",
        "wan_down": "🌍 Đã có Wi-Fi nhưng chưa vào được Internet",
        "server_down": "🛡️ Có Internet nhưng chưa nói chuyện được với máy chủ của bố mẹ",
    }
    headline = headline_map.get(status, f"Trạng thái mạng: {status}")

    gw_ip = diag.get("gateway_ip") or "Chưa thấy"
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

    subnet = diag.get("subnet") or {}
    if not srv_ok and subnet.get("server_same_subnet") is False:
        # Máy chủ nằm ngoài mạng của máy này (vd: IP của Default Switch đổi sau khi khởi động lại).
        srv_detail += (
            f" — khác mạng {subnet.get('network', '')}, nhờ bố mẹ kiểm tra lại địa chỉ máy chủ"
        )

    rows = [
        ("📶 Wi-Fi / Router", gw_ok, gw_detail),
        ("🌍 Internet", wan_ok, wan_detail),
        ("🛡️ Máy chủ OpenGuard", srv_ok, srv_detail),
    ]
    return headline, rows


# Các bước:
# 1. Nếu ntype có trong _TYPE_STYLES, trả về cặp (màu, nhãn) tương ứng.
# 2. Ngược lại, kiểm tra từ khóa trong title (chặn/khóa, nhắc/ngoại tuyến, thêm giờ/hoạt động) để suy ra màu và nhãn mặc định.
def _infer_style(title: str, ntype: str = "") -> tuple[str, str]:
    """Suy ra màu nhấn và nhãn huy hiệu cho thẻ Toast dựa trên loại hoặc tiêu đề thông báo.

    Ví dụ Input: title="Trang 'facebook.com' bị chặn", ntype="domain_blocked"
    Ví dụ Output: ("#f87171", "CHẶN TRANG WEB")
    """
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


# Các bước:
# 1. Ghi log thông báo; nếu có on_shown thì gọi callback và thoát.
# 2. Nếu use_tk là False thì thoát sớm.
# 3. Suy ra màu nhấn và nhãn huy hiệu qua _infer_style().
# 4. Định nghĩa _run_toast() và chạy trên luồng nền daemon để hiển thị cửa sổ Toast Tkinter.
def show_popup_async(
    title: str,
    message: str,
    use_tk: bool = False,
    on_shown: Callable[[str, str], None] | None = None,
    notif_type: str = "",
    duration_ms: int = 8000,
) -> None:
    """Hiển thị thẻ Toast ở góc dưới phải màn hình bất đồng bộ kèm ghi log thông báo NT4.

    Ví dụ Input: title="Nhắc nhở thời gian", message="Còn 10 phút!", use_tk=True
    Ví dụ Output: None
    """
    logger.info("Popup [%s]: %s", title, message.replace("\n", " | "))
    if on_shown:
        on_shown(title, message)
        return
    if not use_tk:
        return

    accent, badge_text = _infer_style(title, notif_type)

    # Các bước:
    # 1. Tạo cửa sổ Tkinter không viền (overrideredirect) luôn nổi trên cùng (-topmost).
    # 2. Dựng bố cục thẻ Toast gồm dải màu bên trái, nhãn huy hiệu, nút đóng, tiêu đề, nội dung và nút "Em hiểu rồi".
    # 3. Tính toán vị trí góc dưới bên phải màn hình, hẹn giờ tự đóng sau duration_ms và chạy mainloop().
    def _run_toast() -> None:
        """Tạo và chạy cửa sổ Toast Tkinter trên luồng riêng, tự đóng sau ``duration_ms``."""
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
                text="Em hiểu rồi",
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


# Các bước:
# 1. Định nghĩa hàm nội bộ _run() dựng hộp thoại nhập tên miền bị chặn nhầm.
# 2. Khởi chạy _run() trên một luồng daemon riêng.
def show_wrong_block_dialog(on_submit: Callable[[str], None]) -> None:
    """Hiển thị hộp thoại báo trang web bị chặn nhầm với giao diện hiện đại.

    Ví dụ Input: on_submit=lambda domain: print(domain)
    Ví dụ Output: None
    """

    # Các bước:
    # 1. Tạo cửa sổ Tkinter cố định kích thước, đặt tiêu đề và ô nhập liệu kèm placeholder mẫu.
    # 2. Định nghĩa hàm _submit() và gắn sự kiện nhấn Enter cũng như nút "Gửi cho bố mẹ" và "Thôi".
    # 3. Căn giữa cửa sổ trên màn hình và chạy vòng lặp mainloop().
    def _run() -> None:
        """Dựng và chạy cửa sổ Tkinter cho phép trẻ nhập tên miền bị chặn nhầm."""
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
                text="🌐 Em nghĩ trang web bị chặn nhầm?",
                bg=_BG_DARK,
                fg=_TEXT_MAIN,
                font=("Segoe UI", 11, "bold"),
                anchor="w",
            ).pack(fill="x")

            tk.Label(
                container,
                text="Gõ địa chỉ trang web để bố mẹ xem lại giúp em:",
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
            entry.insert(0, "ví dụ: khanacademy.org")
            entry.select_range(0, "end")
            entry.focus_set()

            err_var = tk.StringVar(master=root, value="")
            tk.Label(
                container,
                textvariable=err_var,
                bg=_BG_DARK,
                fg=_ACCENT_RED,
                font=("Segoe UI", 8),
                anchor="w",
            ).pack(fill="x", pady=(6, 8))

            # Các bước:
            # 1. Chuẩn hóa tên miền nhập vào bằng normalize_reported_domain(); bỏ qua chuỗi placeholder bắt đầu bằng "ví dụ".
            # 2. Nếu tên miền không hợp lệ, hiển thị thông báo lỗi trên err_var và dừng lại.
            # 3. Nếu hợp lệ, đóng cửa sổ hộp thoại và gọi on_submit(domain) trên một luồng daemon mới.
            def _submit(_event=None) -> None:
                """Xác thực tên miền nhập vào, đóng hộp thoại và gọi callback ``on_submit``.

                Ví dụ Input: _event=None
                Ví dụ Output: None
                """
                from agent.core.dns_proxy.domain_matcher import normalize_reported_domain

                raw = entry.get().strip()
                domain = "" if raw.startswith("ví dụ") else normalize_reported_domain(raw)
                if not domain:
                    err_var.set("Địa chỉ chưa đúng, em thử lại nhé (ví dụ: khanacademy.org).")
                    return
                root.destroy()
                threading.Thread(target=lambda: on_submit(domain), daemon=True).start()

            entry.bind("<Return>", _submit)

            btn_row = tk.Frame(container, bg=_BG_DARK)
            btn_row.pack(fill="x")
            tk.Button(
                btn_row,
                text="Gửi cho bố mẹ",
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
                text="Thôi",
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


# Các bước:
# 1. Gọi format_diagnostics_summary(diag) để lấy tiêu đề và danh sách hàng kiểm tra.
# 2. Chọn màu tiêu đề theo trạng thái healthy hoặc cảnh báo.
# 3. Định nghĩa _run() dựng cửa sổ kết quả và khởi chạy trên một luồng daemon riêng.
def show_diagnostics_dialog(diag: dict[str, Any]) -> None:
    """Hiển thị kết quả chẩn đoán kết nối mạng bằng thẻ trực quan dễ hiểu.

    Ví dụ Input: diag={"status": "healthy", "gateway_probe": {"reachable": True, "avg_ms": 2}}
    Ví dụ Output: None
    """
    headline, rows = format_diagnostics_summary(diag)
    status = str(diag.get("status") or "")
    header_color = _ACCENT_GREEN if status == "healthy" else _ACCENT_AMBER
    _show_rows_dialog(
        "OpenGuard Kids — Kiểm tra mạng",
        "🩺 Kiểm tra kết nối mạng",
        headline,
        header_color,
        rows,
        "tray-diag",
    )


def format_safesearch_summary(
    result: dict[str, Any],
) -> tuple[str, str, list[tuple[str, bool, str]]]:
    """Chuyển kết quả kiểm tra SafeSearch thành (tiêu đề, màu, các hàng ✅/❌) dễ hiểu cho trẻ/bố mẹ.

    Ví dụ Input: result={"status": "pass", "rows": [{"label": "YouTube", "ok": True, ...}]}
    Ví dụ Output: ("✅ SafeSearch đang được bật ở cả 4 dịch vụ", "green", [("YouTube", True, "Đã bật")])
    """
    status = str(result.get("status") or "")
    rows: list[tuple[str, bool, str]] = []
    for r in result.get("rows") or []:
        ok = bool(r.get("ok"))
        if ok:
            detail = "Đã bật"
        elif r.get("error"):
            detail = "Không tra được (kiểm tra mạng)"
        else:
            detail = "Chưa bật"
        if status == "disabled":
            detail = "Bố mẹ đang tắt"
        rows.append((str(r.get("label") or ""), ok, detail))
    if status == "pass":
        return "✅ SafeSearch đang được bật ở cả 4 dịch vụ", "green", rows
    if status == "disabled":
        return "ℹ️ Bố mẹ đang tắt tính năng SafeSearch trong cài đặt", "amber", rows
    return (
        "⚠️ SafeSearch chưa bật ở một số dịch vụ. Hãy đóng hẳn trình duyệt, mở lại rồi thử lần nữa; "
        "nếu vẫn lỗi, hãy nhờ bố mẹ kiểm tra",
        "amber",
        rows,
    )


# Các bước:
# 1. Dựng tiêu đề/màu từ format_safesearch_summary rồi mở cửa sổ kết quả dùng chung.
def show_safesearch_dialog(result: dict[str, Any]) -> None:
    """Hiển thị kết quả kiểm tra SafeSearch (✅/❌ từng dịch vụ) trong cửa sổ dễ hiểu.

    Ví dụ Input: result={"status": "fail", "rows": [...]}
    Ví dụ Output: None
    """
    headline, color_name, rows = format_safesearch_summary(result)
    header_color = _ACCENT_GREEN if color_name == "green" else _ACCENT_AMBER
    _show_rows_dialog(
        "OpenGuard Kids — Kiểm tra SafeSearch",
        "🔒 Kiểm tra SafeSearch",
        headline,
        header_color,
        rows,
        "tray-safesearch",
    )


# Các bước:
# 1. Dựng cửa sổ Tkinter nền tối với tiêu đề, câu tóm tắt và từng thẻ ✅/❌, rồi nút "Đóng".
def _show_rows_dialog(
    window_title: str,
    heading: str,
    headline: str,
    header_color: str,
    rows: list[tuple[str, bool, str]],
    thread_name: str,
) -> None:
    """Cửa sổ kết quả dùng chung (chẩn đoán mạng, kiểm tra SafeSearch) chạy trên luồng riêng."""

    # Các bước:
    # 1. Tạo cửa sổ Tkinter hiển thị tiêu đề và câu tóm tắt tình trạng mạng.
    # 2. Lặp qua rows để tạo từng thẻ hiển thị biểu tượng ✅/❌, tên chặng và độ trễ/địa chỉ chi tiết.
    # 3. Thêm nút "Đóng", căn giữa cửa sổ trên màn hình và chạy mainloop().
    def _run() -> None:
        """Dựng và chạy cửa sổ Tkinter hiển thị kết quả từng chặng mạng (Gateway/WAN/Server)."""
        try:
            import tkinter as tk

            root = tk.Tk()
            root.title(window_title)
            root.configure(bg=_BG_DARK)
            root.resizable(False, False)
            root.attributes("-topmost", True)

            container = tk.Frame(root, bg=_BG_DARK, padx=20, pady=18)
            container.pack(fill="both", expand=True)

            tk.Label(
                container,
                text=heading,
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

    threading.Thread(target=_run, daemon=True, name=thread_name).start()


_dashboard_lock = threading.Lock()
_dashboard_active = False

# Màu theo mức thời gian còn lại
_LEVEL_COLORS = {"ok": _ACCENT_GREEN, "warn": _ACCENT_AMBER, "danger": _ACCENT_RED}
# Font emoji: Tk vẽ emoji một màu theo `fg`, nên luôn đặt fg sáng để nổi trên nền tối
_EMOJI_FONT_XL = ("Segoe UI Emoji", 28)
_EMOJI_FONT = ("Segoe UI Emoji", 15)


# Các bước:
# 1. Dùng _dashboard_lock đảm bảo chỉ có một cửa sổ dashboard được mở tại một thời điểm (single-instance).
# 2. Định nghĩa _run_dashboard() và khởi chạy trên luồng daemon "tray-dashboard".
def show_kid_dashboard_window(
    fetch_status_fn: Callable[[], dict[str, Any]],
    fetch_usage_fn: Callable[[], list[dict[str, Any]]],
    on_extra_time: Callable[[int], bool],
    on_wrong_block: Callable[[], None],
    on_diagnostics: Callable[[], None],
    on_open_transparency: Callable[[], None],
) -> None:
    """Mở cửa sổ "Hôm nay em đã dùng gì?" cho trẻ (single-instance, tự làm mới mỗi 5 giây).

    Cùng dữ liệu với báo cáo của phụ huynh nhưng nói bằng câu đơn giản, có hình minh họa:
    mặt cười theo thời gian còn lại, "cục pin" thời gian, biểu tượng từng nhóm ứng dụng và
    thanh dài ngắn theo số phút.

    Ví dụ Input: fetch_status_fn=get_st, fetch_usage_fn=get_us, on_extra_time=req_extra, ...
    Ví dụ Output: None
    """
    global _dashboard_active
    with _dashboard_lock:
        if _dashboard_active:
            return
        _dashboard_active = True

    # Các bước:
    # 1. Tạo cửa sổ Tkinter, hai hàng đợi updates_q và feedback_q, cùng phần tiêu đề và các thẻ thời gian/hoạt động/nút bấm.
    # 2. Định nghĩa các hàm nội bộ xử lý gửi xin thêm giờ, lấy dữ liệu nền, vẽ giao diện và bơm hàng đợi định kỳ.
    # 3. Lên lịch _pump_queues (150ms) và _auto_refresh (50ms rồi mỗi 5s), đặt vị trí góc dưới phải và chạy mainloop().
    # 4. Trong khối finally, dùng _dashboard_lock đặt lại _dashboard_active = False khi đóng cửa sổ.
    def _run_dashboard() -> None:
        """Dựng và chạy vòng lặp giao diện Tkinter trên luồng riêng."""
        global _dashboard_active
        try:
            import tkinter as tk

            root = tk.Tk()
            root.title("OpenGuard Kids — Hôm nay em đã dùng gì?")
            root.configure(bg=_BG_DARK)
            root.resizable(False, False)

            # us = None nghĩa là lần làm mới nhanh mỗi giây chỉ cập nhật đồng hồ, không vẽ lại danh sách
            updates_q: queue.Queue[tuple[dict[str, Any], list[dict[str, Any]] | None]] = (
                queue.Queue()
            )
            feedback_q: queue.Queue[tuple[str, str]] = queue.Queue()

            # Các bước:
            # 1. Tạo tk.Frame với nền _CARD_BG và viền _BORDER, đóng gói theo chiều ngang (fill="x") và trả về.
            def card(parent, **pack) -> tk.Frame:
                """Tạo thẻ nền tối có viền mảnh."""
                fr = tk.Frame(
                    parent,
                    bg=_CARD_BG,
                    padx=14,
                    pady=12,
                    highlightthickness=1,
                    highlightbackground=_BORDER,
                )
                fr.pack(fill="x", **pack)
                return fr

            # Tiêu đề: linh vật + câu hỏi + ngày
            hdr = tk.Frame(root, bg=_CARD_BG, padx=18, pady=12)
            hdr.pack(fill="x")
            tk.Label(hdr, text="🦉", bg=_CARD_BG, fg=_ACCENT_AMBER, font=_EMOJI_FONT_XL).pack(
                side="left"
            )
            title_box = tk.Frame(hdr, bg=_CARD_BG)
            title_box.pack(side="left", fill="x", expand=True, padx=(10, 0))
            tk.Label(
                title_box,
                text="Hôm nay em đã dùng gì?",
                bg=_CARD_BG,
                fg=_TEXT_MAIN,
                font=("Segoe UI", 14, "bold"),
                anchor="w",
            ).pack(fill="x")
            tk.Label(
                title_box,
                text=today_heading(),
                bg=_CARD_BG,
                fg=_TEXT_MUTED,
                font=("Segoe UI", 9),
                anchor="w",
            ).pack(fill="x")
            conn_var = tk.StringVar(master=root, value="● Đang kết nối")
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

            # Thẻ thời gian: mặt cười to + câu nói + "cục pin"
            time_card = card(body)
            time_row = tk.Frame(time_card, bg=_CARD_BG)
            time_row.pack(fill="x")
            face_var = tk.StringVar(master=root, value="🙂")
            face_lbl = tk.Label(
                time_row, textvariable=face_var, bg=_CARD_BG, fg=_ACCENT_GREEN, font=_EMOJI_FONT_XL
            )
            face_lbl.pack(side="left")
            msg_var = tk.StringVar(master=root, value="Đang xem thời gian của em...")
            msg_lbl = tk.Label(
                time_row,
                textvariable=msg_var,
                bg=_CARD_BG,
                fg=_TEXT_MAIN,
                font=("Segoe UI", 11, "bold"),
                anchor="w",
                justify="left",
                wraplength=300,
            )
            msg_lbl.pack(side="left", fill="x", expand=True, padx=(12, 0))

            bar_w, bar_h = 390, 22
            battery = tk.Canvas(
                time_card, width=bar_w + 8, height=bar_h, bg=_CARD_BG, highlightthickness=0
            )
            battery.pack(anchor="w", pady=(12, 6))
            battery.create_rectangle(1, 1, bar_w, bar_h - 1, outline=_BORDER, width=2)
            battery.create_rectangle(bar_w + 1, 7, bar_w + 6, bar_h - 7, fill=_BORDER, width=0)
            bar_fill = battery.create_rectangle(4, 4, 4, bar_h - 4, fill=_ACCENT_GREEN, width=0)
            stats_var = tk.StringVar(master=root, value="")
            tk.Label(
                time_card,
                textvariable=stats_var,
                bg=_CARD_BG,
                fg=_TEXT_MUTED,
                font=("Segoe UI", 9),
                anchor="w",
            ).pack(fill="x")

            # Thẻ hoạt động: mỗi ứng dụng một dòng có biểu tượng và thanh dài theo số phút
            usage_card = card(body, pady=(12, 0))
            u_head = tk.Frame(usage_card, bg=_CARD_BG)
            u_head.pack(fill="x", pady=(0, 6))
            tk.Label(
                u_head,
                text="🧸 Em đã dùng",
                bg=_CARD_BG,
                fg=_TEXT_MAIN,
                font=("Segoe UI", 11, "bold"),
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
            usage_list = tk.Frame(usage_card, bg=_CARD_BG)
            usage_list.pack(fill="x")

            fb_var = tk.StringVar(master=root, value="")
            fb_lbl = tk.Label(
                body,
                textvariable=fb_var,
                bg=_BG_DARK,
                fg=_ACCENT_GREEN,
                font=("Segoe UI", 9, "bold"),
                anchor="w",
                justify="left",
                wraplength=400,
            )
            fb_lbl.pack(fill="x", pady=(10, 4))

            actions = tk.Frame(body, bg=_BG_DARK)
            actions.pack(fill="x", pady=(4, 0))

            # Các bước:
            # 1. Cập nhật nhãn phản hồi sang trạng thái đang gửi yêu cầu.
            # 2. Định nghĩa _worker() gọi on_extra_time(15) trên luồng daemon và đẩy kết quả vào feedback_q.
            def _send_extra() -> None:
                """Gửi lời xin thêm 15 phút trên luồng nền và báo kết quả cho trẻ."""
                fb_var.set("Đang gửi lời xin thêm 15 phút...")
                fb_lbl.configure(fg=_ACCENT_BLUE)

                # Các bước:
                # 1. Gọi on_extra_time(15); nếu thành công thì đẩy thông báo xanh vào feedback_q, ngược lại đẩy thông báo đỏ.
                def _worker() -> None:
                    """Gọi ``on_extra_time(15)`` rồi đẩy kết quả vào hàng đợi giao diện."""
                    if on_extra_time(15):
                        feedback_q.put((_ACCENT_GREEN, "✅ Đã gửi! Bố mẹ sẽ trả lời em sớm."))
                    else:
                        feedback_q.put((_ACCENT_RED, "😕 Chưa gửi được, em thử lại sau nhé."))

                threading.Thread(target=_worker, daemon=True).start()

            # Các bước:
            # 1. Tạo tk.Button theo kiểu chính (primary) hoặc phụ và đóng gói sang trái trong thanh actions.
            def _button(text: str, command, primary: bool = False) -> None:
                """Nút hành động to, dễ bấm."""
                tk.Button(
                    actions,
                    text=text,
                    command=command,
                    bg=_ACCENT_INDIGO if primary else _CARD_BG,
                    fg="#ffffff" if primary else _TEXT_MAIN,
                    activebackground="#4f46e5" if primary else _CARD_ALT,
                    relief="flat",
                    bd=0,
                    padx=12,
                    pady=8,
                    font=("Segoe UI", 9, "bold" if primary else "normal"),
                    cursor="hand2",
                ).pack(side="left", padx=(0, 8))

            _button("⏱ Xin thêm 15 phút", _send_extra, primary=True)
            _button("🌐 Báo chặn nhầm", on_wrong_block)
            _button(
                "🩺 Kiểm tra mạng",
                lambda: threading.Thread(target=on_diagnostics, daemon=True).start(),
            )

            # Các bước:
            # 1. Định nghĩa _worker() gọi fetch_status_fn() (và fetch_usage_fn() nếu include_usage) trên luồng daemon riêng.
            def _trigger_fetch(include_usage: bool = True) -> None:
                """Lấy trạng thái (và hoạt động hôm nay nếu cần) trên luồng nền."""

                # Các bước:
                # 1. Gọi fetch_status_fn(); chỉ gọi fetch_usage_fn() khi include_usage rồi đưa kết quả vào updates_q.
                def _worker() -> None:
                    """Gọi hàm lấy dữ liệu rồi đẩy vào ``updates_q``."""
                    st = fetch_status_fn()
                    updates_q.put((st, fetch_usage_fn() if include_usage else None))

                threading.Thread(target=_worker, daemon=True).start()

            # Các bước:
            # 1. Xóa các widget cũ trong usage_list và tổng hợp dữ liệu bằng summarize_today(us).
            # 2. Hiển thị tối đa 5 ứng dụng dùng nhiều nhất kèm emoji, thanh tiến trình tỷ lệ và số phút.
            # 3. Hiển thị tóm tắt tối đa 3 trang web đã vào và dòng tóm tắt số lần bị chặn từ blocked_summary().
            def _render_usage(us: list[dict[str, Any]]) -> None:
                """Vẽ danh sách ứng dụng, trang web và số lần bị chặn."""
                for w in usage_list.winfo_children():
                    w.destroy()
                summary = summarize_today(us)
                apps = summary["apps"][:5]
                if not apps and not summary["sites"]:
                    tk.Label(
                        usage_list,
                        text="🌱 Hôm nay em chưa dùng ứng dụng nào.",
                        bg=_CARD_BG,
                        fg=_TEXT_MUTED,
                        font=("Segoe UI", 9),
                        anchor="w",
                    ).pack(fill="x", pady=4)
                longest = max((a["minutes"] for a in apps), default=1.0) or 1.0
                for app in apps:
                    row = tk.Frame(usage_list, bg=_CARD_BG)
                    row.pack(fill="x", pady=3)
                    tk.Label(
                        row, text=app["emoji"], bg=_CARD_BG, fg=_ACCENT_BLUE, font=_EMOJI_FONT
                    ).pack(side="left")
                    mid = tk.Frame(row, bg=_CARD_BG)
                    mid.pack(side="left", fill="x", expand=True, padx=(8, 8))
                    tk.Label(
                        mid,
                        text=app["name"],
                        bg=_CARD_BG,
                        fg=_TEXT_MAIN,
                        font=("Segoe UI", 9, "bold"),
                        anchor="w",
                    ).pack(fill="x")
                    track_w = 230
                    bar = tk.Canvas(mid, width=track_w, height=7, bg=_CARD_BG, highlightthickness=0)
                    bar.pack(anchor="w", pady=(2, 0))
                    bar.create_rectangle(0, 0, track_w, 7, fill="#0b1220", width=0)
                    fill_w = max(6, int(track_w * app["minutes"] / longest))
                    bar.create_rectangle(0, 0, fill_w, 7, fill=_ACCENT_BLUE, width=0)
                    tk.Label(
                        row,
                        text=format_minutes(app["minutes"]),
                        bg=_CARD_BG,
                        fg=_TEXT_MUTED,
                        font=("Segoe UI", 9),
                    ).pack(side="right")
                if summary["sites"]:
                    names = ", ".join(s["name"] for s in summary["sites"][:3])
                    more = len(summary["sites"]) - 3
                    tail = f" và {more} trang khác" if more > 0 else ""
                    tk.Label(
                        usage_list,
                        text=f"🌐 Em đã vào {len(summary['sites'])} trang web: {names}{tail}",
                        bg=_CARD_BG,
                        fg=_TEXT_MAIN,
                        font=("Segoe UI", 9),
                        anchor="w",
                        justify="left",
                        wraplength=380,
                    ).pack(fill="x", pady=(8, 0))
                tk.Label(
                    usage_list,
                    text=blocked_summary(summary["blocked_count"]),
                    bg=_CARD_BG,
                    fg=_ACCENT_AMBER if summary["blocked_count"] else _ACCENT_GREEN,
                    font=("Segoe UI", 9),
                    anchor="w",
                    justify="left",
                    wraplength=380,
                ).pack(fill="x", pady=(8, 0))

            # Các bước:
            # 1. Nếu st rỗng, hiển thị trạng thái đang kết nối và thoát sớm.
            # 2. Cập nhật nhãn kết nối (Đang khóa / Đang bảo vệ / Mất mạng) và màu tương ứng.
            # 3. Gọi time_left_message() để cập nhật mặt cười, câu thông báo, thanh pin thời lượng và thống kê đã dùng/còn lại.
            def _render_status(st: dict[str, Any]) -> None:
                """Cập nhật mặt cười, câu nói, cục pin và nhãn kết nối."""
                if not st:
                    conn_var.set("● Đang kết nối")
                    conn_lbl.configure(fg=_ACCENT_AMBER)
                    face_var.set("🤔")
                    msg_var.set("Chưa liên lạc được với OpenGuard, em đợi chút nhé.")
                    return
                if st.get("is_locked"):
                    conn_var.set("● Đang khóa")
                    conn_lbl.configure(fg=_ACCENT_RED)
                elif bool(st.get("online", st.get("is_online", False))):
                    conn_var.set("● Đang bảo vệ")
                    conn_lbl.configure(fg=_ACCENT_GREEN)
                else:
                    conn_var.set("● Mất mạng")
                    conn_lbl.configure(fg=_ACCENT_AMBER)

                used_sec = status_seconds(st, "quota_used")
                rem_sec = status_seconds(st, "quota_remaining")
                used_min = used_sec / 60.0
                rem_min = rem_sec / 60.0
                face, text, level = time_left_message(
                    rem_min,
                    bool(st.get("is_locked")),
                    str(st.get("lock_reason") or ""),
                    with_seconds=True,
                )
                color = _LEVEL_COLORS[level]
                face_var.set(face)
                face_lbl.configure(fg=color)
                msg_var.set(text)
                msg_lbl.configure(fg=color if level != "ok" else _TEXT_MAIN)
                total = max(1.0, used_min + rem_min)
                ratio = 0.0 if st.get("is_locked") else min(1.0, max(0.0, rem_min / total))
                battery.coords(bar_fill, 4, 4, 4 + max(0, int((bar_w - 7) * ratio)), bar_h - 4)
                battery.itemconfig(bar_fill, fill=color)
                stats_var.set(
                    f"🔋 Đã dùng {format_seconds(used_sec)} · Còn {format_seconds(rem_sec)}"
                )

            # Các bước:
            # 1. Lấy hết thông báo phản hồi trong feedback_q để cập nhật fb_lbl và fb_var.
            # 2. Lấy hết dữ liệu trong updates_q để gọi _render_status() và _render_usage().
            # 3. Lên lịch gọi lại chính _pump_queues sau 150ms.
            def _pump_queues() -> None:
                """Đọc hàng đợi và làm mới giao diện mỗi 150ms (chỉ luồng Tk được vẽ)."""
                while not feedback_q.empty():
                    color, text = feedback_q.get_nowait()
                    fb_lbl.configure(fg=color)
                    fb_var.set(text)
                while not updates_q.empty():
                    st, us = updates_q.get_nowait()
                    _render_status(st or {})
                    if us is not None:
                        _render_usage(us)
                root.after(150, _pump_queues)

            # Các bước:
            # 1. Gọi _trigger_fetch() để tải dữ liệu mới (kèm danh sách hoạt động).
            # 2. Lên lịch gọi lại _auto_refresh sau 5000ms.
            def _auto_refresh() -> None:
                """Tự lấy dữ liệu hoạt động mới mỗi 5 giây."""
                _trigger_fetch()
                root.after(5000, _auto_refresh)

            # Các bước:
            # 1. Gọi _trigger_fetch(include_usage=False) chỉ để cập nhật đồng hồ đếm giờ.
            # 2. Lên lịch gọi lại _tick_clock sau 1000ms.
            def _tick_clock() -> None:
                """Làm mới thời gian còn lại mỗi giây để hiển thị giây chạy."""
                _trigger_fetch(include_usage=False)
                root.after(1000, _tick_clock)

            root.after(100, _pump_queues)
            root.after(50, _auto_refresh)
            root.after(1050, _tick_clock)

            # Chỉ đặt vị trí, không cố định kích thước: cửa sổ tự cao lên khi dữ liệu về
            root.update_idletasks()
            w, expected_h = 460, 640
            x = max(20, root.winfo_screenwidth() - w - 28)
            y = max(20, root.winfo_screenheight() - expected_h - 68)
            root.geometry(f"+{x}+{y}")
            root.mainloop()
        except Exception as exc:
            logger.debug("Lỗi cửa sổ 'Hôm nay em đã dùng gì' của Tray: %s", exc)
        finally:
            with _dashboard_lock:
                _dashboard_active = False

    threading.Thread(target=_run_dashboard, daemon=True, name="tray-dashboard").start()


_reward_window_lock = threading.Lock()
_reward_window_active = False
_REWARD_LEVEL_COLORS = {
    "ok": _ACCENT_GREEN,
    "warn": _ACCENT_AMBER,
    "danger": _ACCENT_RED,
    "muted": _TEXT_MUTED,
}
_REWARD_CONFIRM = {
    "decline": "Em chắc chắn từ chối nhiệm vụ này?",
    "skip": "Em chắc chắn bỏ qua nhiệm vụ này?",
    "complete": "Em đã làm xong thật chưa? Bố mẹ sẽ kiểm tra rồi duyệt thưởng.",
}
_REWARD_DONE_TEXT = {
    "accept": "Cố lên nhé! Làm xong thì bấm “Hoàn thành”.",
    "decline": "Đã báo bố mẹ là em từ chối nhiệm vụ.",
    "skip": "Đã báo bố mẹ là em bỏ qua nhiệm vụ.",
    "complete": "Đã gửi cho bố mẹ duyệt. Được duyệt là máy tự cộng giờ.",
}


# Các bước:
# 1. Chỉ cho mở một cửa sổ "Nhiệm vụ của em" tại một thời điểm.
# 2. Dựng layout cân đối (header, danh sách cuộn tự ẩn scrollbar, footer) thẳng mép trái/phải.
# 3. Căn trạng thái bên trái và nút đồng kích thước bên phải trong từng thẻ; confirm modal tối.
def show_reward_tasks_window(
    fetch_fn: Callable[[], dict[str, Any]],
    action_fn: Callable[[str, str], tuple[bool, str]],
) -> None:
    """Cửa sổ "Nhiệm vụ của em": lịch sử nhiệm vụ bố mẹ giao, trạng thái và nút Làm/Từ chối/
    Hoàn thành/Bỏ qua.

    Ví dụ Input: fetch_fn=lambda: {"items": [...], "online": True},
        action_fn=lambda task_id, action: (True, "")
    Ví dụ Output: None
    """
    global _reward_window_active
    with _reward_window_lock:
        if _reward_window_active:
            return
        _reward_window_active = True

    from agent.tray.kid_text import reward_status_label, reward_task_buttons

    def _run() -> None:
        global _reward_window_active
        try:
            import tkinter as tk
            from tkinter import ttk

            pad_x = 18
            win_w, win_h = 480, 580

            root = tk.Tk()
            root.title("OpenGuard Kids — Nhiệm vụ của em")
            root.configure(bg=_BG_DARK)
            root.attributes("-topmost", True)
            root.minsize(440, 440)
            sx = max(20, (root.winfo_screenwidth() - win_w) // 2)
            sy = max(20, (root.winfo_screenheight() - win_h) // 2)
            root.geometry(f"{win_w}x{win_h}+{sx}+{sy}")

            style = ttk.Style(root)
            try:
                style.theme_use("clam")
            except tk.TclError:
                pass
            style.configure(
                "Reward.Vertical.TScrollbar",
                background=_CARD_ALT,
                troughcolor=_BG_DARK,
                bordercolor=_BG_DARK,
                arrowcolor=_TEXT_MUTED,
                darkcolor=_CARD_ALT,
                lightcolor=_CARD_ALT,
                relief="flat",
                width=9,
            )
            style.map("Reward.Vertical.TScrollbar", background=[("active", _BORDER)])

            def _make_button(
                parent: Any,
                text: str,
                command: Callable[[], None],
                *,
                primary: bool = False,
                width: int = 10,
            ) -> Any:
                border_col = _ACCENT_INDIGO if primary else _BORDER
                bg_col = _ACCENT_INDIGO if primary else _CARD_ALT
                active_bg = "#4f46e5" if primary else "#334155"
                wrap = tk.Frame(parent, bg=border_col, padx=1, pady=1)
                tk.Button(
                    wrap,
                    text=text,
                    command=command,
                    bg=bg_col,
                    fg="#ffffff" if primary else _TEXT_MAIN,
                    activebackground=active_bg,
                    activeforeground="#ffffff",
                    relief="flat",
                    bd=0,
                    highlightthickness=0,
                    takefocus=0,
                    width=max(width, len(text) + 2),
                    pady=4,
                    font=("Segoe UI", 9, "bold"),
                    cursor="hand2",
                ).pack()
                return wrap

            def _ask_confirm(question: str) -> bool:
                confirmed = {"ok": False}
                dlg = tk.Toplevel(root)
                dlg.title("Xác nhận")
                dlg.configure(bg=_BG_DARK)
                dlg.resizable(False, False)
                dlg.attributes("-topmost", True)
                dlg.transient(root)
                dlg.grab_set()

                box = tk.Frame(dlg, bg=_BG_DARK, padx=20, pady=18)
                box.pack(fill="both", expand=True)
                tk.Label(
                    box,
                    text="Xác nhận thao tác",
                    bg=_BG_DARK,
                    fg=_TEXT_MAIN,
                    font=("Segoe UI", 11, "bold"),
                    anchor="w",
                    padx=0,
                    pady=0,
                ).pack(fill="x")
                tk.Label(
                    box,
                    text=question,
                    bg=_BG_DARK,
                    fg=_TEXT_MUTED,
                    font=("Segoe UI", 9),
                    anchor="w",
                    justify="left",
                    wraplength=310,
                    padx=0,
                    pady=0,
                ).pack(fill="x", pady=(8, 16))

                btn_bar = tk.Frame(box, bg=_BG_DARK)
                btn_bar.pack(fill="x")

                def _choose(val: bool) -> None:
                    confirmed["ok"] = val
                    dlg.destroy()

                _make_button(btn_bar, "Xác nhận", lambda: _choose(True), primary=True).pack(
                    side="right"
                )
                _make_button(btn_bar, "Thôi", lambda: _choose(False)).pack(
                    side="right", padx=(0, 8)
                )
                dlg.bind("<Escape>", lambda _e: _choose(False))
                dlg.protocol("WM_DELETE_WINDOW", lambda: _choose(False))

                dlg.update_idletasks()
                dw = max(350, dlg.winfo_reqwidth())
                dh = max(140, dlg.winfo_reqheight())
                dx = root.winfo_rootx() + max(0, (root.winfo_width() - dw) // 2)
                dy = root.winfo_rooty() + max(0, (root.winfo_height() - dh) // 2)
                dlg.geometry(f"{dw}x{dh}+{dx}+{dy}")
                root.wait_window(dlg)
                return confirmed["ok"]

            # Header cố định đồng bộ với Mini Dashboard
            hdr = tk.Frame(root, bg=_CARD_BG, padx=pad_x, pady=14)
            hdr.pack(fill="x")
            title_row = tk.Frame(hdr, bg=_CARD_BG)
            title_row.pack(fill="x")
            tk.Label(
                title_row,
                text="🎯",
                bg=_CARD_BG,
                fg=_ACCENT_BLUE,
                font=("Segoe UI Emoji", 13),
                padx=0,
                pady=0,
            ).pack(side="left")
            tk.Label(
                title_row,
                text="Nhiệm vụ của em",
                bg=_CARD_BG,
                fg=_TEXT_MAIN,
                font=("Segoe UI", 13, "bold"),
                anchor="w",
                padx=0,
                pady=0,
            ).pack(side="left", padx=(8, 0))
            info = tk.Label(
                hdr,
                text="",
                bg=_CARD_BG,
                fg=_TEXT_MUTED,
                font=("Segoe UI", 9),
                anchor="w",
                justify="left",
                wraplength=win_w - pad_x * 2,
                padx=0,
                pady=0,
            )
            info.pack(fill="x", pady=(6, 0))
            tk.Frame(root, bg=_BORDER, height=1).pack(fill="x")

            # Thân cuộn co giãn khít theo chiều ngang cửa sổ, tự ẩn scrollbar nếu chưa cần cuộn
            outer = tk.Frame(root, bg=_BG_DARK, padx=pad_x, pady=12)
            outer.pack(fill="both", expand=True)
            canvas = tk.Canvas(outer, bg=_BG_DARK, highlightthickness=0, bd=0)
            bar = ttk.Scrollbar(
                outer,
                orient="vertical",
                command=canvas.yview,
                style="Reward.Vertical.TScrollbar",
            )
            body = tk.Frame(canvas, bg=_BG_DARK)
            body_win = canvas.create_window(
                (0, 0), window=body, anchor="nw", width=win_w - pad_x * 2
            )
            wrap_targets: list[tuple[Any, int]] = []
            scroll_visible = {"shown": False}

            def _on_yscroll(lo: str, hi: str) -> None:
                bar.set(lo, hi)
                need_bar = float(lo) > 0.001 or float(hi) < 0.999
                if need_bar and not scroll_visible["shown"]:
                    bar.pack(side="right", fill="y", padx=(8, 0))
                    scroll_visible["shown"] = True
                elif not need_bar and scroll_visible["shown"]:
                    bar.pack_forget()
                    scroll_visible["shown"] = False

            def _sync_wrap(canvas_w: int) -> None:
                info.configure(wraplength=max(240, root.winfo_width() - pad_x * 2))
                for lbl, reserve in list(wrap_targets):
                    if lbl.winfo_exists():
                        lbl.configure(wraplength=max(160, canvas_w - reserve))

            def _on_body_cfg(_e: Any) -> None:
                canvas.configure(scrollregion=canvas.bbox("all"))

            def _on_canvas_cfg(ev: Any) -> None:
                if ev.width > 40:
                    canvas.itemconfigure(body_win, width=ev.width)
                    _sync_wrap(ev.width)

            body.bind("<Configure>", _on_body_cfg)
            canvas.bind("<Configure>", _on_canvas_cfg)
            canvas.configure(yscrollcommand=_on_yscroll)
            canvas.pack(side="left", fill="both", expand=True)

            def _on_mousewheel(ev: Any) -> None:
                if scroll_visible["shown"]:
                    canvas.yview_scroll(int(-ev.delta / 120), "units")

            root.bind("<MouseWheel>", _on_mousewheel)

            tk.Frame(root, bg=_BORDER, height=1).pack(fill="x")
            footer = tk.Frame(root, bg=_CARD_BG, padx=pad_x, pady=12)
            footer.pack(fill="x")
            count_lbl = tk.Label(
                footer,
                text="",
                bg=_CARD_BG,
                fg=_TEXT_MUTED,
                font=("Segoe UI", 9),
                anchor="w",
                padx=0,
                pady=0,
            )
            count_lbl.pack(side="left")

            def _draw_snapshot(
                snap: dict[str, Any], status_override: tuple[str, str] | None = None
            ) -> None:
                wrap_targets.clear()
                for child in body.winfo_children():
                    child.destroy()

                items = list(snap.get("items") or [])
                if status_override is not None:
                    info.configure(text=status_override[0], fg=status_override[1])
                elif not snap.get("online"):
                    info.configure(
                        text=(
                            "📡 Chưa lấy được danh sách từ máy chủ của bố mẹ. "
                            "Em bấm “Tải lại” sau nhé."
                        ),
                        fg=_ACCENT_AMBER,
                    )
                else:
                    info.configure(
                        text=(
                            "Bấm “Làm” để nhận nhiệm vụ. Làm xong bấm “Hoàn thành” "
                            "để bố mẹ duyệt thưởng giờ."
                        ),
                        fg=_TEXT_MUTED,
                    )

                count_lbl.configure(text=f"{len(items)} nhiệm vụ" if items else "")

                cur_w = max(360, canvas.winfo_width() or (win_w - pad_x * 2))
                if not items:
                    empty_card = tk.Frame(
                        body,
                        bg=_CARD_BG,
                        padx=14,
                        pady=24,
                        highlightthickness=1,
                        highlightbackground=_BORDER,
                    )
                    empty_card.pack(fill="x", pady=(0, 8))
                    tk.Label(
                        empty_card,
                        text="Chưa có nhiệm vụ nào.",
                        bg=_CARD_BG,
                        fg=_TEXT_MUTED,
                        font=("Segoe UI", 10),
                        anchor="center",
                        padx=0,
                        pady=0,
                    ).pack(fill="x")
                    return

                for idx_card, task in enumerate(items):
                    card = tk.Frame(
                        body,
                        bg=_CARD_BG,
                        padx=14,
                        pady=12,
                        highlightthickness=1,
                        highlightbackground=_BORDER,
                    )
                    card.pack(fill="x", pady=(0, 10 if idx_card < len(items) - 1 else 0))

                    # Hàng trên: Tên nhiệm vụ (trái) + badge phút thưởng (phải)
                    top = tk.Frame(card, bg=_CARD_BG)
                    top.pack(fill="x")
                    title_lbl = tk.Label(
                        top,
                        text=str(task.get("title") or ""),
                        bg=_CARD_BG,
                        fg=_TEXT_MAIN,
                        font=("Segoe UI", 10, "bold"),
                        anchor="w",
                        justify="left",
                        wraplength=max(180, cur_w - 135),
                        padx=0,
                        pady=0,
                    )
                    title_lbl.pack(side="left", fill="x", expand=True)
                    wrap_targets.append((title_lbl, 135))

                    badge = tk.Frame(
                        top,
                        bg=_CARD_ALT,
                        padx=9,
                        pady=2,
                        highlightthickness=1,
                        highlightbackground=_BORDER,
                    )
                    badge.pack(side="right", padx=(10, 0))
                    tk.Label(
                        badge,
                        text=f"🎁 +{int(task.get('reward_minutes') or 0)} phút",
                        bg=_CARD_ALT,
                        fg=_ACCENT_BLUE,
                        font=("Segoe UI", 9, "bold"),
                        padx=0,
                        pady=0,
                    ).pack()

                    if task.get("description"):
                        desc_lbl = tk.Label(
                            card,
                            text=str(task["description"]),
                            bg=_CARD_BG,
                            fg=_TEXT_MUTED,
                            font=("Segoe UI", 9),
                            anchor="w",
                            justify="left",
                            wraplength=max(200, cur_w - 32),
                            padx=0,
                            pady=0,
                        )
                        desc_lbl.pack(fill="x", pady=(5, 0))
                        wrap_targets.append((desc_lbl, 32))

                    if task.get("parent_note"):
                        note_lbl = tk.Label(
                            card,
                            text=f"💬 Bố mẹ: {task['parent_note']}",
                            bg=_CARD_BG,
                            fg=_TEXT_MUTED,
                            font=("Segoe UI", 9),
                            anchor="w",
                            justify="left",
                            wraplength=max(200, cur_w - 32),
                            padx=0,
                            pady=0,
                        )
                        note_lbl.pack(fill="x", pady=(5, 0))
                        wrap_targets.append((note_lbl, 32))

                    # Hàng dưới: Trạng thái (trái) thẳng hàng ngang với các nút (phải)
                    buttons = reward_task_buttons(task)
                    text, level = reward_status_label(task)
                    status_col = _REWARD_LEVEL_COLORS.get(level, _TEXT_MUTED)

                    if buttons:
                        tk.Frame(card, bg=_BORDER, height=1).pack(fill="x", pady=(10, 9))
                    bottom = tk.Frame(card, bg=_CARD_BG)
                    bottom.pack(fill="x", pady=(0 if buttons else 8, 0))

                    status_reserve = 225 if buttons else 32
                    status_lbl = tk.Label(
                        bottom,
                        text=text,
                        bg=_CARD_BG,
                        fg=status_col,
                        font=("Segoe UI", 9, "bold"),
                        anchor="w",
                        justify="left",
                        wraplength=max(150, cur_w - status_reserve),
                        padx=0,
                        pady=0,
                    )
                    status_lbl.pack(side="left", fill="x", expand=True)
                    wrap_targets.append((status_lbl, status_reserve))

                    if buttons:
                        btn_group = tk.Frame(bottom, bg=_CARD_BG)
                        btn_group.pack(side="right", padx=(10, 0))
                        # Đặt nút chính bên phải cùng (ví dụ [Từ chối] [Làm]) giống thanh footer
                        ordered = list(reversed(list(enumerate(buttons))))
                        for pos, (orig_idx, (label, action)) in enumerate(ordered):
                            is_primary = orig_idx == 0
                            _make_button(
                                btn_group,
                                label,
                                lambda t=task, a=action: _do(t, a),
                                primary=is_primary,
                                width=10,
                            ).pack(side="left", padx=(0 if pos == 0 else 8, 0))

            def _safe_fetch() -> dict[str, Any]:
                try:
                    return fetch_fn() or {}
                except Exception as exc:  # noqa: BLE001
                    logger.debug("Lỗi lấy danh sách nhiệm vụ: %s", exc)
                    return {"items": [], "online": False}

            def _run_async_render(
                work_fn: Callable[[], tuple[dict[str, Any], tuple[str, str] | None]],
                thread_name: str,
            ) -> None:
                def _bg() -> None:
                    snap, override = work_fn()

                    def _after() -> None:
                        try:
                            if root.winfo_exists():
                                _draw_snapshot(snap, status_override=override)
                        except tk.TclError:
                            pass

                    try:
                        root.after(0, _after)
                    except tk.TclError:
                        pass

                threading.Thread(target=_bg, daemon=True, name=thread_name).start()

            def _refresh(status_override: tuple[str, str] | None = None) -> None:
                info.configure(text="⏳ Đang tải danh sách nhiệm vụ...", fg=_ACCENT_BLUE)
                _run_async_render(
                    lambda: (_safe_fetch(), status_override), "tray-reward-refresh"
                )

            def _do(task: dict[str, Any], action: str) -> None:
                question = _REWARD_CONFIRM.get(action)
                if question and not _ask_confirm(question):
                    return
                info.configure(text="⏳ Đang gửi cho bố mẹ...", fg=_ACCENT_BLUE)

                def _work() -> tuple[dict[str, Any], tuple[str, str]]:
                    ok, err = action_fn(str(task.get("id")), action)
                    msg = _REWARD_DONE_TEXT.get(action, "Đã gửi.") if ok else f"⚠️ {err}"
                    return _safe_fetch(), (msg, _ACCENT_GREEN if ok else _ACCENT_RED)

                _run_async_render(_work, "tray-reward-action")

            _make_button(footer, "Đóng", root.destroy, primary=True, width=10).pack(side="right")
            _make_button(footer, "Tải lại", _refresh, width=10).pack(
                side="right", padx=(0, 8)
            )

            _draw_snapshot(_safe_fetch())
            root.mainloop()
        except Exception as exc:  # noqa: BLE001
            logger.debug("Lỗi mở cửa sổ nhiệm vụ: %s", exc)
        finally:
            with _reward_window_lock:
                _reward_window_active = False

    threading.Thread(target=_run, daemon=True, name="tray-rewards").start()
