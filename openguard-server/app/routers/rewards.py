"""Router quản lý nhiệm vụ thưởng giờ khi trẻ hoàn thành công việc (F1 - CÓ THÌ TỐT)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.csrf import csrf_protect
from app.core.dashboard_auth import get_current_viewer
from app.core.deps import get_current_device, get_current_parent
from app.core.helpers import get_client_ip, get_owned_child, iso_utc
from app.core.ws_manager import manager
from app.database import get_db
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.device import Device
from app.models.event import Event, EventType
from app.models.misc import Session as SessionModel
from app.models.parent import Parent
from app.models.reward_task import RewardTask
from app.schemas.reward import (
    RewardTaskChildActionRequest,
    RewardTaskCreateRequest,
    RewardTaskReviewRequest,
    RewardTaskSubmitRequest,
)

router = APIRouter(prefix="/rewards", tags=["rewards"])

# Thao tác của trẻ: (các trạng thái được phép trước đó, trạng thái mới)
CHILD_TRANSITIONS: dict[str, tuple[frozenset[str], str]] = {
    "accept": (frozenset({"assigned"}), "in_progress"),
    "decline": (frozenset({"assigned"}), "declined"),
    "skip": (frozenset({"in_progress"}), "declined"),
    "complete": (frozenset({"in_progress"}), "completed_pending"),
}
# Đường cũ `/submit` vẫn nhận nhiệm vụ chưa bấm "Làm" để tương thích phiên bản trước
LEGACY_SUBMIT_FROM = frozenset({"assigned", "in_progress"})
# Bố mẹ chỉ xóa được khi trẻ chưa bấm gì (Mới giao); từ chối/bỏ qua/làm đều giữ lại để lưu vết
PARENT_DELETABLE = frozenset({"assigned"})


def _apply_child_action(task: RewardTask, action: str, child_note: str | None) -> str:
    """Đổi trạng thái nhiệm vụ theo thao tác của trẻ; ném 409 nếu không hợp lệ ở trạng thái hiện tại.

    Ví dụ Input: task.status="assigned", action="accept"
    Ví dụ Output: "assigned" (trạng thái cũ), task.status thành "in_progress"
    """
    if task.deleted_at is not None or task.status == "cancelled":
        raise HTTPException(status_code=409, detail="Bố mẹ đã hủy nhiệm vụ này")
    allowed_from, new_status = (
        (LEGACY_SUBMIT_FROM, "completed_pending")
        if action == "legacy_submit"
        else CHILD_TRANSITIONS[action]
    )
    if task.status not in allowed_from:
        raise HTTPException(
            status_code=409, detail="Nhiệm vụ không ở trạng thái cho phép thao tác này"
        )
    old_status = task.status
    task.status = new_status
    if new_status == "completed_pending":
        task.child_note = (child_note or "").strip() or None
        task.completed_at = datetime.now(timezone.utc)
    return old_status


def _task_audit_value(task: RewardTask) -> str:
    """Giá trị mới ghi vào Audit: kèm tên nhiệm vụ để Web hiện câu dễ hiểu cho phụ huynh/trẻ."""
    return json.dumps(
        {
            "task_id": task.id,
            "title": task.title,
            "reward_minutes": task.reward_minutes,
            "status": task.status,
        },
        ensure_ascii=False,
    )


async def _push_to_child_devices(db: Session, child_id: str, cmd: dict) -> int:
    """Gửi (hoặc xếp hàng) lệnh WebSocket tới mọi thiết bị đang hoạt động của trẻ."""
    devices = (
        db.query(Device)
        .filter(Device.child_id == child_id, Device.is_active == True)  # noqa: E712
        .all()
    )
    delivered = 0
    for dev in devices:
        if await manager.enqueue_or_send_command(dev.id, cmd):
            delivered += 1
    return delivered


def _serialize_task(task: RewardTask, child_name: str = "") -> dict:
    return {
        "id": task.id,
        "child_id": task.child_id,
        "child_name": child_name,
        "title": task.title,
        "description": task.description,
        "reward_minutes": task.reward_minutes,
        "status": task.status,
        "child_note": task.child_note,
        "parent_note": task.parent_note,
        "created_at": iso_utc(task.created_at),
        "completed_at": iso_utc(task.completed_at),
        "reviewed_at": iso_utc(task.reviewed_at),
        "deleted": task.deleted_at is not None,
        "deleted_at": iso_utc(task.deleted_at),
    }


@router.get("/device")
def list_device_reward_tasks(
    db: Session = Depends(get_db),
    device: Device = Depends(get_current_device),
):
    """Agent lấy danh sách nhiệm vụ của trẻ gắn với thiết bị để hiển thị minh bạch trên Tray."""
    rows = (
        db.query(RewardTask)
        .filter(RewardTask.child_id == device.child_id)
        .order_by(RewardTask.created_at.desc())
        .limit(50)
        .all()
    )
    return {"items": [_serialize_task(r) for r in rows]}


@router.post("/device/{task_id}/submit")
def submit_device_reward_task(
    task_id: str,
    payload: RewardTaskSubmitRequest | None = None,
    db: Session = Depends(get_db),
    device: Device = Depends(get_current_device),
):
    """Agent Tray thay mặt trẻ báo đã hoàn thành nhiệm vụ được giao."""
    task = (
        db.query(RewardTask)
        .filter(RewardTask.id == task_id, RewardTask.child_id == device.child_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ")
    _apply_child_action(task, "legacy_submit", payload.child_note if payload else None)
    db.commit()
    return _serialize_task(task)


@router.post("/device/{task_id}/action")
def device_reward_task_action(
    task_id: str,
    request: Request,
    payload: RewardTaskChildActionRequest,
    db: Session = Depends(get_db),
    device: Device = Depends(get_current_device),
):
    """Tray của trẻ bấm Làm / Từ chối / Hoàn thành / Bỏ qua cho một nhiệm vụ."""
    task = (
        db.query(RewardTask)
        .filter(RewardTask.id == task_id, RewardTask.child_id == device.child_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ")
    old_status = _apply_child_action(task, payload.action, payload.child_note)
    db.add(
        AuditLog(
            parent_id=task.parent_id,
            child_id=task.child_id,
            actor_role="agent",
            action=f"reward_task_{payload.action}",
            ip_address=get_client_ip(request),
            old_value=old_status,
            new_value=_task_audit_value(task),
        )
    )
    db.commit()
    db.refresh(task)
    return _serialize_task(task)


@router.get("")
def list_reward_tasks(
    child_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    """Liệt kê nhiệm vụ thưởng giờ cho phụ huynh hoặc trẻ (chống IDOR ở tầng truy vấn)."""
    if viewer.role == "admin":
        raise HTTPException(status_code=403, detail="Quản trị viên không xem dữ liệu của trẻ")
    if viewer.role == "child-view" and viewer.child_id:
        if child_id and child_id != viewer.child_id:
            raise HTTPException(
                status_code=403, detail="Chế độ trẻ em chỉ xem được nhiệm vụ của chính mình"
            )
        target_child_id = viewer.child_id
    else:
        target_child_id = child_id

    q = db.query(RewardTask, Child).join(Child, RewardTask.child_id == Child.id).filter(
        Child.parent_id == viewer.parent_id
    )
    if target_child_id:
        q = q.filter(RewardTask.child_id == target_child_id)
    if viewer.role != "child-view":
        q = q.filter(RewardTask.deleted_at.is_(None))

    rows = q.order_by(RewardTask.created_at.desc()).limit(100).all()
    return {"items": [_serialize_task(task, child.name) for task, child in rows]}


@router.post("", status_code=201, dependencies=[Depends(csrf_protect)])
async def create_reward_task(
    request: Request,
    payload: RewardTaskCreateRequest,
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Phụ huynh giao một nhiệm vụ thưởng giờ mới cho trẻ."""
    child = get_owned_child(db, payload.child_id, parent.id)

    task = RewardTask(
        parent_id=parent.id,
        child_id=child.id,
        title=payload.title,
        description=(payload.description or "").strip() or None,
        reward_minutes=payload.reward_minutes,
        status="assigned",
    )
    db.add(task)
    db.flush()

    ip = get_client_ip(request)
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=child.id,
            actor_role=parent.role,
            action="create_reward_task",
            ip_address=ip,
            new_value=json.dumps(
                {
                    "task_id": task.id,
                    "title": task.title,
                    "reward_minutes": task.reward_minutes,
                },
                ensure_ascii=False,
            ),
        )
    )
    db.commit()
    db.refresh(task)
    await _push_to_child_devices(
        db,
        child.id,
        {
            "type": "reward_task_new",
            "task_id": task.id,
            "title": task.title,
            "reward_minutes": task.reward_minutes,
        },
    )
    return _serialize_task(task, child.name)


