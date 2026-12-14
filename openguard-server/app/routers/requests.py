"""Router quản lý và phê duyệt/từ chối yêu cầu xin mở khóa từ trẻ (/requests, NT3)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.csrf import validate_csrf_value
from app.core.dashboard_auth import (
    SESSION_COOKIE_NAME,
    get_optional_parent,
)
from app.core.ws_manager import manager
from app.database import get_db
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.child_request import ChildRequest
from app.models.event import Event, EventType
from app.models.parent import Parent
from app.schemas.policy import PolicyContent
from app.services.policy_service import create_new_policy_version, get_latest_policy

router = APIRouter(prefix="/requests", tags=["requests"])


@router.get("/api")
def list_requests_json(
    db: Session = Depends(get_db),
    parent: Parent | None = Depends(get_optional_parent),
):
    """Trả về danh sách tối đa 100 yêu cầu gần nhất của các trẻ thuộc tài khoản phụ huynh.

    Ví dụ Input:
        parent=Parent(id="p-1")
    Ví dụ Output:
        {"items": [{"id": "req-1", "request_type": "extra_time", "status": "pending", ...}]}
    """
    if parent is None:
        raise HTTPException(status_code=401, detail="Cần đăng nhập phụ huynh")
    rows = (
        db.query(ChildRequest)
        .join(Child, ChildRequest.child_id == Child.id)
        .filter(Child.parent_id == parent.id)
        .order_by(ChildRequest.created_at.desc())
        .limit(100)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "child_id": r.child_id,
                "device_id": r.device_id,
                "request_type": r.request_type,
                "subject": r.subject,
                "requested_minutes": r.requested_minutes,
                "status": r.status,
                "parent_note": r.parent_note,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/{request_id}/respond")
async def respond_child_request(
    request_id: str,
    request: Request,
    db: Session = Depends(get_db),
    parent: Parent | None = Depends(get_optional_parent),
):
    """Xử lý quyết định duyệt/từ chối yêu cầu của trẻ, cập nhật policy/lệnh và ghi log.

    Ví dụ Input:
        request_id="req-1", body={"action": "approve", "parent_note": "Đồng ý"}
    Ví dụ Output:
        {"request_id": "req-1", "status": "approved", "delivered": True, "policy_id": None}
    """
    if parent is None:
        raise HTTPException(status_code=401, detail="Cần đăng nhập phụ huynh")

    content_type = request.headers.get("content-type", "")
    is_json = "application/json" in content_type
    if is_json:
        body = await request.json()
        action = str(body.get("action", "")).strip().lower()
        note = str(body.get("parent_note", "")).strip() or None
        csrf_val = request.headers.get("X-CSRF-Token") or str(body.get("csrf_token", ""))
    else:
        form = await request.form()
        action = str(form.get("action", "")).strip().lower()
        note = str(form.get("parent_note", "")).strip() or None
        csrf_val = request.headers.get("X-CSRF-Token") or str(form.get("csrf_token", ""))

    sess_token = request.cookies.get(SESSION_COOKIE_NAME, "")
    if not validate_csrf_value(csrf_val, sess_token):
        raise HTTPException(status_code=403, detail="CSRF token thiếu hoặc không hợp lệ")

    child_req = (
        db.query(ChildRequest)
        .join(Child, ChildRequest.child_id == Child.id)
        .filter(ChildRequest.id == request_id, Child.parent_id == parent.id)
        .first()
    )
    if not child_req:
        raise HTTPException(status_code=404, detail="Không tìm thấy yêu cầu thuộc gia đình này")
    if child_req.status != "pending":
        raise HTTPException(status_code=409, detail="Yêu cầu này đã được xử lý trước đó")
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=422, detail="action phải là 'approve' hoặc 'reject'")

    now = datetime.now(timezone.utc)
    child_req.status = "approved" if action == "approve" else "rejected"
    child_req.parent_note = note
    child_req.responded_at = now

    delivered = False
    policy_id_for_event: str | None = None

    if action == "approve":
        if child_req.request_type == "extra_time":
            mins = child_req.requested_minutes or 15
            cmd = {
                "type": "add_minutes",
                "minutes": mins,
                "message": f"Parent approved {mins} extra minutes for you!",
                "issued_at": now.isoformat(),
            }
            delivered = await manager.enqueue_or_send_command(child_req.device_id, cmd)
            db.add(
                Event(
                    idempotency_key=f"override-{uuid.uuid4()}",
                    ts=now,
                    device_id=child_req.device_id,
                    child_id=child_req.child_id,
                    type=EventType.override_granted,
                    subject=child_req.subject,
                    duration_sec=mins * 60,
                )
            )
        elif child_req.request_type == "wrong_block":
            latest = get_latest_policy(db, child_req.device_id)
            content = (
                PolicyContent.model_validate(json.loads(latest.content_json))
                if latest
                else PolicyContent()
            )
            domain = child_req.subject.strip().lower()
            if domain and domain not in content.domain_rules.custom_allowed_domains:
                content.domain_rules.custom_allowed_domains.append(domain)
            new_policy = create_new_policy_version(db, child_req.device_id, content, commit=False)
            policy_id_for_event = new_policy.id
            db.add(
                Event(
                    idempotency_key=f"override-{uuid.uuid4()}",
                    ts=now,
                    device_id=child_req.device_id,
                    child_id=child_req.child_id,
                    type=EventType.override_granted,
                    subject=domain,
                    policy_id=policy_id_for_event,
                )
            )
            delivered = await manager.enqueue_or_send_command(
                child_req.device_id,
                {
                    "type": "policy_updated",
                    "message": f"Parent unblocked '{domain}'!",
                    "issued_at": now.isoformat(),
                },
            )
    else:
        if child_req.request_type == "extra_time":
            mins = child_req.requested_minutes or 15
            reject_msg = f"Parent declined your request for {mins} extra minutes."
        else:
            clean_subj = str(child_req.subject or "").removeprefix("wrong_block:")
            reject_msg = f"Parent declined your request for '{clean_subj}'."
        delivered = await manager.enqueue_or_send_command(
            child_req.device_id,
            {
                "type": "request_rejected",
                "subject": child_req.subject,
                "message": reject_msg,
                "issued_at": now.isoformat(),
            },
        )

    ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=child_req.child_id,
            actor_role=parent.role,
            action="respond_child_request",
            ip_address=ip,
            old_value="pending",
            new_value=json.dumps(
                {
                    "request_id": child_req.id,
                    "type": child_req.request_type,
                    "subject": child_req.subject,
                    "status": child_req.status,
                },
                ensure_ascii=False,
            ),
        )
    )
    db.commit()

    return {
        "request_id": child_req.id,
        "status": child_req.status,
        "delivered": delivered,
        "policy_id": policy_id_for_event,
    }
