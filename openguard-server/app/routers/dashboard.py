"""Router JSON API phục vụ giao diện React Dashboard (/auth/me, /children, /devices)."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.csrf import csrf_protect, verify_csrf_token
from app.core.dashboard_auth import (
    SESSION_COOKIE_NAME,
    get_current_viewer,
    get_form_csrf,
    get_optional_parent,
    get_viewer_allow_password_change,
)
from app.core.deps import get_current_parent
from app.core.helpers import as_utc, get_client_ip, get_owned_device, iso_utc
from app.database import get_db
from app.models.audit import AuditLog
from app.models.child import Child, has_duplicate_child_name
from app.models.child_request import ChildRequest
from app.models.device import Device
from app.models.device_alert import DeviceAlert
from app.models.enrollment import EnrollmentCode
from app.models.misc import Session as SessionModel
from app.models.parent import Parent
from app.schemas.policy import PolicyContent
from app.services.policy_service import get_latest_policy

# Ngưỡng thời gian (giây) kể từ lần heartbeat cuối để coi thiết bị đang trực tuyến.
ONLINE_THRESHOLD_SEC = 120

router = APIRouter(tags=["dashboard"])


# Bước 1: Trả về False nếu last_seen_at là None
def _parse_detail(raw: str | None) -> dict | None:
    """Đọc detail_json của cảnh báo; hỏng hoặc trống thì trả None."""
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


# Bước 2: Chuẩn hóa last_seen_at sang UTC và kiểm tra khoảng cách tới now <= ONLINE_THRESHOLD_SEC.
def _is_device_online(last_seen_at: datetime | None, now: datetime) -> bool:
    """Kiểm tra thiết bị có đang online dựa vào dấu thời gian heartbeat gần nhất.

    Ví dụ Input:
        last_seen_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc), now=...+30s
    Ví dụ Output:
        True
    """
    if last_seen_at is None:
        return False
    return (now - as_utc(last_seen_at)).total_seconds() <= ONLINE_THRESHOLD_SEC


# Web
# Bước 1: Truy vấn Parent theo viewer.parent_id
# Bước 2: Trả về parent_id, email, role và csrf_token hiện tại.
@router.get("/auth/me")
def api_me(
    request: Request,
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_viewer_allow_password_change),
):
    """Trả về thông tin tài khoản đang đăng nhập (admin hoặc phụ huynh) và CSRF token.

    Ví dụ Input:
        viewer=SessionModel(parent_id="p-1", role="parent")
    Ví dụ Output:
        {"parent_id": "p-1", "email": "p@example.com", "role": "parent", "csrf_token": "..."}
    """
    parent = db.query(Parent).filter(Parent.id == viewer.parent_id).first()
    return {
        "parent_id": viewer.parent_id,
        "email": parent.email if parent else "",
        "role": viewer.role,
        "child_id": viewer.child_id,
        "totp_enabled": bool(parent.totp_enabled) if parent else False,
        "must_change_password": bool(parent.must_change_password) if parent else False,
        "csrf_token": get_form_csrf(request),
    }


# Web
# Bước 1: Kiểm tra viewer thuộc tài khoản role="parent" (403 nếu không)
# Bước 2: Lấy danh sách trẻ, đánh dấu hết hạn các ChildRequest quá hạn và đếm yêu cầu chờ còn lại
# Bước 3: Tổng hợp thiết bị đang hoạt động, trạng thái trực tuyến và cảnh báo chưa xác nhận.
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
    children_q = db.query(Child).filter(Child.parent_id == viewer.parent_id)
    if viewer.role == "child-view" and viewer.child_id:
        children_q = children_q.filter(Child.id == viewer.child_id)
    children = children_q.order_by(Child.created_at).all()
    child_ids = [c.id for c in children]

    pending_requests_count = 0
    if child_ids:
        from app.routers.requests import is_extra_time_expired, local_today_str

        today_str = local_today_str()
        pending_rows = (
            db.query(ChildRequest)
            .filter(ChildRequest.child_id.in_(child_ids), ChildRequest.status == "pending")
            .all()
        )
        expired_any = False
        for req in pending_rows:
            if is_extra_time_expired(req, today_str):
                req.status = "expired"
                expired_any = True
            else:
                pending_requests_count += 1
        if expired_any:
            db.commit()

    devices_by_child: dict[str, list[Device]] = {cid: [] for cid in child_ids}
    active_enroll_by_child: dict[str, dict[str, object]] = {}
    if child_ids:
        for dev in (
            db.query(Device)
            .filter(Device.child_id.in_(child_ids), Device.is_active == True)  # noqa: E712
            .all()
        ):
            devices_by_child[dev.child_id].append(dev)
        if viewer.role == "parent":
            enroll_rows = (
                db.query(EnrollmentCode)
                .filter(
                    EnrollmentCode.parent_id == viewer.parent_id,
                    EnrollmentCode.child_id.in_(child_ids),
                    EnrollmentCode.used == False,  # noqa: E712
                )
                .order_by(EnrollmentCode.created_at.desc())
                .all()
            )
            for row in enroll_rows:
                if row.child_id in active_enroll_by_child:
                    continue
                exp = as_utc(row.expires_at)
                if exp > now:
                    active_enroll_by_child[row.child_id] = {
                        "code": row.code,
                        "expires_at": iso_utc(exp),
                        "expires_in_sec": max(0, int((exp - now).total_seconds())),
                    }

    items = []
    for child in children:
        devices = devices_by_child.get(child.id, [])
        items.append(
            {
                "id": child.id,
                "name": child.name,
                "age_group": child.age_group,
                "active_enrollment_code": active_enroll_by_child.get(child.id),
                "devices": [
                    {
                        "id": d.id,
                        "name": d.name,
                        "is_active": d.is_active,
                        "is_online": d.is_active and _is_device_online(d.last_seen_at, now),
                        "is_locked": bool(d.is_locked),
                    }
                    for d in devices
                ],
            }
        )
    return {
        "children": items,
        "pending_requests_count": pending_requests_count,
        "alerts": [] if viewer.role == "child-view" else _fetch_unread_alerts(db, child_ids),
    }

# Bước 1: Trả về rỗng nếu child_ids trống
# Bước 2: Truy vấn tối đa 20 DeviceAlert chưa xác nhận thuộc thiết bị đang hoạt động
# Bước 3: Chuẩn hóa thời gian created_at sang UTC và định dạng danh sách kết quả.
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
            Device.is_active == True,  # noqa: E712
        )
        .order_by(func.coalesce(DeviceAlert.last_occurred_at, DeviceAlert.created_at).desc())
        .limit(20)
        .all()
    )
    result = []
    for alert, device, child in rows:
        ts = as_utc(alert.created_at)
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
                "occurrences": int(alert.occurrences or 1),
                "last_occurred_at": iso_utc(alert.last_occurred_at) or ts.isoformat(),
                "reconnected_at": iso_utc(alert.reconnected_at),
                "detail": _parse_detail(alert.detail_json),
            }
        )
    return result

# Web
# Bước 1: Lấy danh sách child_id thuộc viewer.parent_id
# Bước 2: Gọi _fetch_unread_alerts và trả về danh sách cảnh báo chưa đọc.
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
    if viewer.role == "child-view":
        return {"alerts": []}
    child_ids = [
        row[0]
        for row in db.query(Child.id).filter(Child.parent_id == viewer.parent_id).all()
    ]
    return {"alerts": _fetch_unread_alerts(db, child_ids)}

# Web
# Bước 1: Tìm DeviceAlert khớp alert_id và thuộc con của phụ huynh (404 nếu không thấy)
# Bước 2: Đánh dấu acknowledged=True, ghi acknowledged_at và commit DB.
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


# Web
# Bước 1: Kiểm tra đăng nhập phụ huynh (401) và xác thực CSRF token (403)
# Bước 2: Đọc JSON body, kiểm tra tên trẻ không rỗng (422) và không trùng (409)
# Bước 3: Tạo bản ghi Child mới, ghi AuditLog, commit và trả về thông tin trẻ.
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
    verify_csrf_token(request, sess_token)

    body = await request.json()
    cleaned_name = str(body.get("name", "")).strip()
    if not cleaned_name:
        raise HTTPException(status_code=422, detail="Tên trẻ không được rỗng")
    if has_duplicate_child_name(db, parent.id, cleaned_name):
        raise HTTPException(status_code=409, detail="Hồ sơ trẻ với tên này đã tồn tại")
    raw_age = str(body.get("age_group", "6-11"))
    normalized_age = raw_age if raw_age in ("6-11", "12-15") else "6-11"

    child = Child(parent_id=parent.id, age_group=normalized_age)
    child.name = cleaned_name
    db.add(child)
    db.flush()

    ip = get_client_ip(request)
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


# Web
# Bước 1: Kiểm tra đăng nhập phụ huynh (401) và quyền sở hữu thiết bị (404)
# Bước 2: Lấy policy mới nhất hoặc mặc định từ PolicyContent và trả về thông tin policy.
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
    device = get_owned_device(db, device_id, parent.id)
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
