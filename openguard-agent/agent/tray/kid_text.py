"""Câu chữ và hình minh họa dành cho trẻ (đề bài F3/NT4: "ngôn ngữ đơn giản và hình ảnh").

Mọi chữ trẻ nhìn thấy trên Tray (cửa sổ "Hôm nay em đã dùng gì?", thông báo, hộp thoại) và
trang minh bạch đều lấy từ đây để giọng văn thống nhất: tiếng Việt, câu ngắn, xưng "em", mỗi ý
có một biểu tượng (emoji) minh họa. Hàm thuần (không gọi Tkinter) để kiểm thử được.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from agent.core.app_display import resolve_local_display_name

# Biểu tượng theo nhóm ứng dụng: trẻ nhận ra nhanh hơn đọc tên
_APP_GROUP_EMOJI: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "🎮",
        (
            "solitaire",
            "minecraft",
            "roblox",
            "steam",
            "dota",
            "valorant",
            "league",
            "riot",
            "epicgames",
            "genshin",
            "fortnite",
            "game",
            "xbox",
            "candy",
            "pubg",
        ),
    ),
    (
        "🌐",
        ("chrome", "msedge", "firefox", "opera", "brave", "browser", "iexplore", "coccoc"),
    ),
    ("🎬", ("vlc", "netflix", "youtube", "wmplayer", "video", "movies", "tiktok", "spotify")),
    ("💬", ("zalo", "discord", "messenger", "telegram", "skype", "whatsapp", "facebook")),
    ("🎨", ("mspaint", "paint", "photoshop", "krita", "canva")),
    (
        "📚",
        (
            "winword",
            "excel",
            "powerpnt",
            "onenote",
            "teams",
            "zoom",
            "notepad",
            "calc",
            "acrobat",
            "geogebra",
            "scratch",
            "code",
        ),
    ),
)
_DEFAULT_APP_EMOJI = "🧩"
_SITE_EMOJI = "🌐"
_BLOCKED_EMOJI = "🚫"

# Tên nhóm nội dung bị chặn, nói theo cách trẻ hiểu
_CATEGORY_VI = {
    "social_media": "mạng xã hội",
    "gaming": "trò chơi trực tuyến",
    "inappropriate": "nội dung không phù hợp với em",
    "entertainment": "giải trí",
    "uncategorized": "chưa được bố mẹ cho phép",
    "education": "nội dung học tập",
}

# Tên tham số phân trang trên URL trang minh bạch -> khóa dữ liệu tương ứng
_PAGE_QUERY = (("sites_page", "sites"), ("blocked_page", "blocked"), ("policy_page", "policy"))

# Lý do khóa máy -> (emoji, câu giải thích)
_LOCK_REASON_VI = {
    "quota_exceeded": ("🌙", "Hôm nay em dùng hết giờ rồi. Mai mình gặp lại nhé!"),
    "outside_weekly_schedule": ("🛏️", "Bây giờ là giờ nghỉ, chưa tới giờ dùng máy."),
    "lock_now": ("🔒", "Bố mẹ vừa tạm khóa máy."),
    "parent_lock": ("🔒", "Bố mẹ vừa tạm khóa máy."),
    "clock_tamper": ("⏰", "Đồng hồ máy bị đổi bất thường nên máy tạm khóa."),
}


# Các bước:
# 1. Chuyển process_name sang chữ thường.
# 2. Duyệt _APP_GROUP_EMOJI; nếu tên tiến trình chứa từ khóa của nhóm nào thì trả về emoji của nhóm đó.
# 3. Nếu không khớp nhóm nào, trả về _DEFAULT_APP_EMOJI.
def app_emoji(process_name: str) -> str:
    """Biểu tượng minh họa cho một ứng dụng theo tên tiến trình.

    Ví dụ Input: process_name="Solitaire.exe"
    Ví dụ Output: "🎮"
    """
    low = (process_name or "").lower()
    for emoji, keys in _APP_GROUP_EMOJI:
        if any(k in low for k in keys):
            return emoji
    return _DEFAULT_APP_EMOJI


# Các bước:
# 1. Làm tròn số phút không âm thành số nguyên total.
# 2. Nếu total == 0, trả về "chưa tới 1 phút" (nếu minutes > 0) hoặc "0 phút".
# 3. Tách total thành giờ và phút bằng divmod(total, 60) và định dạng chuỗi tiếng Việt phù hợp.
def format_minutes(minutes: float) -> str:
    """Đọc số phút theo cách tự nhiên cho trẻ.

    Ví dụ Input: minutes=75
    Ví dụ Output: "1 giờ 15 phút"
    """
    total = int(round(max(0.0, float(minutes or 0))))
    if total == 0:
        return "chưa tới 1 phút" if minutes and minutes > 0 else "0 phút"
    hours, mins = divmod(total, 60)
    if hours and mins:
        return f"{hours} giờ {mins} phút"
    if hours:
        return f"{hours} giờ"
    return f"{mins} phút"


# Các bước:
# 1. Làm tròn số giây không âm thành số nguyên total.
# 2. Tách total thành giờ, phút, giây bằng divmod.
# 3. Chỉ hiện giờ/phút khi có giá trị lớn hơn; luôn hiện giây để đồng hồ nhìn thấy "chạy".
def format_seconds(seconds: float) -> str:
    """Đọc thời lượng đến từng giây theo cách tự nhiên cho trẻ.

    Ví dụ Input: seconds=4530
    Ví dụ Output: "1 giờ 15 phút 30 giây"
    """
    total = int(round(max(0.0, float(seconds or 0))))
    hours, rest = divmod(total, 3600)
    mins, secs = divmod(rest, 60)
    parts: list[str] = []
    if hours:
        parts.append(f"{hours} giờ")
    if hours or mins:
        parts.append(f"{mins} phút")
    parts.append(f"{secs} giây")
    return " ".join(parts)


# Các bước:
# 1. Ưu tiên khóa `<name>_sec` (chính xác đến giây) trong status.
# 2. Nếu không có, quy đổi từ khóa `<name>_min` (phút) sang giây.
def status_seconds(status: dict, name: str) -> float:
    """Lấy số giây của ``quota_remaining`` / ``quota_used`` từ dữ liệu ``/status``.

    Ví dụ Input: status={"quota_remaining_sec": 125, "quota_remaining_min": 2.1}, name="quota_remaining"
    Ví dụ Output: 125.0
    """
    raw_sec = status.get(f"{name}_sec")
    if raw_sec is not None:
        return max(0.0, float(raw_sec or 0))
    return max(0.0, float(status.get(f"{name}_min", 0) or 0) * 60.0)


# Các bước:
# 1. Nếu is_locked là True, tra lý do trong _LOCK_REASON_VI và trả về bộ (emoji, text, "danger").
# 2. Định dạng remaining_min qua format_minutes() (hoặc format_seconds() khi with_seconds=True).
# 3. Trả về mức "danger" nếu <= 10 phút, "warn" nếu <= 25 phút, ngược lại trả về mức "ok".
def time_left_message(
    remaining_min: float,
    is_locked: bool = False,
    lock_reason: str = "",
    with_seconds: bool = False,
) -> tuple[str, str, str]:
    """Câu báo thời gian còn lại kèm mặt cười và mức màu (ok / warn / danger).

    Ví dụ Input: remaining_min=8, is_locked=False
    Ví dụ Output: ("⏰", "Chỉ còn 8 phút! Em lưu bài lại nhé.", "danger")
    """
    if is_locked:
        emoji, text = _LOCK_REASON_VI.get(lock_reason or "", ("🔒", "Máy đang tạm khóa."))
        return emoji, text, "danger"
    left = format_seconds(remaining_min * 60.0) if with_seconds else format_minutes(remaining_min)
    if remaining_min <= 10:
        return "⏰", f"Chỉ còn {left}! Em lưu bài lại nhé.", "danger"
    if remaining_min <= 25:
        return "🙂", f"Còn {left} nữa thôi, em sắp xếp thời gian nhé.", "warn"
    return "😊", f"Em còn {left} để dùng máy hôm nay.", "ok"


# Các bước:
# 1. Khởi tạo các bộ gom apps, sites và blocked.
# 2. Duyệt từng mục trong items: phân loại app_start/app_stop/app_usage để cộng phút dùng app, domain_query để đếm lượt web, và blocked_app/blocked_domain để đếm mục bị chặn.
# 3. Sắp xếp danh sách apps (lọc minutes > 0), sites và blocked theo thứ tự giảm dần.
# 4. Tính tổng blocked_count và total_minutes rồi trả về dict tóm tắt.
def summarize_today(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Gộp dữ liệu ``/today-usage`` thành các dòng dễ hiểu cho trẻ.

    Gộp app_start/app_stop cùng ứng dụng; trang web chỉ tính lượt; mục bị chặn tách riêng.

    Ví dụ Input: [{"type": "app_stop", "subject": "chrome.exe", "total_sec": 600, "cnt": 1}]
    Ví dụ Output: {"apps": [{"emoji": "🌐", "name": "Google Chrome", "minutes": 10.0}],
                   "sites": [], "blocked": [], "blocked_count": 0, "total_minutes": 10.0}
    """
    apps: dict[str, dict[str, Any]] = {}
    sites: dict[str, int] = {}
    blocked: dict[str, dict[str, Any]] = {}
    for it in items or []:
        etype = str(it.get("type") or "")
        subject = str(it.get("subject") or "").strip()
        if not subject:
            continue
        secs = int(it.get("total_sec") or 0)
        cnt = int(it.get("cnt") or 0)
        if etype in ("app_start", "app_stop", "app_usage"):
            row = apps.setdefault(
                subject.lower(),
                {
                    "emoji": app_emoji(subject),
                    "name": resolve_local_display_name(subject),
                    "subject": subject,
                    "minutes": 0.0,
                },
            )
            row["minutes"] += secs / 60.0
        elif etype == "domain_query":
            sites[subject.lower()] = sites.get(subject.lower(), 0) + cnt
        elif etype in ("blocked_app", "blocked_domain"):
            name = resolve_local_display_name(subject) if etype == "blocked_app" else subject
            row = blocked.setdefault(
                f"{etype}:{subject.lower()}",
                {"emoji": _BLOCKED_EMOJI, "name": name, "subject": subject, "count": 0},
            )
            row["count"] += max(cnt, 1)

    app_rows = sorted(
        (dict(r, minutes=round(r["minutes"], 1)) for r in apps.values() if r["minutes"] > 0),
        key=lambda r: r["minutes"],
        reverse=True,
    )
    site_rows = [
        {"emoji": _SITE_EMOJI, "name": name, "count": n}
        for name, n in sorted(sites.items(), key=lambda kv: kv[1], reverse=True)
    ]
    blocked_rows = sorted(blocked.values(), key=lambda r: r["count"], reverse=True)
    return {
        "apps": app_rows,
        "sites": site_rows,
        "blocked": blocked_rows,
        "blocked_count": sum(r["count"] for r in blocked_rows),
        "total_minutes": round(sum(r["minutes"] for r in app_rows), 1),
    }


