"""Dịch vụ ghi và truy vấn nhật ký kiểm toán chỉ thêm (append-only AuditLog)."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.child import Child
from app.models.misc import Session as SessionModel


# Ghi một bản ghi AuditLog mới vào cơ sở dữ liệu:
# 1. Khởi tạo đối tượng AuditLog với thông tin phụ huynh, trẻ, vai trò, hành động, IP và giá trị cũ/mới rồi thêm vào session.
# 2. Nếu commit=True thì commit giao dịch và refresh bản ghi trước khi trả về.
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


# Truy vấn danh sách nhật ký kiểm toán trong phạm vi tài khoản phụ huynh:
# 1. Lọc AuditLog theo parent_id của viewer.
# 2. Nếu có child_id thì kiểm tra quyền sở hữu Child (không thấy trả 404) và lọc thêm theo child_id.
# 3. Sắp xếp theo created_at giảm dần, giới hạn theo limit và trả về danh sách.
def list_audit_logs_for_viewer(
    db: Session,
    viewer: SessionModel,
    child_id: str | None = None,
    limit: int = 100,
) -> list[AuditLog]:
    """Trả về danh sách nhật ký kiểm toán giới hạn đúng phạm vi phụ huynh.

    Ví dụ Input:
        db=Session(), viewer=SessionModel(role="parent", parent_id="p-1"), limit=50
    Ví dụ Output:
        [AuditLog(id="log-2", action="create_child"), AuditLog(id="log-1", ...)]
    """
    q = db.query(AuditLog).filter(AuditLog.parent_id == viewer.parent_id)
    if viewer.role == "child-view" and viewer.child_id:
        if child_id and child_id != viewer.child_id:
            raise HTTPException(
                status_code=403, detail="Chế độ trẻ em chỉ xem được nhật ký của chính mình"
            )
        q = q.filter(AuditLog.child_id == viewer.child_id)
    elif child_id:
        owned = (
            db.query(Child.id)
            .filter(Child.id == child_id, Child.parent_id == viewer.parent_id)
            .first()
        )
        if not owned:
            raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ trẻ")
        q = q.filter(AuditLog.child_id == child_id)
    return q.order_by(AuditLog.created_at.desc()).limit(limit).all()
