"""Mã hóa và giải mã bí mật (token) bằng Windows DPAPI gắn với máy cục bộ."""

import base64

try:
    import win32crypt

    # Cờ cho biết thư viện win32crypt (DPAPI) sẵn sàng trên Windows
    HAS_WIN32CRYPT = True
except ImportError:
    win32crypt = None
    # Cờ fallback khi chạy ngoài Windows hoặc thiếu pywin32
    HAS_WIN32CRYPT = False

# Cờ DPAPI cấm hiển thị hộp thoại UI trong tiến trình chạy nền Service
CRYPTPROTECT_UI_FORBIDDEN = 0x1
# Cờ DPAPI gắn khóa giải mã với máy tính cục bộ để SYSTEM/Admin đều đọc được
CRYPTPROTECT_LOCAL_MACHINE = 0x4


def protect_secret(plaintext: str, description: str = "OpenGuardKids Secret") -> str:
    """Mã hóa secret bằng Windows DPAPI (CRYPTPROTECT_LOCAL_MACHINE), trả về chuỗi Base64.

    Ví dụ Input: plaintext="jwt-token-123", description="OGK access_token"
    Ví dụ Output: "AQAAANCMnd8BFdERjHoAwE/Cl+sBAAAA..."
    """
    if not HAS_WIN32CRYPT:
        raise RuntimeError("win32crypt (DPAPI) chỉ khả dụng trên Windows")
    raw = plaintext.encode("utf-8")
    blob = win32crypt.CryptProtectData(
        raw,
        description,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN | CRYPTPROTECT_LOCAL_MACHINE,
    )
    return base64.b64encode(blob).decode("ascii")


def unprotect_secret(token_b64: str) -> str:
    """Giải mã chuỗi Base64 đã bảo vệ bằng DPAPI về dạng văn bản thuần (plaintext).

    Ví dụ Input: token_b64="AQAAANCMnd8BFdERjHoAwE/Cl+sBAAAA..."
    Ví dụ Output: "jwt-token-123"
    """
    if not HAS_WIN32CRYPT:
        raise RuntimeError("win32crypt (DPAPI) chỉ khả dụng trên Windows")
    blob = base64.b64decode(token_b64.encode("ascii"))
    _descr, raw = win32crypt.CryptUnprotectData(
        blob,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
    )
    return raw.decode("utf-8")
