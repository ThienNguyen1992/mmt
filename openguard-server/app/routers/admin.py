"""Router quản trị (vai trò ``admin``): quản lý tài khoản phụ huynh và hồ sơ trẻ.

Admin là vai trò vận hành hệ thống, theo nguyên tắc tối thiểu quyền:
- ĐƯỢC: liệt kê / tạo tài khoản phụ huynh, mở khóa tài khoản bị khóa do nhập sai mật khẩu,
  tạo hồ sơ trẻ cho một phụ huynh.
- KHÔNG ĐƯỢC: xem báo cáo, sự kiện, nhật ký của trẻ; sửa policy; gửi lệnh tới thiết bị
  (mọi API đó dùng ``get_current_parent`` / kiểm tra quyền sở hữu và trả 403 cho admin).

Mọi thao tác của admin lên một tài khoản phụ huynh được ghi vào nhật ký kiểm toán của chính
phụ huynh đó (``actor_role="admin"``) để phụ huynh và trẻ cùng thấy (NT5).
"""

from __future__ import annotations

import math

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.csrf import csrf_protect
from app.core.deps import get_current_admin
from app.core.helpers import as_utc, get_client_ip, iso_utc
from app.core.security import hash_password
from app.database import get_db
from app.models.child import Child, has_duplicate_child_name
from app.models.device import Device
from app.models.parent import Parent, utc_now
from app.schemas.auth import RegisterRequest, RegisterResponse
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/admin", tags=["admin"])


class AdminCreateChildRequest(BaseModel):
    """Yêu cầu tạo hồ sơ trẻ cho một tài khoản phụ huynh."""

    parent_id: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=100)
    age_group: str = Field(default="6-11")


def _is_locked(parent: Parent) -> bool:
    """Tài khoản phụ huynh có đang bị khóa tạm do nhập sai mật khẩu không.

    Ví dụ Output: True
    """
    if parent.locked_until is None:
        return False
    return as_utc(parent.locked_until) > utc_now()