# Các bước:
# 1. Nếu count <= 0, trả về câu khen ngợi chưa có gì bị chặn.
# 2. Ngược lại, trả về câu thông báo nhẹ nhàng kèm số lần bị chặn hôm nay.
def blocked_summary(count: int) -> str:
    """Câu tóm tắt số lần bị chặn, giọng nhẹ nhàng.

    Ví dụ Input: count=2
    Ví dụ Output: "🛡️ Hôm nay có 2 lần trang web hoặc ứng dụng bị chặn để giữ an toàn cho em."
    """
    if count <= 0:
        return "🌟 Hôm nay chưa có gì bị chặn. Em giỏi lắm!"
    return f"🛡️ Hôm nay có {count} lần trang web hoặc ứng dụng bị chặn để giữ an toàn cho em."


# Các bước:
# 1. Nếu count <= 0, trả về câu khen ngợi từ trước tới nay chưa có gì bị chặn.
# 2. Ngược lại, trả về câu thông báo nhẹ nhàng kèm tổng số lần bị chặn trong lịch sử.
def blocked_history_summary(count: int) -> str:
    """Câu tóm tắt số lần bị chặn trong toàn bộ lịch sử, giọng nhẹ nhàng.

    Ví dụ Input: count=24
    Ví dụ Output: "🛡️ Từ trước tới nay có 24 lần trang web hoặc ứng dụng bị chặn để giữ an toàn cho em."
    """
    if count <= 0:
        return "🌟 Từ trước tới nay chưa có gì bị chặn. Em giỏi lắm!"
    return (
        f"🛡️ Từ trước tới nay có {count} lần trang web hoặc ứng dụng bị chặn "
        "để giữ an toàn cho em."
    )


