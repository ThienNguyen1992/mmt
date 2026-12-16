"""Sinh và kiểm tra mã chống giả mạo yêu cầu liên trang (CSRF) gắn với phiên đăng nhập."""

from fastapi import HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.config import settings

# Bộ ký và giải mã CSRF token có thời hạn dựa trên secret_key của server
csrf_serializer = URLSafeTimedSerializer(settings.secret_key, salt="csrf-protection")


# Done
def generate_csrf_token(session_token: str) -> str:
    """Sinh CSRF token gắn chặt với session_token hiện tại.

    Ví dụ Input: session_token="tok_abc123"
    Ví dụ Output: "InRva19hYmMxMjMi.Z2...sig..."
    """
    return csrf_serializer.dumps(session_token)

# Done
def validate_csrf_value(csrf_value: str | None, session_token: str) -> bool:
    """Kiểm tra CSRF token khớp session_token và chưa quá hạn phiên.

    Ví dụ Input: csrf_value="InRva19hYmMxMjMi.Z2...", session_token="tok_abc123"
    Ví dụ Output: True
    """
    if not csrf_value or not session_token:
        return False
    try:
        decoded_session = csrf_serializer.loads(
            csrf_value,
            max_age=settings.session_expire_hours * 3600,
        )
        return decoded_session == session_token
    except BadSignature:
        # expire return False luôn
        return False


# Done
def verify_csrf_token(
    request: Request,
    session_token: str,
    form_token: str | None = None,
) -> None:
    """Xác thực CSRF token từ header X-CSRF-Token hoặc form, ném HTTP 403 nếu sai.

    Ví dụ Input: request=<Request>, session_token="tok_abc123", form_token=None
    Ví dụ Output: None (hoặc HTTPException 403 nếu thiếu/sai CSRF token)
    """
    csrf_value = request.headers.get("X-CSRF-Token") or form_token
    if not validate_csrf_value(csrf_value, session_token):
        raise HTTPException(status_code=403, detail="CSRF token thiếu hoặc không hợp lệ")


# Done
def csrf_protect(request: Request) -> None:
    """Dependency bảo vệ mọi API ghi (POST/PUT/DELETE/PATCH) bằng header X-CSRF-Token.

    Ví dụ Input: request=<Request method="POST" cookies={"ogk_session": "tok_abc123"}>
    Ví dụ Output: None (hoặc HTTPException 401/403 nếu chưa đăng nhập hoặc sai CSRF)
    """
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        session_token = request.cookies.get("ogk_session")
        if not session_token:
            raise HTTPException(status_code=401, detail="Chưa đăng nhập")
        verify_csrf_token(request, session_token)
