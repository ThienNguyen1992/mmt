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


def session_user() -> str | None:
    """Tên ``DOMAIN\\user`` của người đang đăng nhập trong phiên Windows của tiến trình này.

    Khác với token của tiến trình: khi phụ huynh chạy ``setup.bat`` bằng "Run as administrator"
    rồi nhập mật khẩu admin, Tray khởi chạy từ đó mang danh tài khoản admin, còn người thực sự
    ngồi trước máy vẫn là tài khoản của trẻ.

    Ví dụ Output: "MAY-BE-AN\\be.an" (hoặc None nếu không đọc được)
    """
    try:
        import os

        import win32ts

        sid = win32ts.ProcessIdToSessionId(os.getpid())
        user = win32ts.WTSQuerySessionInformation(
            win32ts.WTS_CURRENT_SERVER_HANDLE, sid, win32ts.WTSUserName
        )
        domain = win32ts.WTSQuerySessionInformation(
            win32ts.WTS_CURRENT_SERVER_HANDLE, sid, win32ts.WTSDomainName
        )
    except Exception as exc:
        logger.debug("Không đọc được người dùng của phiên: %s", exc)
        return None
    if not user:
        return None
    return f"{domain}\\{user}" if domain else str(user)


def is_session_user_administrator(user: str | None = None) -> bool | None:
    """Người đang đăng nhập trong phiên (tài khoản của trẻ) có thuộc nhóm Administrators không.

    Dùng danh sách nhóm cục bộ (kể cả nhóm lồng nhau) của đúng tài khoản đó, nên không bị đánh
    lừa bởi danh tính của tiến trình Tray (admin do phụ huynh nhập lúc cài). Tên nhóm được tra
    theo SID ``S-1-5-32-544`` nên đúng với mọi ngôn ngữ Windows.

    Trả ``None`` nếu không kiểm tra được để bên gọi không báo động nhầm.

    Ví dụ Input: user="MAY-BE-AN\\be.an"
    Ví dụ Output: False (tài khoản thường)
    """
    if sys.platform != "win32":
        return None
    name = user or session_user()
    if not name:
        return None
    try:
        import win32net
        import win32security

        admin_group = win32security.LookupAccountSid(
            None, win32security.ConvertStringSidToSid(ADMINISTRATORS_SID)
        )[0]
        # Cờ 1 = LG_INCLUDE_INDIRECT: tính cả nhóm lồng nhau
        groups = win32net.NetUserGetLocalGroups(None, name, 1)
    except Exception as exc:
        logger.debug("Không đọc được nhóm của %s: %s", name, exc)
        return None
    return any(str(g).lower() == str(admin_group).lower() for g in groups)


def is_child_account_admin() -> bool | None:
    """Tài khoản của trẻ có phải admin không: ưu tiên người dùng của phiên, dự phòng token.

    Ví dụ Output: False khi trẻ dùng tài khoản thường dù Tray được cài bằng quyền admin của bố mẹ.
    """
    result = is_session_user_administrator()
    if result is not None:
        return result
    return is_member_of_administrators()