# Các bước:
# 1. Import hàm summarize_policy_change từ agent.shared_utils.policy_history.
# 2. Gọi hàm này với old, new và app_name_resolver=resolve_local_display_name rồi trả về kết quả.
def summarize_policy_change(
    old: dict[str, Any] | None, new: dict[str, Any] | None
) -> list[tuple[str, str]]:
    """Đổi hai phiên bản policy thành các câu dễ hiểu cho trẻ (icon, câu)."""
    from agent.shared_utils.policy_history import summarize_policy_change as _shared_summarize

    return _shared_summarize(old, new, app_name_resolver=resolve_local_display_name)


# Các bước:
# 1. Tính tổng số trang pages và giới hạn trang hiện tại page trong [1, pages]; trả về "" nếu pages <= 1.
# 2. Định nghĩa hàm nội bộ link(target) để dựng query string giữ nguyên token và trang của các mục khác.
# 3. Dựng HTML cho nút Trước, nhãn Trang X/Y và nút Sau, rồi bọc trong thẻ <nav class='pager'>.
def _pager_html(query_name: str, section: dict[str, Any], history: dict[str, Any]) -> str:
    """Dựng thanh chuyển trang, giữ nguyên token và số trang của các mục khác.

    Ví dụ Input: query_name="sites_page", section={"page": 2, "pages": 3}, history={...}
    Ví dụ Output: "<nav class='pager'>...Trang 2/3...</nav>"
    """
    from html import escape

    pages = max(1, int(section.get("pages") or 1))
    page = min(max(1, int(section.get("page") or 1)), pages)
    if pages <= 1:
        return ""

    # Các bước:
    # 1. Thêm token vào params nếu history có token.
    # 2. Duyệt _PAGE_QUERY để gán trang target cho query_name và giữ nguyên trang hiện tại của các mục khác.
    # 3. Mã hóa params thành chuỗi query URL "?..." và trả về.
    def link(target: int) -> str:
        params: dict[str, Any] = {}
        if history.get("token"):
            params["token"] = history["token"]
        for name, key in _PAGE_QUERY:
            other = history.get(key) or {}
            other_pages = max(1, int(other.get("pages") or 1))
            value = (
                target
                if name == query_name
                else min(max(1, int(other.get("page") or 1)), other_pages)
            )
            params[name] = value
        return f"?{urlencode(params)}"

    prev_html = (
        f"<a class='pg' href='{escape(link(page - 1), quote=True)}'>← Trước</a>"
        if page > 1
        else "<span class='pg off'>← Trước</span>"
    )
    next_html = (
        f"<a class='pg' href='{escape(link(page + 1), quote=True)}'>Sau →</a>"
        if page < pages
        else "<span class='pg off'>Sau →</span>"
    )
    return (
        "<nav class='pager' aria-label='Chuyển trang'>"
        f"{prev_html}<span class='pg now'>Trang {page}/{pages}</span>{next_html}</nav>"
    )


