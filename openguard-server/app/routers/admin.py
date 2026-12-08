"""Admin-only endpoints: create parent accounts and assign child profiles to parents."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.csrf import csrf_protect
from app.core.deps import get_current_admin
from app.core.security import hash_password
from app.database import get_db
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.parent import Parent
from app.schemas.auth import RegisterRequest, RegisterResponse

router = APIRouter(prefix="/admin", tags=["admin"])


class AdminCreateChildRequest(BaseModel):
    parent_id: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=100)
    age_group: str = Field(default="6-11")


@router.get("/parents")
def admin_list_parents(
    db: Session = Depends(get_db),
    _admin: Parent = Depends(get_current_admin),
):
    """Liệt kê toàn bộ tài khoản phụ huynh và danh sách bé trực thuộc (chỉ Admin)."""
    parents = (
        db.query(Parent).filter(Parent.role == "parent").order_by(Parent.created_at.asc()).all()
    )
    items = []
    for p in parents:
        children = db.query(Child).filter(Child.parent_id == p.id).order_by(Child.created_at).all()
        items.append(
            {
                "id": p.id,
                "email": p.email,
                "created_at": p.created_at.isoformat(),
                "children": [
                    {"id": c.id, "name": c.name, "age_group": c.age_group} for c in children
                ],
            }
        )
    return {"items": items}


@router.post("/parents", response_model=RegisterResponse, status_code=201)
def admin_create_parent(
    request: Request,
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    admin: Parent = Depends(get_current_admin),
    _: None = Depends(csrf_protect),
):
    """Chỉ Admin được tạo tài khoản Phụ huynh mới."""
    existing = db.query(Parent).filter(Parent.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email đã được đăng ký")

    parent = Parent(
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="parent",
    )
    db.add(parent)
    db.flush()

    ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            parent_id=admin.id,
            actor_role=admin.role,
            action="admin_create_parent",
            ip_address=ip,
            new_value=f"email={parent.email}",
        )
    )
    db.commit()
    db.refresh(parent)
    return RegisterResponse(id=parent.id, email=parent.email, role=parent.role)


@router.post("/children", status_code=201)
def admin_create_child(
    request: Request,
    payload: AdminCreateChildRequest,
    db: Session = Depends(get_db),
    admin: Parent = Depends(get_current_admin),
    _: None = Depends(csrf_protect),
):
    """Admin tạo hồ sơ bé cho tài khoản phụ huynh chỉ định."""
    target_parent = (
        db.query(Parent).filter(Parent.id == payload.parent_id, Parent.role == "parent").first()
    )
    if not target_parent:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản phụ huynh")

    cleaned_name = payload.name.strip()
    if not cleaned_name:
        raise HTTPException(status_code=422, detail="Tên trẻ không được rỗng")
    normalized_age = payload.age_group if payload.age_group in ("6-11", "12-15") else "6-11"

    child = Child(parent_id=target_parent.id, age_group=normalized_age)
    child.name = cleaned_name
    db.add(child)
    db.flush()

    ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            parent_id=admin.id,
            child_id=child.id,
            actor_role=admin.role,
            action="admin_create_child",
            ip_address=ip,
            new_value=f"parent_id={target_parent.id},age_group={normalized_age}",
        )
    )
    db.commit()
    return {
        "id": child.id,
        "parent_id": target_parent.id,
        "name": child.name,
        "age_group": child.age_group,
    }
