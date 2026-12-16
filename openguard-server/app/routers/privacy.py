"""Router quyền riêng tư: xóa toàn bộ dữ liệu trẻ và xuất báo cáo minh bạch JSON (NT5)."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.csrf import validate_csrf_value
from app.core.dashboard_auth import (
    SESSION_COOKIE_NAME,
    get_current_viewer,
    get_optional_parent,
)
from app.core.ws_manager import manager
from app.database import get_db
from app.models.app_name import AppDisplayName
from app.models.child import Child
from app.models.child_request import ChildRequest
from app.models.device import Device
from app.models.device_alert import DeviceAlert
from app.models.event import Event
from app.models.misc import Session as SessionModel
from app.models.parent import Parent
from app.routers.reports import authorize_child_report_access
from app.services import report_service
from app.services.audit_service import list_audit_logs_for_viewer, record_audit_log

router = APIRouter(tags=["privacy"])


# Web
# Xóa toàn bộ dữ liệu hoạt động của trẻ theo yêu cầu phụ huynh:
# 1. Kiểm tra đăng nhập phụ huynh (401), đọc CSRF token từ header/JSON/form và xác thực với session cookie (403).
# 2. Kiểm tra hồ sơ Child thuộc tài khoản phụ huynh (404), sau đó xóa toàn bộ Event, AppDisplayName, DeviceAlert và ChildRequest của trẻ.
# 3. Gửi lệnh wipe_local_cache tới tất cả Device của trẻ qua manager, ghi AuditLog rồi commit và trả về số lượng đã xóa.
@router.post("/privacy/{child_id}/delete-all")
async def delete_all_child_data(
    child_id: str,
    request: Request,
    db: Session = Depends(get_db),
    parent: Parent | None = Depends(get_optional_parent),
):
    """Xóa toàn bộ Event và ChildRequest của trẻ, gửi lệnh xóa cache và ghi AuditLog.

    Ví dụ Input:
        child_id="child-1", parent=Parent(id="p-1")
    Ví dụ Output:
        {"child_id": "child-1", "deleted_events": 42, "deleted_requests": 3, ...}
    """
    if parent is None:
        raise HTTPException(status_code=401, detail="Cần đăng nhập tài khoản phụ huynh")

    content_type = request.headers.get("content-type", "")
    is_json = "application/json" in content_type
    csrf_val = request.headers.get("X-CSRF-Token")
    if not csrf_val:
        if is_json:
            body = await request.json()
            csrf_val = str(body.get("csrf_token", ""))
        else:
            form = await request.form()
            csrf_val = str(form.get("csrf_token", ""))

    sess_token = request.cookies.get(SESSION_COOKIE_NAME, "")
    if not validate_csrf_value(csrf_val, sess_token):
        raise HTTPException(status_code=403, detail="CSRF token thiếu hoặc không hợp lệ")

    child = db.query(Child).filter(Child.id == child_id, Child.parent_id == parent.id).first()
    if not child:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ trẻ thuộc tài khoản này")

    deleted_events = (
        db.query(Event).filter(Event.child_id == child.id).delete(synchronize_session=False)
    )
    db.query(AppDisplayName).filter(AppDisplayName.child_id == child.id).delete(
        synchronize_session=False
    )
    db.query(DeviceAlert).filter(DeviceAlert.child_id == child.id).delete(synchronize_session=False)
    deleted_requests = (
        db.query(ChildRequest)
        .filter(ChildRequest.child_id == child.id)
        .delete(synchronize_session=False)
    )

    devices = db.query(Device).filter(Device.child_id == child.id).all()
    now_iso = datetime.now(timezone.utc).isoformat()
    for dev in devices:
        await manager.enqueue_or_send_command(
            dev.id,
            {"type": "wipe_local_cache", "child_id": child.id, "issued_at": now_iso},
        )

    ip = request.client.host if request.client else "unknown"
    record_audit_log(
        db,
        parent_id=parent.id,
        child_id=child.id,
        actor_role=parent.role,
        action="delete_all_child_data",
        ip_address=ip,
        new_value=f"deleted_events={deleted_events},deleted_requests={deleted_requests}",
    )
    db.commit()

    return {
        "child_id": child.id,
        "deleted_events": int(deleted_events),
        "deleted_requests": int(deleted_requests),
        "devices_notified": len(devices),
    }


# Web
# Xuất báo cáo minh bạch dữ liệu của trẻ dưới dạng JSON:
# 1. Xác thực quyền truy cập báo cáo qua authorize_child_report_access và lấy tối đa 200 AuditLog qua list_audit_logs_for_viewer.
# 2. Tổng hợp thông tin trẻ, thống kê sử dụng/chặn từ report_service và danh sách audit_logs rồi trả về JSONResponse.
@router.get("/dashboard/transparency/{child_id}/export.json")
def export_transparency_json(
    child_id: str,
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    """Xuất toàn bộ thống kê sử dụng và nhật ký kiểm toán của trẻ dưới dạng JSON (NT5).

    Ví dụ Input:
        child_id="child-1", viewer=SessionModel(role="parent", parent_id="p-1")
    Ví dụ Output:
        JSONResponse({"child": {...}, "daily_apps": [...], "audit_logs": [...]})
    """
    child = authorize_child_report_access(child_id, viewer, db)
    logs = list_audit_logs_for_viewer(db, viewer, child_id=child.id, limit=200)

    payload = {
        "child": {"id": child.id, "name": child.name, "age_group": child.age_group},
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "daily_apps": report_service.get_daily_app_usage(db, child.id),
        "weekly_trend": report_service.get_weekly_trend(db, child.id),
        "top_apps": report_service.get_top_apps(db, child.id),
        "top_domains": report_service.get_top_domains(db, child.id),
        "blocked": {
            "domains": report_service.get_blocked_domains_summary(db, child.id),
            "apps": report_service.get_blocked_apps_summary(db, child.id),
        },
        "audit_logs": [
            {
                "action": item.action,
                "actor_role": item.actor_role,
                "ip_address": item.ip_address,
                "new_value": item.new_value,
                "created_at": item.created_at.isoformat(),
            }
            for item in logs
        ],
    }
    return JSONResponse(content=payload)