@router.post("/{task_id}/submit", dependencies=[Depends(csrf_protect)])
def submit_reward_task(
    task_id: str,
    request: Request,
    payload: RewardTaskSubmitRequest | None = None,
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    """Trẻ (hoặc phụ huynh thử ở child-view) đánh dấu đã hoàn thành nhiệm vụ."""
    if viewer.role == "admin":
        raise HTTPException(status_code=403, detail="Quản trị viên không thao tác trên nhiệm vụ trẻ")

    row = (
        db.query(RewardTask, Child)
        .join(Child, RewardTask.child_id == Child.id)
        .filter(RewardTask.id == task_id, Child.parent_id == viewer.parent_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ")
    task, child = row
    if viewer.role == "child-view" and viewer.child_id and task.child_id != viewer.child_id:
        raise HTTPException(status_code=403, detail="Không có quyền thao tác nhiệm vụ của trẻ khác")
    old_status = _apply_child_action(task, "legacy_submit", payload.child_note if payload else None)

    ip = get_client_ip(request)
    db.add(
        AuditLog(
            parent_id=viewer.parent_id,
            child_id=task.child_id,
            actor_role=viewer.role,
            action="submit_reward_task",
            ip_address=ip,
            old_value=old_status,
            new_value=_task_audit_value(task),
        )
    )
    db.commit()
    db.refresh(task)
    return _serialize_task(task, child.name)


@router.post("/{task_id}/child-action", dependencies=[Depends(csrf_protect)])
def child_reward_task_action(
    task_id: str,
    request: Request,
    payload: RewardTaskChildActionRequest,
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    """Trẻ (Web chế độ trẻ em) bấm Làm / Từ chối / Hoàn thành / Bỏ qua cho nhiệm vụ của mình."""
    if viewer.role != "child-view" or not viewer.child_id:
        raise HTTPException(status_code=403, detail="Chỉ trẻ (chế độ trẻ em) mới thao tác nhiệm vụ")
    row = (
        db.query(RewardTask, Child)
        .join(Child, RewardTask.child_id == Child.id)
        .filter(RewardTask.id == task_id, Child.parent_id == viewer.parent_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ")
    task, child = row
    if task.child_id != viewer.child_id:
        raise HTTPException(status_code=403, detail="Không có quyền thao tác nhiệm vụ của trẻ khác")
    old_status = _apply_child_action(task, payload.action, payload.child_note)
    db.add(
        AuditLog(
            parent_id=viewer.parent_id,
            child_id=task.child_id,
            actor_role=viewer.role,
            action=f"reward_task_{payload.action}",
            ip_address=get_client_ip(request),
            old_value=old_status,
            new_value=_task_audit_value(task),
        )
    )
    db.commit()
    db.refresh(task)
    return _serialize_task(task, child.name)


@router.post("/{task_id}/review", dependencies=[Depends(csrf_protect)])
async def review_reward_task(
    task_id: str,
    request: Request,
    payload: RewardTaskReviewRequest,
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Phụ huynh duyệt hoặc từ chối nhiệm vụ; khi duyệt sẽ tự cộng giờ thưởng xuống thiết bị."""
    row = (
        db.query(RewardTask, Child)
        .join(Child, RewardTask.child_id == Child.id)
        .filter(RewardTask.id == task_id, Child.parent_id == parent.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ")
    task, child = row
    if task.status in ("approved", "rejected"):
        raise HTTPException(status_code=409, detail="Nhiệm vụ này đã được xử lý trước đó")
    if task.status != "completed_pending" or task.deleted_at is not None:
        raise HTTPException(status_code=409, detail="Trẻ chưa báo hoàn thành nhiệm vụ này")

    now = datetime.now(timezone.utc)
    old_status = task.status
    if payload.action == "approve" and payload.reward_minutes:
        task.reward_minutes = payload.reward_minutes
    task.status = "approved" if payload.action == "approve" else "rejected"
    task.parent_note = (payload.parent_note or "").strip() or None
    task.reviewed_at = now

    delivered_count = 0
    if payload.action == "approve":
        devices = (
            db.query(Device)
            .filter(Device.child_id == task.child_id, Device.is_active == True)  # noqa: E712
            .all()
        )
        cmd = {
            "type": "add_minutes",
            "minutes": task.reward_minutes,
            "message": f"Great job! Parent rewarded +{task.reward_minutes} minutes for '{task.title}'.",
            "issued_at": now.isoformat(),
        }
        for dev in devices:
            if await manager.enqueue_or_send_command(dev.id, cmd):
                delivered_count += 1
        if devices:
            db.add(
                Event(
                    idempotency_key=f"reward-{uuid.uuid4()}",
                    ts=now,
                    device_id=devices[0].id,
                    child_id=task.child_id,
                    type=EventType.override_granted,
                    subject=f"reward_task:{task.reward_minutes}min",
                    duration_sec=task.reward_minutes * 60,
                )
            )

    ip = get_client_ip(request)
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=task.child_id,
            actor_role=parent.role,
            action="approve_reward_task" if payload.action == "approve" else "reject_reward_task",
            ip_address=ip,
            old_value=old_status,
            new_value=json.dumps(
                {
                    "task_id": task.id,
                    "title": task.title,
                    "reward_minutes": task.reward_minutes,
                    "status": task.status,
                },
                ensure_ascii=False,
            ),
        )
    )
    db.commit()
    db.refresh(task)
    return {**_serialize_task(task, child.name), "devices_delivered": delivered_count}


@router.delete("/{task_id}", dependencies=[Depends(csrf_protect)])
async def delete_reward_task(
    task_id: str,
    request: Request,
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Phụ huynh xóa mềm nhiệm vụ: chỉ khi trẻ chưa bấm gì (Mới giao)."""
    row = (
        db.query(RewardTask, Child)
        .join(Child, RewardTask.child_id == Child.id)
        .filter(RewardTask.id == task_id, Child.parent_id == parent.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ")
    task, _ = row
    if task.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ")
    if task.status not in PARENT_DELETABLE:
        raise HTTPException(
            status_code=409,
            detail="Trẻ đã phản hồi nhiệm vụ này nên không xóa được (giữ lại để lưu vết)",
        )
    was_assigned = task.status == "assigned"

    ip = get_client_ip(request)
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=task.child_id,
            actor_role=parent.role,
            action="delete_reward_task",
            ip_address=ip,
            old_value=json.dumps({"task_id": task.id, "title": task.title}, ensure_ascii=False),
        )
    )
    task.deleted_at = datetime.now(timezone.utc)
    if was_assigned:
        task.status = "cancelled"
    db.commit()
    if was_assigned:
        await _push_to_child_devices(
            db,
            task.child_id,
            {"type": "reward_task_cancelled", "task_id": task.id, "title": task.title},
        )
    return {"deleted": True, "id": task_id}
