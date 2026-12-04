"""Privacy deletion & NT5 JSON transparency export endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.core.csrf import validate_csrf_value
from app.core.dashboard_auth import (
    SESSION_COOKIE_NAME,
    get_current_viewer,
    get_optional_parent,
)
from app.core.ws_manager import manager
from app.database import get_db
from app.models.child import Child
from app.models.child_request import ChildRequest
from app.models.device import Device
from app.models.event import Event
from app.models.misc import Session as SessionModel
from app.models.parent import Parent
from app.routers.reports import authorize_child_report_access
from app.services import report_service
from app.services.audit_service import list_audit_logs_for_viewer, record_audit_log

router = APIRouter(tags=["privacy"])


@router.post("/privacy/{child_id}/delete-all")
async def delete_all_child_data(
    child_id: str,
    request: Request,
    db: Session = Depends(get_db),
    parent: Parent | None = Depends(get_optional_parent),
):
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

    if is_json or "application/json" in request.headers.get("accept", ""):
        return {
            "child_id": child.id,
            "deleted_events": int(deleted_events),
            "deleted_requests": int(deleted_requests),
            "devices_notified": len(devices),
        }
    return RedirectResponse(url="/dashboard", status_code=303)


@router.get("/dashboard/transparency/{child_id}/export.json")
def export_transparency_json(
    child_id: str,
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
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
