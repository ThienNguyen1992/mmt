"""Cờ "tài khoản trẻ là admin" phải tính theo người dùng của phiên, không theo danh tính Tray.

Tình huống thật: máy trẻ dùng tài khoản thường, bố mẹ chạy ``setup.bat`` bằng "Run as administrator"
và nhập mật khẩu admin. Tray khởi chạy từ đó mang danh tài khoản admin nên kiểm tra token báo
nhầm "trẻ là admin" và cảnh báo mãi.
"""

from __future__ import annotations

import sys
import types

import pytest

from agent.core import account_check
from agent.tray import tray_app


def _fake_win32(monkeypatch: pytest.MonkeyPatch, groups, admin_name="Administrators", boom=False):
    def _groups(_server, _user, _flags):
        if boom:
            raise OSError("không đọc được")
        return groups

    monkeypatch.setitem(sys.modules, "win32net", types.SimpleNamespace(NetUserGetLocalGroups=_groups))
    monkeypatch.setitem(
        sys.modules,
        "win32security",
        types.SimpleNamespace(
            ConvertStringSidToSid=lambda sid: sid,
            LookupAccountSid=lambda _srv, _sid: (admin_name, "BUILTIN", 4),
        ),
    )


@pytest.mark.parametrize(
    ("groups", "admin_name", "expected"),
    [
        (["Users"], "Administrators", False),
        (["Users", "Administrators"], "Administrators", True),
        (["users", "administrators"], "Administrators", True),  # không phân biệt hoa thường
        (["Users", "Quản trị viên"], "Quản trị viên", True),  # Windows tiếng Việt: tra theo SID
        (["Users", "Administrators"], "Quản trị viên", False),  # tên không khớp SID thì không tính
    ],
)
def test_session_user_admin_follows_group_membership(monkeypatch, groups, admin_name, expected):
    _fake_win32(monkeypatch, groups, admin_name)
    assert account_check.is_session_user_administrator("MAY\\be.an") is expected


def test_unreadable_groups_return_none_not_false_alarm(monkeypatch):
    _fake_win32(monkeypatch, [], boom=True)
    assert account_check.is_session_user_administrator("MAY\\be.an") is None


def test_elevated_installer_tray_does_not_make_child_look_like_admin(monkeypatch):
    # Token của Tray (admin do bố mẹ nhập) nằm trong Administrators...
    monkeypatch.setattr(account_check, "is_member_of_administrators", lambda sids=None: True)
    # ...nhưng người đang đăng nhập trong phiên là tài khoản thường của trẻ
    monkeypatch.setattr(account_check, "session_user", lambda: "MAY\\be.an")
    _fake_win32(monkeypatch, ["Users"])
    assert account_check.is_child_account_admin() is False


def test_child_who_really_is_admin_is_still_flagged(monkeypatch):
    monkeypatch.setattr(account_check, "is_member_of_administrators", lambda sids=None: False)
    monkeypatch.setattr(account_check, "session_user", lambda: "MAY\\be.an")
    _fake_win32(monkeypatch, ["Users", "Administrators"])
    assert account_check.is_child_account_admin() is True


def test_falls_back_to_token_when_session_user_unknown(monkeypatch):
    monkeypatch.setattr(account_check, "session_user", lambda: None)
    monkeypatch.setattr(account_check, "is_member_of_administrators", lambda sids=None: True)
    assert account_check.is_child_account_admin() is True


def test_tray_bridge_rechecks_admin_status_periodically(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(tray_app.time, "monotonic", lambda: now[0])
    answers = iter([True, False, False])
    calls: list[int] = []

    def admin_fn():
        calls.append(1)
        return next(answers)

    bridge = tray_app.TrayTelemetryBridge(token_provider=lambda: "", admin_fn=admin_fn)
    assert bridge.user_is_admin is True and len(calls) == 1
    bridge._refresh_admin_flag()  # chưa tới hạn kiểm tra lại
    assert len(calls) == 1
    now[0] += tray_app.ADMIN_RECHECK_SEC + 1  # bố mẹ đã hạ quyền cho trẻ
    bridge._refresh_admin_flag()
    assert bridge.user_is_admin is False and len(calls) == 2
