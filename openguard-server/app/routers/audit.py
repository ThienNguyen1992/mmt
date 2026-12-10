"""Read-only Audit Log JSON endpoint (/audit) accessible to both parent and child-view."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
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
