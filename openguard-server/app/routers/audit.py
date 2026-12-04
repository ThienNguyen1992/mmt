"""Read-only Audit Log endpoints (/audit) accessible to both parent and child-view."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.dashboard_auth import get_current_viewer, get_form_csrf, get_optional_parent
from app.database import get_db
from app.models.misc import Session as SessionModel
from app.models.parent import Parent
from app.services.audit_service import list_audit_logs_for_viewer

TEMPLATES_DIR = Path(__file__).resolve().parents[2] / "dashboard" / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
def get_audit_logs(
    request: Request,
    child_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
    parent: Parent | None = Depends(get_optional_parent),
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

    accept = request.headers.get("accept", "").lower()
    if "text/html" in accept and "application/json" not in accept:
        return templates.TemplateResponse(
            request,
            "audit.html",
            {
                "parent": parent,
                "session": viewer,
                "csrf_token": get_form_csrf(request),
                "logs": serialized,
            },
            status_code=200,
        )
    return {"items": serialized}
