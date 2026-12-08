"""JSON API router supporting the React frontend (/auth/me, /children, /devices/policy)."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.csrf import validate_csrf_value
from app.core.dashboard_auth import (
    SESSION_COOKIE_NAME,
    get_current_viewer,
    get_form_csrf,
    get_optional_parent,
)
from app.database import get_db
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.child_request import ChildRequest
from app.models.device import Device
from app.models.misc import Session as SessionModel
from app.models.parent import Parent
from app.schemas.policy import PolicyContent
from app.services.policy_service import get_latest_policy

ONLINE_THRESHOLD_SEC = 120

router = APIRouter(tags=["dashboard"])


def _is_device_online(last_seen_at: datetime | None, now: datetime) -> bool:
    if last_seen_at is None:
        return False
    seen = last_seen_at if last_seen_at.tzinfo else last_seen_at.replace(tzinfo=timezone.utc)
    return (now - seen).total_seconds() <= ONLINE_THRESHOLD_SEC


@router.get("/auth/me")
def api_me(
    request: Request,
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    parent = db.query(Parent).filter(Parent.id == viewer.parent_id).first()
    return {
        "parent_id": viewer.parent_id,
        "email": parent.email if parent else "",
        "role": viewer.role,
        "child_id": viewer.child_id,
        "csrf_token": get_form_csrf(request),
    }


@router.get("/children/overview")
def api_overview(
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    owner = db.query(Parent).filter(Parent.id == viewer.parent_id).first()
    if owner is None or owner.role != "parent":
        raise HTTPException(
            status_code=403, detail="Chỉ tài khoản phụ huynh mới được xem tổng quan trẻ"
        )
    now = datetime.now(timezone.utc)
    query = db.query(Child).filter(Child.parent_id == viewer.parent_id)
    if viewer.role == "child-view" and viewer.child_id:
        query = query.filter(Child.id == viewer.child_id)
    children = query.order_by(Child.created_at).all()
    child_ids = [c.id for c in children]

    pending_requests_count = 0
    if child_ids and viewer.role != "child-view":
        pending_requests_count = (
            db.query(ChildRequest)
            .filter(ChildRequest.child_id.in_(child_ids), ChildRequest.status == "pending")
            .count()
        )

    items = []
    for child in children:
        devices = db.query(Device).filter(Device.child_id == child.id).all()
        items.append(
            {
                "id": child.id,
                "name": child.name,
                "age_group": child.age_group,
                "devices": [
                    {
                        "id": d.id,
                        "name": d.name,
                        "is_active": d.is_active,
                        "is_online": d.is_active and _is_device_online(d.last_seen_at, now),
                    }
                    for d in devices
                ],
            }
        )
    return {"children": items, "pending_requests_count": pending_requests_count}


@router.post("/children", status_code=201)
async def api_create_child(
    request: Request,
    db: Session = Depends(get_db),
    parent: Parent | None = Depends(get_optional_parent),
):
    if parent is None:
        raise HTTPException(status_code=401, detail="Cần đăng nhập tài khoản phụ huynh")
    if parent.role != "parent":
        raise HTTPException(
            status_code=403, detail="Chỉ tài khoản phụ huynh mới được tạo hồ sơ trẻ"
        )
    sess_token = request.cookies.get(SESSION_COOKIE_NAME, "")
    csrf_val = request.headers.get("X-CSRF-Token", "")
    if not validate_csrf_value(csrf_val, sess_token):
        raise HTTPException(status_code=403, detail="CSRF token không hợp lệ")

    body = await request.json()
    cleaned_name = str(body.get("name", "")).strip()
    if not cleaned_name:
        raise HTTPException(status_code=422, detail="Tên trẻ không được rỗng")
    raw_age = str(body.get("age_group", "6-11"))
    normalized_age = raw_age if raw_age in ("6-11", "12-15") else "6-11"

    child = Child(parent_id=parent.id, age_group=normalized_age)
    child.name = cleaned_name
    db.add(child)
    db.flush()

    ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=child.id,
            actor_role=parent.role,
            action="create_child",
            ip_address=ip,
            new_value=f"age_group={normalized_age}",
        )
    )
    db.commit()
    return {"id": child.id, "name": child.name, "age_group": child.age_group}


@router.get("/devices/{device_id}/policy")
def api_get_device_policy(
    device_id: str,
    db: Session = Depends(get_db),
    parent: Parent | None = Depends(get_optional_parent),
):
    if parent is None:
        raise HTTPException(status_code=401, detail="Cần đăng nhập tài khoản phụ huynh")
    if parent.role != "parent":
        raise HTTPException(
            status_code=403, detail="Chỉ tài khoản phụ huynh mới được xem policy thiết bị"
        )
    device = (
        db.query(Device)
        .join(Child)
        .filter(Device.id == device_id, Child.parent_id == parent.id)
        .first()
    )
    if not device:
        raise HTTPException(status_code=404, detail="Không tìm thấy thiết bị")
    policy = get_latest_policy(db, device_id)
    content = json.loads(policy.content_json) if policy else PolicyContent().model_dump()
    return {
        "device_id": device.id,
        "device_name": device.name,
        "child_id": device.child_id,
        "version": policy.version if policy else 0,
        "signature": policy.signature if policy else None,
        "content": content,
    }
