"""Hai danh sách Blacklist/Whitelist lưu riêng, số phút từng ứng dụng và nội dung thẻ nhóm."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.policy import PolicyContent
from app.shared_utils.policy_history import summarize_policy_change


def _content(app_rules: dict, domain_rules: dict | None = None) -> dict:
    return {"app_rules": app_rules, "domain_rules": domain_rules or {}}


def test_both_lists_are_kept_with_per_app_minutes() -> None:
    pc = PolicyContent(
        **_content(
            {
                "mode": "whitelist",
                "rules": [{"match_type": "name", "value": "winword.exe", "action": "allow"}],
                "blacklist_rules": [
                    {"match_type": "name", "value": "notepad.exe", "daily_limit_min": 10},
                    {"match_type": "hash", "value": "a" * 64},
                ],
                "whitelist_rules": [{"match_type": "name", "value": "winword.exe", "group": "study"}],
            },
            {"category_items": {"social_media": [{"kind": "app", "value": "tiktok.exe"}]}},
        )
    )
    dumped = pc.model_dump()
    assert dumped["app_rules"]["blacklist_rules"][0]["daily_limit_min"] == 10
    assert dumped["app_rules"]["whitelist_rules"][0]["group"] == "study"
    assert dumped["domain_rules"]["category_items"]["social_media"][0]["value"] == "tiktok.exe"


@pytest.mark.parametrize(
    "app_rules",
    [
        # Whitelist không có số phút
        {"whitelist_rules": [{"match_type": "name", "value": "a.exe", "daily_limit_min": 5}]},
        # Số phút chỉ cho tên .exe
        {"blacklist_rules": [{"match_type": "path", "value": "C:/a.exe", "daily_limit_min": 5}]},
        # Trùng trong một danh sách
        {
            "blacklist_rules": [
                {"match_type": "name", "value": "a.exe"},
                {"match_type": "name", "value": "A.EXE"},
            ]
        },
        # Luật chặn không mang số phút
        {"rules": [{"match_type": "name", "value": "a.exe", "action": "block", "daily_limit_min": 5}]},
        # Ngoài khoảng 1..1440
        {"blacklist_rules": [{"match_type": "name", "value": "a.exe", "daily_limit_min": 0}]},
    ],
)
def test_invalid_lists_are_rejected(app_rules: dict) -> None:
    with pytest.raises(ValidationError):
        PolicyContent(**_content(app_rules))


def test_same_app_in_active_rules_twice_is_rejected() -> None:
    # Web báo lỗi trước khi lưu; server cũng chặn nếu luật đang áp dụng bị trùng
    with pytest.raises(ValidationError):
        PolicyContent(
            **_content(
                {
                    "rules": [
                        {"match_type": "name", "value": "notepad.exe", "action": "allow", "daily_limit_min": 5},
                        {"match_type": "name", "value": "notepad.exe", "action": "block"},
                    ]
                }
            )
        )


def test_history_mentions_per_app_limit() -> None:
    old = _content({"rules": []})
    new = _content(
        {"rules": [{"match_type": "name", "value": "notepad.exe", "action": "allow", "daily_limit_min": 10}]}
    )
    texts = [t for _icon, t in summarize_policy_change(old, new)]
    assert any("10 phút/ngày" in t for t in texts)


def test_history_records_blacklist_removal_whitelist_changes_and_advanced_move() -> None:
    # 1. Xóa app khỏi Blacklist
    v1 = _content({"mode": "blacklist", "rules": [{"match_type": "name", "value": "notepad.exe", "action": "block"}]})
    v2 = _content({"mode": "blacklist", "rules": []})
    assert any("Cho phép lại ứng dụng" in t and "Notepad" in t for _, t in summarize_policy_change(v1, v2))

    # 2. Thêm & xóa app trong Whitelist
    w1 = _content({"mode": "whitelist", "rules": [], "whitelist_rules": []})
    w2 = _content(
        {
            "mode": "whitelist",
            "rules": [{"match_type": "name", "value": "winword.exe", "action": "allow"}],
            "whitelist_rules": [{"match_type": "name", "value": "winword.exe"}],
        }
    )
    w3 = _content({"mode": "whitelist", "rules": [], "whitelist_rules": []})
    assert any("Whitelist" in t and "Microsoft Word" in t for _, t in summarize_policy_change(w1, w2))
    assert any("Bỏ khỏi danh sách cho phép" in t and "Microsoft Word" in t for _, t in summarize_policy_change(w2, w3))

    # 3. Chuyển từ thẻ nhóm sang Kiểm soát Ứng dụng nâng cao (blacklist_rules thay đổi dù rules vẫn block)
    m1 = _content({"mode": "blacklist", "rules": [{"match_type": "name", "value": "notepad.exe", "action": "block"}], "blacklist_rules": []})
    m2 = _content(
        {
            "mode": "blacklist",
            "rules": [{"match_type": "name", "value": "notepad.exe", "action": "block", "reason": "Không phù hợp"}],
            "blacklist_rules": [{"match_type": "name", "value": "notepad.exe", "reason": "Không phù hợp"}],
        }
    )
    assert any("Blacklist" in t and "Notepad" in t for _, t in summarize_policy_change(m1, m2))

    # 4. Giá trị path kết thúc bằng dấu gạch chéo (vd URL lỡ nhập nhầm vào path) không làm rỗng lịch sử
    p1 = _content(
        {
            "mode": "blacklist",
            "rules": [{"match_type": "path", "value": "https://class-elearning.hcmus.edu.vn/", "action": "block"}],
            "blacklist_rules": [{"match_type": "path", "value": "https://class-elearning.hcmus.edu.vn/"}],
        }
    )
    p2 = _content({"mode": "blacklist", "rules": [], "blacklist_rules": []})
    assert any(
        "Cho phép lại ứng dụng: https://class-elearning.hcmus.edu.vn/" in t
        for _, t in summarize_policy_change(p1, p2)
    )
