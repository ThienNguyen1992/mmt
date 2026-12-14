"""Kiểm tra tài khoản Windows đang đăng nhập (của trẻ) có thuộc nhóm Administrators không.

Đề bài (ràng buộc triển khai): tài khoản của trẻ phải là tài khoản thường (Standard user);
nếu trẻ là admin thì có thể tự dừng hoặc gỡ Agent. Hàm chạy trong Tray (phiên người dùng),
không cần quyền admin.

Cách kiểm tra: đọc danh sách nhóm (TokenGroups) trong token của tiến trình hiện tại và tìm SID
``S-1-5-32-544`` (BUILTIN\\Administrators). Với UAC bật, token "đã lọc" của admin vẫn chứa SID
này (cờ deny-only), nên kiểm tra theo SID đúng cả khi Tray không chạy nâng quyền và không phụ
thuộc ngôn ngữ Windows (tên nhóm "Administrators" có thể bị dịch).
"""

from __future__ import annotations

import sys

from agent.core.logger import get_logger

logger = get_logger("account_check")

# SID chuẩn của nhóm BUILTIN\Administrators (giống nhau trên mọi ngôn ngữ Windows)
ADMINISTRATORS_SID = "S-1-5-32-544"

# Mã cờ an ninh gửi lên Server qua heartbeat khi tài khoản trẻ là admin
FLAG_CHILD_ACCOUNT_IS_ADMIN = "child_account_is_admin"


def token_group_sids() -> list[str]:
    """Trả danh sách SID (dạng chuỗi) các nhóm trong token tiến trình hiện tại.

    Ví dụ Output: ["S-1-1-0", "S-1-5-32-544", "S-1-5-32-545", ...]
    """
    import win32api
    import win32security

    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32security.TOKEN_QUERY)
    try:
        groups = win32security.GetTokenInformation(token, win32security.TokenGroups)
    finally:
        token.Close()
    return [win32security.ConvertSidToStringSid(sid) for sid, _attrs in groups]


def is_member_of_administrators(sids: list[str] | None = None) -> bool | None:
    """Tài khoản đang chạy tiến trình này có thuộc nhóm Administrators không.

    Trả ``None`` nếu không kiểm tra được (không phải Windows, thiếu pywin32, lỗi API) để
    bên gọi không báo động nhầm.

    Ví dụ Input: sids=["S-1-1-0", "S-1-5-32-545"]
    Ví dụ Output: False
    """
    if sids is None:
        if sys.platform != "win32":
            return None
        try:
            sids = token_group_sids()
        except Exception as exc:
            logger.debug("Không đọc được TokenGroups: %s", exc)
            return None
    return ADMINISTRATORS_SID in sids