# Các bước:
# 1. Đọc loại thông báo ntype từ notif.
# 2. Tùy theo từng giá trị ntype (blocked_app, domain_blocked, quota_warning, grace_period, lock_screen, override_granted, group_quota_exhausted, clock_tamper, parent_reply), dựng cặp (tiêu đề, nội dung) tiếng Việt đơn giản.
# 3. Nếu ntype không thuộc các loại trên, trả về tiêu đề mặc định và message gốc.
def nt4_text(notif: dict[str, Any]) -> tuple[str, str]:
    """Tiêu đề và nội dung thông báo NT4 cho trẻ, dựng từ các trường dạng mã.

    Không dùng ``message`` tiếng Anh của Service cho các loại đã biết, để câu chữ luôn đơn
    giản và nhất quán.

    Ví dụ Input: {"type": "domain_blocked", "domain": "tiktok.com", "category": "social_media"}
    Ví dụ Output: ("🚫 Trang tiktok.com bị chặn",
                   "Trang này thuộc nhóm mạng xã hội. Bố mẹ đã đặt quy tắc này. ...")
    """
    ntype = str(notif.get("type", ""))
    if ntype == "blocked_app":
        raw = str(notif.get("app_name") or notif.get("subject") or "")
        name = str(notif.get("display_name") or "") or (
            resolve_local_display_name(raw) if raw else "ứng dụng"
        )
        code = str(notif.get("reason_code") or "")
        custom_reason = str(notif.get("custom_reason") or "").strip()
        if custom_reason:
            why = f"Lý do từ bố mẹ: {custom_reason}"
        elif code.startswith("app_limit_exhausted"):
            why = "Em đã dùng hết số phút bố mẹ cho phép với ứng dụng này hôm nay."
        elif code.startswith("group_quota_exhausted"):
            why = "Em đã dùng hết giờ cho nhóm ứng dụng này hôm nay."
        else:
            why = "Bố mẹ chưa cho phép dùng ứng dụng này."
        return f"🚫 {name} đã được đóng", f"{why}\nNếu cần dùng để học, em hãy nhờ bố mẹ nhé."
    if ntype == "domain_blocked":
        domain = str(notif.get("domain") or notif.get("subject") or "trang web")
        category = str(notif.get("category") or "")
        custom_reason = str(notif.get("custom_reason") or "").strip()
        if custom_reason:
            why = f"Lý do từ bố mẹ: {custom_reason}"
        elif category in ("", "uncategorized", "custom"):
            why = "Bố mẹ chưa cho phép trang này."
        else:
            why = f"Trang này thuộc nhóm {_CATEGORY_VI.get(category, category)}."
        return (
            f"🚫 Trang {domain} bị chặn",
            f'{why}\nNếu em thấy chặn nhầm, bấm "Báo chặn nhầm" để bố mẹ xem lại.',
        )
    if ntype == "quota_warning":
        mins = notif.get("minutes_left") or notif.get("remaining_min") or notif.get("minutes")
        try:
            left = format_minutes(float(mins))
        except (TypeError, ValueError):
            left = "ít phút"
        return "⏰ Sắp hết giờ", f"Em còn {left} để dùng máy hôm nay."
    if ntype == "grace_period":
        return "⏳ Còn 1 phút nữa máy sẽ khóa", "Em lưu bài và tắt trò chơi nhé!"
    if ntype == "lock_screen":
        emoji, text = _LOCK_REASON_VI.get(
            str(notif.get("reason") or ""), ("🔒", "Máy đang tạm khóa.")
        )
        return f"{emoji} Máy đã khóa", text
    if ntype == "override_granted":
        mins = notif.get("minutes")
        extra = format_minutes(float(mins)) if isinstance(mins, (int, float)) else "thêm giờ"
        return "🎉 Bố mẹ đã cho thêm giờ", f"Em được dùng thêm {extra}."
    if ntype == "group_quota_exhausted":
        return "⌛ Hết giờ cho nhóm ứng dụng", "Em đã dùng hết giờ cho nhóm ứng dụng này hôm nay."
    if ntype == "clock_tamper":
        return "⏰ Đồng hồ máy bị đổi", "OpenGuard nhận thấy giờ của máy bị thay đổi bất thường."
    if ntype == "parent_reply":
        return "💌 Bố mẹ đã trả lời", str(notif.get("message") or "")
    if ntype == "reward_task_new":
        title = str(notif.get("title") or "nhiệm vụ mới")
        mins = int(notif.get("reward_minutes") or 0)
        bonus = f" Làm xong được thưởng {mins} phút." if mins > 0 else ""
        return (
            "🎯 Bố mẹ giao nhiệm vụ mới",
            f"“{title}”.{bonus} Mở mục “Nhiệm vụ của em” trên biểu tượng khiên để nhận làm.",
        )
    if ntype == "reward_task_cancelled":
        title = str(notif.get("title") or "")
        return "🗑️ Bố mẹ đã hủy nhiệm vụ", f"Nhiệm vụ “{title}” đã được bố mẹ hủy."
    if ntype == "reward_task_rejected":
        title = str(notif.get("title") or "")
        return (
            "🙁 Bố mẹ chưa duyệt nhiệm vụ",
            f"Nhiệm vụ “{title}” chưa được duyệt. Em hỏi bố mẹ xem cần làm thêm gì nhé.",
        )
    return "🛡️ OpenGuard Kids", str(notif.get("message") or ntype)


