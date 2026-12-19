"""Tóm tắt thay đổi giữa hai phiên bản policy thành các câu tiếng Việt dễ đọc."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agent.shared_utils.app_names import resolve_app_display_name

CATEGORY_VI: dict[str, str] = {
    "social_media": "mạng xã hội",
    "gaming": "trò chơi trực tuyến",
    "inappropriate": "nội dung không phù hợp với em",
    "entertainment": "giải trí",
    "uncategorized": "chưa được bố mẹ cho phép",
    "education": "nội dung học tập",
}


def _allowed_hours(schedule: Any) -> int | None:
    """Tính số giờ được dùng máy mỗi tuần từ chuỗi lịch 7×48 ô 30 phút."""
    if not isinstance(schedule, str) or not schedule:
        return None
    return round(sum(1 for ch in schedule if ch == "A") / 2)


def _short_list(values: list[str], limit: int = 3) -> str:
    """Gộp danh sách tên thành một câu ngắn, thêm số mục còn lại."""
    names = [str(v) for v in values if v]
    if len(names) <= limit:
        return ", ".join(names)
    return f"{', '.join(names[:limit])} và {len(names) - limit} mục khác"


def _app_rule_map(content: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Lập bản đồ luật ứng dụng theo khóa ``match_type:value`` để so sánh hai policy."""
    rules = ((content or {}).get("app_rules") or {}).get("rules") or []
    return {
        f"{r.get('match_type', 'name')}:{str(r.get('value', '')).lower()}": r
        for r in rules
        if isinstance(r, dict) and r.get("value")
    }


def _domain_diff(before: list[str] | None, after: list[str] | None) -> tuple[list[str], list[str]]:
    """So sánh hai danh sách tên miền, trả về (mục thêm mới, mục bị bỏ)."""
    old = {str(d).lower() for d in before or []}
    new = {str(d).lower() for d in after or []}
    return sorted(new - old), sorted(old - new)


