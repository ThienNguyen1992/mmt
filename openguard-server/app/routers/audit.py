"""Router JSON chỉ đọc cho Nhật ký Kiểm toán (/audit), hỗ trợ phụ huynh và child-view."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.dashboard_auth import get_current_viewer
from app.database import get_db
from app.models.misc import Session as SessionModel
from app.services.audit_service import list_audit_logs_for_viewer

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
def get_audit_logs(
    child_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    """Trả về danh sách nhật ký kiểm toán theo quyền của phiên đang đăng nhập.

    Ví dụ Input:
        child_id="child-001", limit=50, viewer=SessionModel(role="parent", parent_id="p-1")
    Ví dụ Output:
        {"items": [{"id": "log-1", "action": "update_policy", "actor_role": "parent", ...}]}
    """
    if viewer.role == "admin":
        raise HTTPException(
            status_code=403, detail="Tài khoản quản trị không xem nhật ký của gia đình"
        )
    logs = list_audit_logs_for_viewer(db, viewer, child_id=child_id, limit=limit)
    serialized = [
        {
            "id": entry.id,
            "parent_id": entry.parent_id,
            "child_id": entry.child_id,
            "actor_role": entry.actor_role,
            "action": entry.action,
            "ip_address": entry.ip_address,
            "old_value": entry.old_value,
            "new_value": entry.new_value,
            "created_at": entry.created_at.isoformat(),
        }
        for entry in logs
    ]
    return {"items": serialized}