_WEEKDAYS_VI = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")


# Các bước:
# 1. Nếu now là None thì lấy datetime.now().
# 2. Ghép tên thứ tiếng Việt từ _WEEKDAYS_VI[now.weekday()] với ngày dạng dd/mm/yyyy và trả về.
def today_heading(now=None) -> str:
    """Dòng ngày hôm nay bằng tiếng Việt.

    Ví dụ Input: now=datetime(2026, 12, 14)
    Ví dụ Output: "Thứ Hai, 14/12/2026"
    """
    from datetime import datetime

    now = now or datetime.now()
    return f"{_WEEKDAYS_VI[now.weekday()]}, {now:%d/%m/%Y}"


_PAGE_CSS = (
    ":root{--bg:#070b11;--surface:#0f1722;--surface2:#131d2a;--border:rgba(255,255,255,.08);"
    "--text:#e9eff8;--muted:#8ca0ba;--ok:#34d399;--info:#38bdf8;--warn:#fbbf24;"
    "--danger:#f87171}"
    "*{box-sizing:border-box}"
    "html{font-size:17px}"
    "body{margin:0;font-family:'Segoe UI',system-ui,sans-serif;font-size:1rem;line-height:1.5;"
    "color:var(--text);background:radial-gradient(900px 520px at 80% -10%,"
    "rgba(52,211,153,.10),transparent 62%),var(--bg);padding:24px 16px}"
    ".wrap{max-width:760px;margin:0 auto}"
    ".top{display:flex;align-items:center;gap:14px;margin-bottom:18px;flex-wrap:wrap}"
    ".mascot{font-size:46px;line-height:1}"
    "h1{margin:0;font-size:1.55rem}"
    "h2{margin:0 0 12px;font-size:1.1rem}"
    ".muted{color:var(--muted);font-size:.9rem;margin:0}"
    ".pill{padding:6px 14px;border-radius:999px;font-weight:700;"
    "font-size:.85rem;border:1px solid var(--border);background:var(--surface2)}"
    ".top-actions{margin-left:auto;display:flex;align-items:center;gap:8px;flex-wrap:wrap}"
    ".pill.ok{color:var(--ok)}.pill.warn{color:var(--warn)}.pill.danger{color:var(--danger)}"
    ".card{background:var(--surface);border:1px solid var(--border);border-radius:20px;"
    "padding:18px 20px;margin-bottom:14px}"
    ".hero{display:flex;align-items:center;gap:16px}"
    ".face{font-size:56px;line-height:1}"
    ".say{font-size:1.2rem;font-weight:700;margin:0}"
    ".say.warn{color:var(--warn)}.say.danger{color:var(--danger)}"
    ".battery{position:relative;height:26px;border:2px solid #334155;border-radius:8px;"
    "margin:16px 10px 6px 0;padding:3px}"
    ".battery:after{content:'';position:absolute;right:-9px;top:6px;width:6px;height:10px;"
    "border-radius:0 3px 3px 0;background:#334155}"
    ".charge{height:100%;border-radius:4px}"
    ".charge.ok{background:var(--ok)}.charge.warn{background:var(--warn)}"
    ".charge.danger{background:var(--danger)}"
    ".row{display:flex;align-items:center;gap:12px;padding:8px 0}"
    ".row+.row{border-top:1px solid var(--border)}"
    ".ico{font-size:28px;width:36px;text-align:center}"
    ".grow{flex:1;min-width:0}"
    ".name{font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"
    ".track{height:8px;border-radius:4px;background:#0b1220;margin-top:5px}"
    ".fill{height:8px;border-radius:4px;background:var(--info)}"
    ".mins{color:var(--muted);font-variant-numeric:tabular-nums;white-space:nowrap}"
    ".chips{display:flex;flex-wrap:wrap;gap:8px}"
    ".chip{background:var(--surface2);border:1px solid var(--border);border-radius:999px;"
    "padding:5px 12px;font-size:.92rem}"
    ".note{color:#bae6fd;background:rgba(56,189,248,.08);border:1px solid rgba(56,189,248,.22);"
    "border-radius:14px;padding:12px 14px;font-size:.92rem}"
    ".when{color:var(--muted);font-size:.82rem;margin-top:2px}"
    ".pager{display:flex;align-items:center;justify-content:center;gap:10px;flex-wrap:wrap;"
    "margin-top:12px}"
    ".pg{color:var(--text);background:var(--surface2);border:1px solid var(--border);"
    "border-radius:999px;padding:6px 14px;text-decoration:none;font-size:.88rem;font-weight:600}"
    ".pg.off{color:#4b5b70;background:transparent;border-color:transparent}"
    ".pg.now{background:transparent;border-color:transparent;color:var(--muted)}"
    ".rules{list-style:none;margin:0;padding:0}"
    ".rule-item{padding:10px 0;border-top:1px solid var(--border)}"
    ".rule-item:first-child{border-top:0}"
    ".rule-changes{list-style:none;margin:6px 0 0;padding:0;display:flex;"
    "flex-direction:column;gap:4px}"
    ".btn{display:inline-block;margin-top:6px;color:var(--text);background:var(--surface2);"
    "border:1px solid var(--border);border-radius:12px;padding:8px 14px;text-decoration:none;"
    "font-weight:600}"
    ".btn:hover{background:#1b283a}"
    ".top-actions .btn{margin-top:0;padding:6px 12px;font-size:.85rem;border-radius:999px}"
)


