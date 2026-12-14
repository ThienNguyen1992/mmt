"""Router xác thực phiên đăng nhập phụ huynh và chế độ xem cho trẻ (/auth)."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.core.csrf import csrf_protect, generate_csrf_token
from app.core.dashboard_auth import SESSION_COOKIE_NAME
from app.core.deps import get_current_parent, get_current_session
from app.core.rate_limit import limiter
from app.core.security import generate_session_token, hash_password, verify_password
from app.database import get_db
from app.models.child import Child
from app.models.misc import Session as SessionModel
from app.models.parent import Parent
from app.schemas.auth import (
    ChildViewLoginRequest,
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])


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


@router.post("/register", response_model=RegisterResponse, status_code=201)
@limiter.limit("5/minute")
def register(request: Request, payload: RegisterRequest, db: Session = Depends(get_db)):
    """Đăng ký tài khoản phụ huynh mới nếu email chưa tồn tại.

    Ví dụ Input:
        payload=RegisterRequest(email="parent@example.com", password="Secret123!")
    Ví dụ Output:
        RegisterResponse(id="p-1", email="parent@example.com", role="parent", ...)
    """
    existing = db.query(Parent).filter(Parent.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email đã được đăng ký")

    parent = Parent(
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="parent",
    )
    db.add(parent)
    db.commit()
    db.refresh(parent)
    return RegisterResponse.model_validate(parent)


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
    return {
        "message": "Đăng nhập thành công",
        "parent_id": parent.id,
        "role": parent.role,
        "csrf_token": generate_csrf_token(session_token),
    }


@router.post("/child-view", dependencies=[Depends(csrf_protect)])
@limiter.limit("10/minute")
def create_child_view_session(
    request: Request,
    payload: ChildViewLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Chuyển phiên phụ huynh sang chế độ xem chỉ đọc cho một hồ sơ trẻ (child-view).

    Ví dụ Input:
        payload=ChildViewLoginRequest(child_id="child-1"), parent=Parent(id="p-1")
    Ví dụ Output:
        {"message": "Đã bật chế độ xem cho trẻ", "role": "child-view", "child_id": "child-1", ...}
    """
    child = (
        db.query(Child).filter(Child.id == payload.child_id, Child.parent_id == parent.id).first()
    )
    if not child:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ trẻ")

    token = generate_session_token()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.session_expire_hours)
    db.add(
        SessionModel(
            parent_id=parent.id,
            child_id=child.id,
            role="child-view",
            session_token=token,
            expires_at=expires_at,
        )
    )
    db.commit()

    _set_session_cookie(response, token)
    return {
        "message": "Đã bật chế độ xem cho trẻ",
        "role": "child-view",
        "child_id": child.id,
        "csrf_token": generate_csrf_token(token),
    }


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
