"""Đề bài F3/NT4: màn hình "Hôm nay em đã dùng gì?" bằng ngôn ngữ đơn giản và hình minh họa."""

from __future__ import annotations

from datetime import datetime

from agent.tray.kid_text import (
    app_emoji,
    blocked_summary,
    format_minutes,
    format_seconds,
    nt4_text,
    render_today_page,
    status_seconds,
    summarize_today,
    time_left_message,
    today_heading,
)
from agent.tray.popup_ui import format_nt4_popup

ITEMS = [
    {"type": "app_start", "subject": "Solitaire.exe", "total_sec": 0, "cnt": 2},
    {"type": "app_stop", "subject": "Solitaire.exe", "total_sec": 1260, "cnt": 2},
    {"type": "app_stop", "subject": "chrome.exe", "total_sec": 720, "cnt": 3},
    {"type": "domain_query", "subject": "hocmai.vn", "total_sec": 0, "cnt": 2},
    {"type": "blocked_domain", "subject": "tiktok.com", "total_sec": 0, "cnt": 2},
    {"type": "blocked_app", "subject": "roblox.exe", "total_sec": 0, "cnt": 1},
]


def test_minutes_read_naturally() -> None:
    assert format_minutes(0) == "0 phút"
    assert format_minutes(0.4) == "chưa tới 1 phút"
    assert format_minutes(12) == "12 phút"
    assert format_minutes(60) == "1 giờ"
    assert format_minutes(75) == "1 giờ 15 phút"


def test_seconds_read_naturally() -> None:
    assert format_seconds(0) == "0 giây"
    assert format_seconds(45) == "45 giây"
    assert format_seconds(307) == "5 phút 7 giây"
    assert format_seconds(2700) == "45 phút 0 giây"
    assert format_seconds(4530) == "1 giờ 15 phút 30 giây"
    assert format_seconds(3605) == "1 giờ 0 phút 5 giây"


def test_status_seconds_prefers_exact_seconds() -> None:
    assert status_seconds({"quota_remaining_sec": 125, "quota_remaining_min": 9}, "quota_remaining") == 125
    assert status_seconds({"quota_remaining_min": 2.5}, "quota_remaining") == 150
    assert status_seconds({}, "quota_used") == 0


def test_time_left_message_with_seconds() -> None:
    face, text, level = time_left_message(5.5, with_seconds=True)
    assert level == "danger" and "5 phút 30 giây" in text


def test_app_pictures_by_group() -> None:
    assert app_emoji("Solitaire.exe") == "🎮"
    assert app_emoji("chrome.exe") == "🌐"
    assert app_emoji("WINWORD.EXE") == "📚"
    assert app_emoji("zalo.exe") == "💬"
    assert app_emoji("lạ.exe") == "🧩"


def test_time_left_face_and_level() -> None:
    assert time_left_message(45) == ("😊", "Em còn 45 phút để dùng máy hôm nay.", "ok")
    assert time_left_message(20)[2] == "warn"
    face, text, level = time_left_message(5)
    assert (face, level) == ("⏰", "danger") and "lưu bài" in text
    assert "giờ nghỉ" in time_left_message(0, True, "outside_weekly_schedule")[1]
    assert "hết giờ" in time_left_message(0, True, "quota_exceeded")[1]


def test_summary_matches_parent_data() -> None:
    s = summarize_today(ITEMS)
    assert [(a["emoji"], a["minutes"]) for a in s["apps"]] == [("🎮", 21.0), ("🌐", 12.0)]
    assert s["total_minutes"] == 33.0
    assert s["sites"] == [{"emoji": "🌐", "name": "hocmai.vn", "count": 2}]
    assert s["blocked_count"] == 3
    assert "3 lần" in blocked_summary(3)
    assert "chưa có gì bị chặn" in blocked_summary(0)


def test_notifications_are_vietnamese_and_ignore_english_service_text() -> None:
    title, body = nt4_text(
        {
            "type": "domain_blocked",
            "domain": "tiktok.com",
            "category": "social_media",
            "message": "Website 'tiktok.com' is blocked.",
        }
    )
    assert title == "🚫 Trang tiktok.com bị chặn"
    assert "mạng xã hội" in body and "Báo chặn nhầm" in body and "blocked" not in body
    assert (
        "hết giờ"
        in nt4_text(
            {
                "type": "blocked_app",
                "app_name": "steam.exe",
                "reason_code": "group_quota_exhausted:g",
            }
        )[1]
    )
    assert nt4_text({"type": "quota_warning", "minutes_left": 5})[1] == (
        "Em còn 5 phút để dùng máy hôm nay."
    )
    assert "15 phút" in nt4_text({"type": "override_granted", "minutes": 15})[1]
    assert format_nt4_popup({"type": "grace_period"})[0].startswith("⏳")


def test_today_page_is_vietnamese_with_pictures_and_escapes_input() -> None:
    items = ITEMS + [
        {"type": "app_stop", "subject": "<script>x.exe</script>", "total_sec": 60, "cnt": 1}
    ]
    page = render_today_page(
        items,
        {"online": True, "quota_used_min": 33, "quota_remaining_min": 57},
        now=datetime(2026, 12, 14, 9, 0),
    )
    assert "<html lang='vi'>" in page
    assert "Hôm nay em đã dùng gì?" in page and "Thứ Hai, 14/12/2026" in page
    assert "🎮" in page and "🦉" in page and "😊" in page
    assert "21 phút" in page and "hocmai.vn" in page and "2 lần" in page
    assert "<script>" not in page and "&lt;script&gt;x.exe&lt;/script&gt;" in page
    assert "không chụp màn hình" in page


def test_today_heading_weekday() -> None:
    assert today_heading(datetime(2026, 12, 20)) == "Chủ Nhật, 20/12/2026"


def test_nt4_text_shows_parent_custom_reason_for_app_and_domain() -> None:
    title_app, body_app = nt4_text(
        {
            "type": "blocked_app",
            "app_name": "steam.exe",
            "custom_reason": "Cần ôn thi cuối kỳ",
        }
    )
    assert "Steam" in title_app
    assert "Lý do từ bố mẹ: Cần ôn thi cuối kỳ" in body_app

    title_dom, body_dom = nt4_text(
        {
            "type": "domain_blocked",
            "domain": "dotabuff.com",
            "category": "gaming",
            "custom_reason": "Chơi game quá nhiều",
        }
    )
    assert "dotabuff.com" in title_dom
    assert "Lý do từ bố mẹ: Chơi game quá nhiều" in body_dom