# Các bước:
# 1. Gọi summarize_today(items), đọc trạng thái khóa/mạng/thời lượng từ status và tính phần trăm pin còn lại.
# 2. Dựng HTML cho phần danh sách ứng dụng đã dùng (app_rows) và danh sách trang web (site_html) kèm bộ phân trang.
# 3. Dựng HTML cho mục bị chặn (blocked_rows, blocked_line) và lịch sử đổi luật (rule_rows) kèm bộ phân trang.
# 4. Escape mọi chuỗi dữ liệu thiết bị, ghép cùng _PAGE_CSS vào khung HTML hoàn chỉnh và trả về.
def render_today_page(
    items: list[dict[str, Any]],
    status: dict[str, Any],
    now=None,
    history: dict[str, Any] | None = None,
) -> str:
    """Trang HTML "Hôm nay em đã dùng gì?" cho trẻ (cùng dữ liệu với báo cáo của phụ huynh).

    ``history`` (tùy chọn) chứa dữ liệu phân trang: trang web đã vào, lịch sử bị chặn và
    lịch sử đổi luật của bố mẹ. Khi thiếu, trang vẫn dựng được từ ``items`` như cũ.

    Mọi chuỗi lấy từ thiết bị đều được escape HTML.

    Ví dụ Input: items=[{"type": "app_stop", "subject": "chrome.exe", "total_sec": 600}],
                 status={"quota_used_min": 10, "quota_remaining_min": 50, "online": True}
    Ví dụ Output: "<!DOCTYPE html><html lang='vi'>...Hôm nay em đã dùng gì?..."
    """
    from html import escape

    history = history or {}
    summary = summarize_today(items)
    locked = bool(status.get("is_locked"))
    used = float(status.get("quota_used_min", 0) or 0)
    remaining = float(status.get("quota_remaining_min", 0) or 0)
    face, say, level = time_left_message(remaining, locked, str(status.get("lock_reason") or ""))
    total = max(1.0, used + remaining)
    charge = 0 if locked else int(round(100 * min(1.0, max(0.0, remaining / total))))
    if locked:
        pill = "<span class='pill danger'>● Đang khóa</span>"
    elif status.get("online", True):
        pill = "<span class='pill ok'>● Đang bảo vệ</span>"
    else:
        pill = "<span class='pill warn'>● Mất mạng</span>"

    longest = max((a["minutes"] for a in summary["apps"]), default=1.0) or 1.0
    app_rows = (
        "".join(
            "<div class='row'>"
            f"<span class='ico' aria-hidden='true'>{a['emoji']}</span>"
            f"<div class='grow'><div class='name' title='{escape(a['subject'], quote=True)}'>"
            f"{escape(a['name'])}</div>"
            f"<div class='track'><div class='fill' style='width:"
            f"{max(4, int(100 * a['minutes'] / longest))}%'></div></div></div>"
            f"<span class='mins'>{escape(format_minutes(a['minutes']))}</span>"
            "</div>"
            for a in summary["apps"]
        )
        or "<p class='muted'>🌱 Hôm nay em chưa dùng ứng dụng nào.</p>"
    )

    sites_section = history.get("sites") or {}
    site_rows = sites_section.get("items") or summary["sites"]
    site_html = (
        "".join(
            "<div class='row'><span class='ico' aria-hidden='true'>🌐</span>"
            f"<div class='grow'><div class='name'>{escape(s['name'])}</div>"
            + (
                f"<div class='when'>Truy cập gần nhất · {escape(s['last_label'])}</div>"
                if s.get("last_label")
                else ""
            )
            + f"</div><span class='mins'>{s['count']} lần</span></div>"
            for s in site_rows
        )
        if site_rows
        else "<p class='muted'>Hôm nay em chưa vào trang web nào.</p>"
    )
    site_pager = _pager_html("sites_page", sites_section, history)

    blocked_section = history.get("blocked") or {}
    blocked_items = blocked_section.get("items") or []
    if blocked_items:
        blocked_rows = "".join(
            "<div class='row'><span class='ico' aria-hidden='true'>🚫</span>"
            f"<div class='grow'><div class='name' title='{escape(b['subject'], quote=True)}'>"
            f"{escape(b['name'])}</div>"
            f"<div class='when'>{escape(b['label'])}</div></div></div>"
            for b in blocked_items
        )
    else:
        blocked_rows = "".join(
            "<div class='row'><span class='ico' aria-hidden='true'>🚫</span>"
            f"<div class='grow'><div class='name' title='{escape(b['subject'], quote=True)}'>"
            f"{escape(b['name'])}</div></div>"
            f"<span class='mins'>{b['count']} lần</span></div>"
            for b in summary["blocked"]
        )
    blocked_pager = _pager_html("blocked_page", blocked_section, history)
    blocked_line = (
        blocked_history_summary(int(blocked_section.get("total") or 0))
        if blocked_section
        else blocked_summary(summary["blocked_count"])
    )

    policy_section = history.get("policy") or {}
    rule_rows = "".join(
        "<li class='rule-item'>"
        f"<div class='when'>{escape(entry['when'])}</div>"
        "<ul class='rule-changes'>"
        + "".join(
            f"<li><span aria-hidden='true'>{escape(icon)}</span> {escape(text)}</li>"
            for icon, text in entry["changes"]
        )
        + "</ul></li>"
        for entry in policy_section.get("items") or []
    )
    if not rule_rows:
        rule_rows = "<p class='muted'>Bố mẹ chưa đổi luật nào từ trước tới giờ.</p>"
    policy_pager = _pager_html("policy_page", policy_section, history)

    return (
        "<!DOCTYPE html><html lang='vi'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<meta http-equiv='refresh' content='30'>"
        "<title>Hôm nay em đã dùng gì? — OpenGuard Kids</title>"
        f"<style>{_PAGE_CSS}</style></head><body><main class='wrap'>"
        "<header class='top'><span class='mascot' aria-hidden='true'>🦉</span>"
        "<div><h1>Hôm nay em đã dùng gì?</h1>"
        f"<p class='muted'>{escape(today_heading(now))}</p></div>"
        f"<div class='top-actions'>{pill}"
        "<a class='btn' href='javascript:location.reload()'>↻ Làm mới</a></div></header>"
        "<section class='card' aria-label='Thời gian dùng máy'>"
        f"<div class='hero'><span class='face' aria-hidden='true'>{face}</span>"
        f"<p class='say {level}'>{escape(say)}</p></div>"
        f"<div class='battery' role='img' aria-label='Còn {charge}% thời gian hôm nay'>"
        f"<div class='charge {level}' style='width:{charge}%'></div></div>"
        f"<p class='muted'>🔋 Đã dùng {escape(format_minutes(used))} · "
        f"Còn {escape(format_minutes(remaining))}</p></section>"
        f"<section class='card'><h2>🧸 Em đã dùng</h2>{app_rows}</section>"
        f"<section class='card' id='sites'><h2>🌐 Trang web em đã vào hôm nay</h2>"
        f"{site_html}{site_pager}</section>"
        f"<section class='card' id='blocked'><h2>🛡️ Giữ an toàn cho em</h2>"
        f"<p>{escape(blocked_line)}</p>"
        f"{blocked_rows}{blocked_pager}</section>"
        f"<section class='card' id='rules'><h2>📜 Bố mẹ đã đổi luật gì?</h2>"
        "<p class='muted'>Mọi lần bố mẹ đổi luật, từ lần đầu tới bây giờ, em đều xem được ở đây."
        f"</p><ul class='rules'>{rule_rows}</ul>{policy_pager}</section>"
        "<p class='note'>🔒 OpenGuard chỉ ghi <strong>tên ứng dụng</strong>, "
        "<strong>tên trang web</strong> và <strong>số phút</strong>. Không đọc tin nhắn, "
        "không ghi địa chỉ đầy đủ, không chụp màn hình. Bố mẹ cũng thấy đúng những gì em "
        "thấy ở đây.</p>"
        "</main></body></html>"
    )


