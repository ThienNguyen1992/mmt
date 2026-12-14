"""Dịch vụ ghi và truy vấn nhật ký kiểm toán chỉ thêm (append-only AuditLog)."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.child import Child
from app.models.misc import Session as SessionModel


def record_audit_log(
    db: Session,
    parent_id: str,
    child_id: str | None,
    actor_role: str,
    action: str,
    ip_address: str,
    old_value: str | None = None,
    new_value: str | None = None,
    *,
    commit: bool = False,
) -> AuditLog:
    """Thêm một bản ghi nhật ký kiểm toán vào phiên DB (tùy chọn commit ngay).

    Ví dụ Input:
        parent_id="p-1", child_id="c-1", actor_role="parent", action="update_policy",
        ip_address="127.0.0.1", new_value="{...}"
    Ví dụ Output:
        AuditLog(id="log-1", action="update_policy", actor_role="parent")
    """
    entry = AuditLog(
        parent_id=parent_id,
        child_id=child_id,
        actor_role=actor_role,
        action=action,
        ip_address=ip_address,
        old_value=old_value,
        new_value=new_value,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry


def list_audit_logs_for_viewer(
    db: Session,
    viewer: SessionModel,
    child_id: str | None = None,
    limit: int = 100,
) -> list[AuditLog]:
    """Trả về danh sách nhật ký kiểm toán giới hạn đúng phạm vi phụ huynh hoặc child-view.

    Ví dụ Input:
        db=Session(), viewer=SessionModel(role="parent", parent_id="p-1"), limit=50
    Ví dụ Output:
        [AuditLog(id="log-2", action="create_child"), AuditLog(id="log-1", ...)]
    """
    if viewer.role == "child-view":
        if child_id and child_id != viewer.child_id:
            raise HTTPException(status_code=403, detail="Chỉ được xem nhật ký của chính mình")
        target_child_id = viewer.child_id
        return (
            db.query(AuditLog)
            .filter(AuditLog.child_id == target_child_id)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
            .all()
        )

    q = db.query(AuditLog).filter(AuditLog.parent_id == viewer.parent_id)
    if child_id:
        owned = (
            db.query(Child.id)
            .filter(Child.id == child_id, Child.parent_id == viewer.parent_id)
            .first()
        )
        if not owned:
            raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ trẻ")
        q = q.filter(AuditLog.child_id == child_id)
    return q.order_by(AuditLog.created_at.desc()).limit(limit).all()
