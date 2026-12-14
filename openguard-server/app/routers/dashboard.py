"""Router JSON API phục vụ giao diện React Dashboard (/auth/me, /children, /devices)."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.csrf import csrf_protect, validate_csrf_value
from app.core.dashboard_auth import (
    SESSION_COOKIE_NAME,
    get_current_viewer,
    get_form_csrf,
    get_optional_parent,
)
from app.core.deps import get_current_parent
from app.database import get_db
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.child_request import ChildRequest
from app.models.device import Device
from app.models.device_alert import DeviceAlert
from app.models.misc import Session as SessionModel
from app.models.parent import Parent
from app.schemas.policy import PolicyContent
from app.services.policy_service import get_latest_policy

# Ngưỡng thời gian (giây) kể từ lần heartbeat cuối để coi thiết bị đang trực tuyến.
ONLINE_THRESHOLD_SEC = 120

router = APIRouter(tags=["dashboard"])


def _is_device_online(last_seen_at: datetime | None, now: datetime) -> bool:
    """Kiểm tra thiết bị có đang online dựa vào dấu thời gian heartbeat gần nhất.

    Ví dụ Input:
        last_seen_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc), now=...+30s
    Ví dụ Output:
        True
    """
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
    """Trả về thông tin người dùng hiện tại (phụ huynh hoặc child-view) và CSRF token.

    Ví dụ Input:
        viewer=SessionModel(parent_id="p-1", role="parent", child_id=None)
    Ví dụ Output:
        {"parent_id": "p-1", "email": "p@example.com", "role": "parent", "csrf_token": "..."}
    """
    print(f"api_me: viewer={viewer}")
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
    """Trả về tổng quan danh sách trẻ, trạng thái thiết bị, yêu cầu chờ và cảnh báo.

    Ví dụ Input:
        viewer=SessionModel(parent_id="p-1", role="parent")
    Ví dụ Output:
        {"children": [...], "pending_requests_count": 1, "alerts": [...]}
    """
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
    return {
        "children": items,
        "pending_requests_count": pending_requests_count,
        "alerts": _fetch_unread_alerts(db, child_ids),
    }


def _fetch_unread_alerts(db: Session, child_ids: list[str]) -> list[dict]:
    """Truy vấn tối đa 20 cảnh báo thiết bị chưa xác nhận thuộc danh sách trẻ chỉ định.

    Ví dụ Input:
        db=Session(), child_ids=["child-1", "child-2"]
    Ví dụ Output:
        [{"id": "a-1", "device_id": "dev-1", "alert_type": "service_manager_stop", ...}]
    """
    if not child_ids:
        return []
    rows = (
        db.query(DeviceAlert, Device, Child)
        .join(Device, DeviceAlert.device_id == Device.id)
        .join(Child, DeviceAlert.child_id == Child.id)
        .filter(
            DeviceAlert.child_id.in_(child_ids),
            DeviceAlert.acknowledged == False,  # noqa: E712
        )
        .order_by(DeviceAlert.created_at.desc())
        .limit(20)
        .all()
    )
    result = []
    for alert, device, child in rows:
        ts = (
            alert.created_at
            if alert.created_at.tzinfo
            else alert.created_at.replace(tzinfo=timezone.utc)
        )
        result.append(
            {
                "id": alert.id,
                "device_id": alert.device_id,
                "device_name": device.name,
                "child_id": alert.child_id,
                "child_name": child.name,
                "alert_type": alert.alert_type,
                "message": alert.message,
                "created_at": ts.isoformat(),
            }
        )
    return result


@router.get("/devices/alerts")
def api_list_device_alerts(
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    """Lấy danh sách các cảnh báo ngắt kết nối chưa xác nhận trong phạm vi phiên xem.

    Ví dụ Input:
        viewer=SessionModel(parent_id="p-1", role="parent")
    Ví dụ Output:
        {"alerts": [{"id": "a-1", "device_name": "PC-BeAn", ...}]}
    """
    query = db.query(Child.id).filter(Child.parent_id == viewer.parent_id)
    if viewer.role == "child-view" and viewer.child_id:
        query = query.filter(Child.id == viewer.child_id)
    child_ids = [row[0] for row in query.all()]
    return {"alerts": _fetch_unread_alerts(db, child_ids)}


@router.post("/devices/alerts/{alert_id}/ack", dependencies=[Depends(csrf_protect)])
def api_ack_device_alert(
    alert_id: str,
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Đánh dấu một cảnh báo thiết bị là đã đọc/xác nhận bởi phụ huynh.

    Ví dụ Input:
        alert_id="alert-1", parent=Parent(id="p-1")
    Ví dụ Output:
        {"status": "acknowledged", "alert_id": "alert-1"}
    """
    alert = (
        db.query(DeviceAlert)
        .join(Child, DeviceAlert.child_id == Child.id)
        .filter(DeviceAlert.id == alert_id, Child.parent_id == parent.id)
        .first()
    )
    if not alert:
        raise HTTPException(status_code=404, detail="Không tìm thấy cảnh báo")
    alert.acknowledged = True
    alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "acknowledged", "alert_id": alert.id}


@router.post("/children", status_code=201)
async def api_create_child(
    request: Request,
    db: Session = Depends(get_db),
    parent: Parent | None = Depends(get_optional_parent),
):
    """Tạo hồ sơ trẻ mới cho phụ huynh đang đăng nhập và ghi nhận AuditLog.

    Ví dụ Input:
        body={"name": "Bé An", "age_group": "6-11"}, parent=Parent(id="p-1")
    Ví dụ Output:
        {"id": "child-1", "name": "Bé An", "age_group": "6-11"}
    """
    if parent is None:
        raise HTTPException(status_code=401, detail="Cần đăng nhập tài khoản phụ huynh")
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
    """Trả về chính sách (policy) mới nhất của một thiết bị cho giao diện Dashboard.

    Ví dụ Input:
        device_id="dev-1", parent=Parent(id="p-1")
    Ví dụ Output:
        {"device_id": "dev-1", "version": 2, "signature": "...", "content": {...}}
    """
    if parent is None:
        raise HTTPException(status_code=401, detail="Cần đăng nhập tài khoản phụ huynh")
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