# Nhãn trạng thái nhiệm vụ thưởng giờ trên Tray: (chữ, mức màu ok|warn|danger|muted).
# Tránh ký tự ngoài BMP hoặc có selector U+FE0F hay vỡ font trên Windows Segoe UI.
_REWARD_STATUS_TEXT: dict[str, tuple[str, str]] = {
    "assigned": ("● Mới giao", "warn"),
    "in_progress": ("⏳ Em đang làm", "warn"),
    "completed_pending": ("✔ Đã báo xong, chờ bố mẹ duyệt", "ok"),
    "approved": ("✅ Bố mẹ đã duyệt", "ok"),
    "rejected": ("❌ Bố mẹ chưa duyệt", "danger"),
    "declined": ("✕ Em đã từ chối / bỏ qua", "muted"),
    "cancelled": ("✕ Bố mẹ đã hủy", "muted"),
}

# Nút thao tác của trẻ theo trạng thái: (nhãn nút, mã thao tác gửi lên Server)
_REWARD_BUTTONS: dict[str, tuple[tuple[str, str], ...]] = {
    "assigned": (("Làm", "accept"), ("Từ chối", "decline")),
    "in_progress": (("Hoàn thành", "complete"), ("Bỏ qua", "skip")),
}


def reward_status_label(task: dict[str, Any]) -> tuple[str, str]:
    """Chữ trạng thái nhiệm vụ cho trẻ và mức màu.

    Ví dụ Input: {"status": "approved", "reward_minutes": 20}
    Ví dụ Output: ("✅ Bố mẹ đã duyệt +20 phút", "ok")
    """
    status = str(task.get("status") or "")
    text, level = _REWARD_STATUS_TEXT.get(status, (status or "?", "muted"))
    if status == "approved":
        text = f"{text} +{int(task.get('reward_minutes') or 0)} phút"
    return text, level


def reward_task_buttons(task: dict[str, Any]) -> list[tuple[str, str]]:
    """Các nút trẻ được bấm ở trạng thái hiện tại (rỗng nếu không còn thao tác).

    Ví dụ Input: {"status": "assigned"}
    Ví dụ Output: [("Làm", "accept"), ("Từ chối", "decline")]
    """
    if task.get("deleted") and task.get("status") != "declined":
        return []
    return list(_REWARD_BUTTONS.get(str(task.get("status") or ""), ()))
