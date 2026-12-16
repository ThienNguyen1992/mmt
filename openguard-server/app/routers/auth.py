"""Router xác thực phiên đăng nhập phụ huynh và chế độ xem cho trẻ (/auth)."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.core.csrf import csrf_protect, generate_csrf_token
from app.core.dashboard_auth import SESSION_COOKIE_NAME
from app.core.deps import get_current_parent, get_current_session
from app.core.rate_limit import limiter
from app.core.security import generate_session_token, verify_password
from app.database import get_db
from app.models.misc import Session as SessionModel
from app.models.parent import Parent
from app.schemas.auth import LoginRequest

router = APIRouter(prefix="/auth", tags=["auth"])

# Bước 1: Gắn cookie SESSION_COOKIE_NAME chứa session_token vào response với cờ httponly, secure, samesite="lax" và max_age theo cấu hình.
def _set_session_cookie(response: Response, session_token: str) -> None:
    """Gắn cookie phiên đăng nhập HttpOnly vào HTTP response.

    Ví dụ Input:
        response=Response(), session_token="tok_abc123"
    Ví dụ Output:
        None (response được gắn header Set-Cookie với SESSION_COOKIE_NAME)
    """
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_expire_hours * 3600,
    )


# Bước 1: Trả về None nếu dt là None
# Bước 2: Giữ nguyên dt nếu đã có tzinfo, ngược lại gắn timezone.utc.
def _as_utc(dt: datetime | None) -> datetime | None:
    """Chuẩn hóa đối tượng datetime về múi giờ UTC (giữ nguyên None nếu đầu vào rỗng).

    Ví dụ Input:
        dt=datetime(2026, 1, 1, 12, 0, 0)
    Ví dụ Output:
        datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    """
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


# Bước 1: Tăng failed_login_count lên 1
# Bước 2: Nếu đạt ngưỡng login_max_attempts thì đặt locked_until theo login_lockout_minutes
# Bước 3: Commit thay đổi vào DB.
def _register_failed_attempt(parent: Parent, db: Session) -> None:
    """Tăng bộ đếm đăng nhập sai và khóa tạm tài khoản nếu vượt ngưỡng cho phép.

    Ví dụ Input:
        parent=Parent(id="p-1", failed_login_count=4), db=Session()
    Ví dụ Output:
        None (cập nhật failed_login_count và locked_until trong DB)
    """
    parent.failed_login_count = (parent.failed_login_count or 0) + 1
    if parent.failed_login_count >= settings.login_max_attempts:
        parent.locked_until = datetime.now(timezone.utc) + timedelta(
            minutes=settings.login_lockout_minutes
        )
    db.commit()

# Web
# Bước 1: Tìm tài khoản theo email và kiểm tra trạng thái khóa tạm thời (trả 423 nếu còn hiệu lực)
# Bước 2: Xác minh mật khẩu (nếu sai thì tăng bộ đếm lỗi và trả 401)
# Bước 3: Reset bộ đếm lỗi, tạo SessionModel mới, gắn cookie phiên và trả về csrf_token.
@router.post("/login")
@limiter.limit("10/minute")
def login(
    request: Request,
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """Xác thực thông tin đăng nhập phụ huynh, tạo session và cấp CSRF token.

    Ví dụ Input:
        payload=LoginRequest(email="parent@example.com", password="Secret123!")
    Ví dụ Output:
        {"message": "Đăng nhập thành công", "parent_id": "p-1", "role": "parent", ...}
    """
    now = datetime.now(timezone.utc)
    parent = db.query(Parent).filter(Parent.email == payload.email).first()

    locked_until = _as_utc(parent.locked_until) if parent else None
    if parent and locked_until and locked_until > now:
        remaining = int((locked_until - now).total_seconds() // 60) + 1
        raise HTTPException(
            status_code=423,
            detail=f"Tài khoản đang bị khóa tạm thời. Thử lại sau {remaining} phút.",
        )

    if not parent or not verify_password(payload.password, parent.password_hash):
        if parent:
            _register_failed_attempt(parent, db)
        raise HTTPException(status_code=401, detail="Email hoặc mật khẩu không đúng")

    parent.failed_login_count = 0
    parent.locked_until = None
    db.commit()

    session_token = generate_session_token()
    print(f"Generated session token: {session_token}")  # Debug: In ra session token mới tạo
    expires_at = now + timedelta(hours=settings.session_expire_hours)
    db.add(
        SessionModel(
            parent_id=parent.id,
            role=parent.role,
            session_token=session_token,
            expires_at=expires_at,
        )
    )
    db.commit()

    _set_session_cookie(response, session_token)
    csrf_token = generate_csrf_token(session_token)
    print(f"csrf_token ={csrf_token}")  # Debug: In ra thông tin cookie
    return {
        "message": "Đăng nhập thành công",
        "parent_id": parent.id,
        "role": parent.role,
        "csrf_token": csrf_token,
    }

# Web
# Bước 1: Đánh dấu db_session.revoked = True và commit
# Bước 2: Xóa cookie SESSION_COOKIE_NAME khỏi response và trả thông báo đã đăng xuất.
@router.post("/logout", dependencies=[Depends(csrf_protect)])
def logout(
    response: Response,
    db: Session = Depends(get_db),
    db_session: SessionModel = Depends(get_current_session),
):
    """Thu hồi phiên hiện tại trong DB và xóa cookie phiên khỏi trình duyệt.

    Ví dụ Input:
        db_session=SessionModel(id="s-1", revoked=False)
    Ví dụ Output:
        {"message": "Đã đăng xuất"}
    """
    db_session.revoked = True
    db.commit()
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"message": "Đã đăng xuất"}
