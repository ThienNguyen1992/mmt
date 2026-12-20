"""Hàm hỗ trợ xác thực phiên và phân quyền cho các route giao diện HTML Jinja2."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session as DBSession

from app.core.csrf import generate_csrf_token
from app.core.deps import ensure_password_current
from app.core.helpers import as_utc
from app.database import get_db
from app.models.misc import Session as SessionModel
from app.models.parent import Parent

# Tên cookie lưu mã phiên đăng nhập web của phụ huynh và chế độ xem của trẻ
SESSION_COOKIE_NAME = "ogk_session"


def get_optional_session(
    request: Request, db: DBSession = Depends(get_db)
) -> Optional[SessionModel]:
    """Lấy phiên đăng nhập hợp lệ từ cookie nếu có, trả về None nếu chưa đăng nhập/hết hạn.

    Ví dụ Input: request=<Request cookies={"ogk_session": "tok_abc"}>, db=<DBSession>
    Ví dụ Output: Session(id="...", role="parent") hoặc None
    """
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    sess = (
        db.query(SessionModel)
        .filter(
            SessionModel.session_token == token,
            SessionModel.revoked == False,  # noqa: E712
        )
        .first()
    )
    if sess is None:
        return None
    if as_utc(sess.expires_at) < datetime.now(timezone.utc):
        return None
    return sess


def get_optional_parent(request: Request, db: DBSession = Depends(get_db)) -> Optional[Parent]:
    """Trả về bản ghi Parent nếu phiên hiện tại thuộc vai trò phụ huynh, ngược lại là None.

    Ví dụ Input: request=<Request>, db=<DBSession>
    Ví dụ Output: Parent(id="...", email="ph@example.com") hoặc None
    """
    sess = get_optional_session(request, db)
    if sess is not None and sess.role == "admin":
        # Admin đã đăng nhập nhưng không có quyền nghiệp vụ phụ huynh -> 403 thay vì 401
        raise HTTPException(
            status_code=403, detail="Tài khoản quản trị không thao tác trên dữ liệu của trẻ"
        )
    if sess is not None and sess.role == "child-view":
        # Phiên trẻ chỉ đọc: đã đăng nhập nhưng không có quyền thao tác của phụ huynh -> 403 (không phải 401)
        raise HTTPException(status_code=403, detail="Chế độ trẻ em không có quyền phụ huynh")
    if not sess or sess.role != "parent":
        return None
    parent = db.query(Parent).filter(Parent.id == sess.parent_id).first()
    ensure_password_current(parent)
    return parent


def get_viewer_allow_password_change(
    request: Request, db: DBSession = Depends(get_db)
) -> SessionModel:
    """Như ``get_current_viewer`` nhưng KHÔNG chặn tài khoản chưa đổi mật khẩu tạm (dùng cho /auth/me).

    Ví dụ Input: request=<Request>, db=<DBSession>
    Ví dụ Output: Session(id="...", role="parent")
    """
    sess = get_optional_session(request, db)
    if not sess:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")
    return sess


def get_current_viewer(request: Request, db: DBSession = Depends(get_db)) -> SessionModel:
    """Trả về phiên đăng nhập hợp lệ (admin hoặc parent) cho dashboard, lỗi 401 nếu thiếu.

    Phụ huynh còn dùng mật khẩu tạm do admin đặt sẽ bị chặn 403 tới khi đổi mật khẩu.

    Ví dụ Input: request=<Request>, db=<DBSession>
    Ví dụ Output: Session(id="...", role="parent")
    """
    sess = get_viewer_allow_password_change(request, db)
    if sess.role == "parent":
        ensure_password_current(db.query(Parent).filter(Parent.id == sess.parent_id).first())
    return sess


def get_form_csrf(request: Request) -> str:
    """Tạo CSRF token gắn với cookie phiên hiện tại để nhúng vào form HTML.

    Ví dụ Input: request=<Request cookies={"ogk_session": "tok_abc"}>
    Ví dụ Output: "InRva19hYmMi.Z2...sig..."
    """
    return generate_csrf_token(request.cookies.get(SESSION_COOKIE_NAME, ""))
