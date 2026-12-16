"""Router quản lý và phê duyệt/từ chối yêu cầu xin mở khóa từ trẻ (/requests, NT3)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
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


# Lấy chuỗi ngày YYYY-MM-DD hiện tại theo múi giờ chỉ định:
# 1. Nếu có tz_offset_min thì tạo timezone lệch phút tương ứng và định dạng thời điểm hiện tại.
# 2. Nếu không có thì lấy thời điểm hiện tại theo múi giờ cục bộ của máy chủ.
def local_today_str(tz_offset_min: int | None = None) -> str:
    """Trả về ngày hiện tại YYYY-MM-DD theo múi giờ client (hoặc giờ máy chủ)."""
    if tz_offset_min is not None:
        tz = timezone(timedelta(minutes=int(tz_offset_min)))
        return datetime.now(tz).strftime("%Y-%m-%d")
    return datetime.now().astimezone().strftime("%Y-%m-%d")


# Lấy chuỗi ngày YYYY-MM-DD của một ChildRequest theo múi giờ:
# 1. Nếu bản ghi đã lưu requested_date thì trả về trực tiếp.
# 2. Ngược lại chuẩn hóa created_at về UTC nếu thiếu tzinfo rồi chuyển sang tz_offset_min (hoặc giờ cục bộ) và định dạng YYYY-MM-DD.
def request_local_date(req: ChildRequest, tz_offset_min: int | None = None) -> str:
    """Lấy ngày YYYY-MM-DD lúc gửi yêu cầu."""
    if req.requested_date:
        return req.requested_date
    dt = req.created_at
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    if tz_offset_min is not None:
        return dt.astimezone(timezone(timedelta(minutes=int(tz_offset_min)))).strftime("%Y-%m-%d")
    return dt.astimezone().strftime("%Y-%m-%d")


# Kiểm tra yêu cầu xin thêm giờ đã quá hạn trong ngày hay chưa:
# 1. Trả về False nếu request_type khác "extra_time" hoặc status khác "pending".
# 2. So sánh ngày của yêu cầu (request_local_date) nhỏ hơn today_str để xác định hết hạn.
def is_extra_time_expired(
    req: ChildRequest, today_str: str, tz_offset_min: int | None = None
) -> bool:
    """Chỉ `extra_time` ở trạng thái `pending` từ ngày hôm trước trở về trước mới hết hạn."""
    if req.request_type != "extra_time" or req.status != "pending":
        return False
    return request_local_date(req, tz_offset_min=tz_offset_min) < today_str


# Web
# Liệt kê tối đa 100 yêu cầu gần nhất của các trẻ thuộc phụ huynh:
# 1. Kiểm tra đăng nhập phụ huynh (401) và truy vấn ChildRequest thuộc parent_id theo created_at giảm dần.
# 2. Kiểm tra và cập nhật trạng thái thành "expired" (commit nếu có thay đổi) cho các yêu cầu extra_time quá hạn.
# 3. Trả về danh sách items đã chuẩn hóa ngày theo múi giờ.
@router.get("/api")
def list_requests_json(
    tz_offset_min: int | None = Query(default=None),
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
    today_str = local_today_str(tz_offset_min)
    rows = (
        db.query(ChildRequest)
        .join(Child, ChildRequest.child_id == Child.id)
        .filter(Child.parent_id == parent.id)
        .order_by(ChildRequest.created_at.desc())
        .limit(100)
        .all()
    )
    changed = False
    for r in rows:
        if is_extra_time_expired(r, today_str, tz_offset_min=tz_offset_min):
            r.status = "expired"
            changed = True
    if changed:
        db.commit()

    return {
        "items": [
            {
                "id": r.id,
                "child_id": r.child_id,
                "device_id": r.device_id,
                "request_type": r.request_type,
                "subject": r.subject,
                "requested_minutes": r.requested_minutes,
                "requested_date": request_local_date(r, tz_offset_min=tz_offset_min),
                "status": r.status,
                "parent_note": r.parent_note,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


# Web
# Xử lý phản hồi duyệt hoặc từ chối yêu cầu của trẻ:
# 1. Kiểm tra đăng nhập phụ huynh (401), đọc action/parent_note/csrf_token từ JSON hoặc form và xác thực CSRF (403).
# 2. Tìm ChildRequest thuộc phụ huynh (404), kiểm tra hết hạn extra_time trong ngày (cập nhật "expired" và trả 409), trạng thái pending (409) và action hợp lệ (422).
# 3. Cập nhật status/parent_note/responded_at; nếu approve thì gửi lệnh add_minutes + ghi Event (extra_time) hoặc thêm domain vào custom_allowed_domains, tạo policy mới, ghi Event và gửi lệnh policy_updated (wrong_block); nếu reject thì gửi lệnh request_rejected.
# 4. Ghi AuditLog hành động respond_child_request, commit và trả về kết quả xử lý.
@router.post("/{request_id}/respond")
async def respond_child_request(
    request_id: str,
    request: Request,
    tz_offset_min: int | None = Query(default=None),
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
    today_str = local_today_str(tz_offset_min)
    if is_extra_time_expired(child_req, today_str, tz_offset_min=tz_offset_min):
        child_req.status = "expired"
        db.commit()
        raise HTTPException(
            status_code=409,
            detail="Yêu cầu xin thêm giờ đã hết hạn (chỉ có hiệu lực trong ngày)",
        )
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