def summarize_policy_change(
    old: dict[str, Any] | None,
    new: dict[str, Any] | None,
    app_name_resolver: Callable[[str], str] = resolve_app_display_name,
) -> list[tuple[str, str]]:
    """Đổi hai phiên bản policy thành các câu dễ hiểu (icon, câu)."""
    new = new or {}
    if not new:
        return []
    changes: list[tuple[str, str]] = []
    weekday = new.get("quota_weekday_min")
    weekend = new.get("quota_weekend_min")

    if old is None:
        changes.append(("📝", "Bố mẹ đã đặt luật sử dụng máy lần đầu."))
        if isinstance(weekday, int):
            changes.append(("⏰", f"Ngày thường (T2–T6): được dùng {weekday} phút."))
        if isinstance(weekend, int):
            changes.append(("🎉", f"Cuối tuần (T7–CN): được dùng {weekend} phút."))
        return changes

    if weekday != old.get("quota_weekday_min"):
        changes.append(
            (
                "⏰",
                f"Ngày thường (T2–T6): đổi từ {old.get('quota_weekday_min', 0)} phút "
                f"thành {weekday} phút.",
            )
        )
    if weekend != old.get("quota_weekend_min"):
        changes.append(
            (
                "🎉",
                f"Cuối tuần (T7–CN): đổi từ {old.get('quota_weekend_min', 0)} phút "
                f"thành {weekend} phút.",
            )
        )

    old_sched = old.get("weekly_schedule")
    new_sched = new.get("weekly_schedule")
    old_hours = _allowed_hours(old_sched)
    new_hours = _allowed_hours(new_sched)
    if old_hours is not None and new_hours is not None and old_hours != new_hours:
        changes.append(
            (
                "📅",
                f"Tổng giờ được dùng máy trong tuần: đổi từ {old_hours} giờ "
                f"thành {new_hours} giờ.",
            )
        )
    elif isinstance(old_sched, str) and isinstance(new_sched, str) and old_sched != new_sched:
        changes.append(
            (
                "📅",
                "Khung giờ được phép dùng máy trong tuần đã được điều chỉnh.",
            )
        )

    old_domains = old.get("domain_rules") or {}
    new_domains = new.get("domain_rules") or {}
    old_cats = set(old_domains.get("blocked_categories") or [])
    new_cats = set(new_domains.get("blocked_categories") or [])
    added_cats = sorted(new_cats - old_cats)
    removed_cats = sorted(old_cats - new_cats)
    if added_cats:
        names = ", ".join(CATEGORY_VI.get(c, c) for c in added_cats)
        changes.append(("🚫", f"Chặn thêm nhóm nội dung: {names}."))
    if removed_cats:
        names = ", ".join(CATEGORY_VI.get(c, c) for c in removed_cats)
        changes.append(("✅", f"Bỏ chặn nhóm nội dung: {names}."))

    for key, label_added, label_removed in (
        ("custom_blocked_domains", "Chặn thêm trang web", "Cho phép lại trang web"),
        (
            "custom_allowed_domains",
            "Thêm trang luôn được phép",
            "Bỏ trang khỏi danh sách luôn được phép",
        ),
    ):
        added, removed = _domain_diff(old_domains.get(key), new_domains.get(key))
        if added:
            changes.append(("🔒", f"{label_added}: {_short_list(added)}."))
        if removed:
            changes.append(("🔓", f"{label_removed}: {_short_list(removed)}."))

    old_safe = bool(old_domains.get("safesearch_enforce"))
    new_safe = bool(new_domains.get("safesearch_enforce"))
    if old_safe != new_safe:
        changes.append(
            (
                "🛡️" if new_safe else "⚠️",
                "Bật tìm kiếm an toàn cho Google, YouTube, Bing."
                if new_safe
                else "Tắt tìm kiếm an toàn.",
            )
        )

    old_app_rules = old.get("app_rules") or {}
    new_app_rules = new.get("app_rules") or {}
    old_mode = str(old_app_rules.get("mode", "blacklist"))
    new_mode = str(new_app_rules.get("mode", "blacklist"))
    if old_mode != new_mode:
        mode_vi = (
            "chỉ cho phép theo danh sách (Whitelist)"
            if new_mode == "whitelist"
            else "chặn theo danh sách (Blacklist)"
        )
        changes.append(("🛡️", f"Chế độ kiểm soát ứng dụng đổi sang: {mode_vi}."))

    old_gq = old_app_rules.get("group_quotas_min") or {}
    new_gq = new_app_rules.get("group_quotas_min") or {}
    group_vi = {
        "study": "Học tập",
        "game": "Trò chơi",
        "entertainment": "Giải trí",
        "other": "Khác",
    }
    for grp in ("study", "game", "entertainment", "other"):
        if old_gq.get(grp) != new_gq.get(grp):
            label = group_vi.get(grp, grp)
            if grp in new_gq:
                changes.append(("⏱️", f"Ngân sách nhóm {label}: {new_gq[grp]} phút/ngày."))
            else:
                changes.append(("⏱️", f"Ngân sách nhóm {label}: không giới hạn riêng."))

    old_apps = _app_rule_map(old)
    new_apps = _app_rule_map(new)
    blocked: list[str] = []
    unblocked: list[str] = []
    for key, rule in new_apps.items():
        before = old_apps.get(key)
        if rule.get("action") == "block" and (not before or before.get("action") != "block"):
            blocked.append(app_name_resolver(rule["value"]))
        elif rule.get("action") == "allow" and before and before.get("action") == "block":
            unblocked.append(app_name_resolver(rule["value"]))
    if blocked:
        changes.append(("🚫", f"Chặn ứng dụng: {_short_list(blocked)}."))
    if unblocked:
        changes.append(("✅", f"Cho phép lại ứng dụng: {_short_list(unblocked)}."))

    return changes