# Web (Admin)
# Bước 1: Truy vấn tổng số tài khoản role="parent" và tính phân trang
# Bước 2: Đếm số thiết bị đang hoạt động theo từng child_id
# Bước 3: Lấy danh sách phụ huynh theo trang và ghép thông tin trẻ cùng số thiết bị.
@router.get("/parents")
def admin_list_parents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    _admin: Parent = Depends(get_current_admin),
):
    """Liệt kê tài khoản phụ huynh kèm số trẻ, số thiết bị và trạng thái khóa (chỉ admin).

    Không trả về dữ liệu hoạt động của trẻ (sự kiện, báo cáo, policy).

    Ví dụ Output:
        {"page": 1, "pages": 1, "page_size": 10, "total": 1,
         "items": [{"id": "p-1", "email": "ph@example.com", "locked": False,
                    "children": [{"id": "c-1", "name": "Bé An", "age_group": "6-11",
                                  "device_count": 1}]}]}
    """
    base_q = db.query(Parent).filter(Parent.role == "parent")
    total = int(base_q.count() or 0)
    pages = max(1, math.ceil(total / page_size))
    current_page = min(max(1, page), pages)

    device_counts = dict(
        db.query(Device.child_id, func.count(Device.id))
        .filter(Device.is_active == True)  # noqa: E712
        .group_by(Device.child_id)
        .all()
    )

    parents = (
        base_q.order_by(Parent.created_at.asc())
        .offset((current_page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    parent_ids = [p.id for p in parents]
    children_by_parent: dict[str, list[Child]] = {pid: [] for pid in parent_ids}
    if parent_ids:
        for child in (
            db.query(Child)
            .filter(Child.parent_id.in_(parent_ids))
            .order_by(Child.created_at)
            .all()
        ):
            children_by_parent[child.parent_id].append(child)

    items = []
    for p in parents:
        children = children_by_parent.get(p.id, [])
        items.append(
            {
                "id": p.id,
                "email": p.email,
                "created_at": iso_utc(p.created_at),
                "locked": _is_locked(p),
                "must_change_password": bool(p.must_change_password),
                "failed_login_count": int(p.failed_login_count or 0),
                "children": [
                    {
                        "id": c.id,
                        "name": c.name,
                        "age_group": c.age_group,
                        "device_count": int(device_counts.get(c.id, 0)),
                    }
                    for c in children
                ],
            }
        )
    return {
        "page": current_page,
        "pages": pages,
        "page_size": page_size,
        "total": total,
        "items": items,
    }


# Web (Admin)
# Bước 1: Kiểm tra email đã tồn tại trong DB (trả 409 nếu trùng)
# Bước 2: Tạo bản ghi Parent với mật khẩu băm Argon2id và flush
# Bước 3: Ghi AuditLog hành động admin_create_parent, commit và trả về RegisterResponse.
@router.post("/parents", response_model=RegisterResponse, status_code=201)
def admin_create_parent(
    request: Request,
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    admin: Parent = Depends(get_current_admin),
    _: None = Depends(csrf_protect),
):
    """Admin tạo tài khoản phụ huynh mới (mật khẩu ≥ 10 ký tự, băm Argon2id).

    Ví dụ Input: payload=RegisterRequest(email="ph2@example.com", password="MatKhau123!")
    Ví dụ Output: RegisterResponse(id="p-2", email="ph2@example.com", role="parent")
    """
    if db.query(Parent).filter(Parent.email == payload.email).first():
        raise HTTPException(status_code=409, detail="Email đã được đăng ký")

    # Mật khẩu do admin đặt chỉ là mật khẩu tạm: phụ huynh phải đổi ở lần đăng nhập đầu tiên
    parent = Parent(
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="parent",
        must_change_password=True,
    )
    db.add(parent)
    db.flush()
    record_audit_log(
        db,
        parent_id=parent.id,
        child_id=None,
        actor_role=admin.role,
        action="admin_create_parent",
        ip_address=get_client_ip(request),
        new_value=f"email={parent.email}",
    )
    db.commit()
    db.refresh(parent)
    return RegisterResponse(id=parent.id, email=parent.email, role=parent.role)


# Web (Admin)
# Bước 1: Tìm tài khoản phụ huynh theo parent_id và role="parent" (trả 404 nếu không thấy)
# Bước 2: Đặt lại failed_login_count=0 và locked_until=None
# Bước 3: Ghi AuditLog mở khóa tài khoản, commit và trả kết quả.
@router.post("/parents/{parent_id}/unlock")
def admin_unlock_parent(
    parent_id: str,
    request: Request,
    db: Session = Depends(get_db),
    admin: Parent = Depends(get_current_admin),
    _: None = Depends(csrf_protect),
):
    """Mở khóa tài khoản phụ huynh bị khóa tạm 15 phút do nhập sai mật khẩu 5 lần.

    Ví dụ Input: parent_id="p-1"
    Ví dụ Output: {"id": "p-1", "locked": False}
    """
    parent = db.query(Parent).filter(Parent.id == parent_id, Parent.role == "parent").first()
    if not parent:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản phụ huynh")
    old = f"failed_login_count={parent.failed_login_count},locked={_is_locked(parent)}"
    parent.failed_login_count = 0
    parent.locked_until = None
    record_audit_log(
        db,
        parent_id=parent.id,
        child_id=None,
        actor_role=admin.role,
        action="admin_unlock_parent",
        ip_address=get_client_ip(request),
        old_value=old,
        new_value="failed_login_count=0,locked=False",
    )
    db.commit()
    return {"id": parent.id, "locked": False}


# Web (Admin)
# Bước 1: Kiểm tra phụ huynh đích tồn tại (404) và tên trẻ hợp lệ, không trùng (422/409)
# Bước 2: Chuẩn hóa age_group ("6-11" hoặc "12-15") và tạo bản ghi Child mới
# Bước 3: Ghi AuditLog admin_create_child, commit và trả về thông tin trẻ.
@router.post("/children", status_code=201)
def admin_create_child(
    request: Request,
    payload: AdminCreateChildRequest,
    db: Session = Depends(get_db),
    admin: Parent = Depends(get_current_admin),
    _: None = Depends(csrf_protect),
):
    """Admin tạo hồ sơ trẻ cho tài khoản phụ huynh chỉ định (tên trẻ mã hóa AES-GCM).

    Ví dụ Input: payload=AdminCreateChildRequest(parent_id="p-1", name="Bé An")
    Ví dụ Output: {"id": "c-1", "parent_id": "p-1", "name": "Bé An", "age_group": "6-11"}
    """
    target = (
        db.query(Parent).filter(Parent.id == payload.parent_id, Parent.role == "parent").first()
    )
    if not target:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản phụ huynh")
    cleaned_name = payload.name.strip()
    if not cleaned_name:
        raise HTTPException(status_code=422, detail="Tên trẻ không được rỗng")
    if has_duplicate_child_name(db, target.id, cleaned_name):
        raise HTTPException(status_code=409, detail="Hồ sơ trẻ với tên này đã tồn tại")
    age_group = payload.age_group if payload.age_group in ("6-11", "12-15") else "6-11"

    child = Child(parent_id=target.id, age_group=age_group)
    child.name = cleaned_name
    db.add(child)
    db.flush()
    record_audit_log(
        db,
        parent_id=target.id,
        child_id=child.id,
        actor_role=admin.role,
        action="admin_create_child",
        ip_address=get_client_ip(request),
        new_value=f"age_group={age_group}",
    )
    db.commit()
    return {"id": child.id, "parent_id": target.id, "name": child.name, "age_group": age_group}
