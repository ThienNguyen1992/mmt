"""Các FastAPI dependency dùng để xác thực phiên Web và thiết bị Agent qua JWT."""

from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException, Request
from jwt import PyJWTError
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database import get_db
from app.models.device import Device
from app.models.misc import Session as SessionModel
from app.models.parent import Parent


def _as_utc(dt: datetime) -> datetime:
    """Chuẩn hóa đối tượng datetime về múi giờ UTC nếu chưa có tzinfo.

    Ví dụ Input: dt=datetime(2026, 12, 1, 10, 0)
    Ví dụ Output: datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    """
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def get_current_session(request: Request, db: Session = Depends(get_db)) -> SessionModel:
    """Lấy session hợp lệ từ cookie ogk_session (chưa bị thu hồi và chưa hết hạn).

    Ví dụ Input: request=<Request cookies={"ogk_session": "tok_abc"}>, db=<Session>
    Ví dụ Output: Session(id="...", role="parent", revoked=False)
    """
    token = request.cookies.get("ogk_session")
    if not token:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")

    db_session = (
        db.query(SessionModel)
        .filter(
            SessionModel.session_token == token,
            SessionModel.revoked == False,  # noqa: E712
        )
        .first()
    )
    if not db_session or _as_utc(db_session.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Phiên đăng nhập đã hết hạn")
    return db_session


def get_current_parent(
    db_session: SessionModel = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> Parent:
    """Chỉ cho phép vai trò parent — chặn child-view thao tác ghi/quản trị.

    Ví dụ Input: db_session=Session(role="parent", parent_id="p-1"), db=<Session>
    Ví dụ Output: Parent(id="p-1", email="ph@example.com")
    """
    if db_session.role != "parent":
        detail = (
            "Tài khoản quản trị không thao tác trên dữ liệu của trẻ"
            if db_session.role == "admin"
            else "Vai trò child-view chỉ có quyền xem"
        )
        raise HTTPException(status_code=403, detail=detail)
    parent = db.query(Parent).filter(Parent.id == db_session.parent_id).first()
    if not parent:
        raise HTTPException(status_code=401, detail="Tài khoản không tồn tại")
    return parent


def get_current_admin(
    db_session: SessionModel = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> Parent:
    """Chỉ cho phép vai trò admin (quản lý tài khoản, không xem dữ liệu hoạt động của trẻ).

    Ví dụ Input: db_session=Session(role="admin", parent_id="a-1"), db=<Session>
    Ví dụ Output: Parent(id="a-1", email="admin@example.com", role="admin")
    """
    if db_session.role != "admin":
        raise HTTPException(status_code=403, detail="Yêu cầu quyền quản trị (admin)")
    admin = db.query(Parent).filter(Parent.id == db_session.parent_id).first()
    if not admin or admin.role != "admin":
        raise HTTPException(status_code=403, detail="Yêu cầu quyền quản trị (admin)")
    return admin


def get_current_viewer(
    db_session: SessionModel = Depends(get_current_session),
) -> SessionModel:
    """Cho phép parent hoặc child-view (trả về SessionModel để kiểm tra child_id).

    Ví dụ Input: db_session=Session(role="child-view", child_id="c-1")
    Ví dụ Output: Session(role="child-view", child_id="c-1")
    """
    if db_session.role not in ("parent", "child-view"):
        raise HTTPException(status_code=403, detail="Không có quyền truy cập")
    return db_session


def get_current_device(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Device:
    """Xác thực thiết bị Agent qua Bearer JWT và kiểm tra thiết bị còn đang hoạt động.

    Ví dụ Input: authorization="Bearer eyJhbGci...", db=<Session>
    Ví dụ Output: Device(id="dev-1", child_id="c-1", is_active=True)
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Thiếu access token")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(status_code=401, detail="Thiếu access token")
    try:
        payload = decode_access_token(token)
    except PyJWTError as exc:
        raise HTTPException(
            status_code=401, detail="Access token không hợp lệ hoặc hết hạn"
        ) from exc

    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Loại token không hợp lệ")

    device_id = payload.get("sub")
    if not device_id:
        raise HTTPException(status_code=401, detail="Access token thiếu định danh thiết bị")

    device = (
        db.query(Device)
        .filter(Device.id == device_id, Device.is_active == True)  # noqa: E712
        .first()
    )
    if not device:
        raise HTTPException(status_code=401, detail="Thiết bị không tồn tại hoặc đã bị gỡ")
    return device
