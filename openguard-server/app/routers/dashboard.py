"""Dashboard HTML router (Parent overview, Policy editor, Reports UI, and Child-View)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.csrf import validate_csrf_value
from app.core.dashboard_auth import (
    SESSION_COOKIE_NAME,
    get_form_csrf,
    get_optional_parent,
    get_optional_session,
)
from app.database import get_db
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.child_request import ChildRequest
from app.models.device import Device
from app.models.misc import Session as SessionModel
from app.models.parent import Parent

TEMPLATES_DIR = Path(__file__).resolve().parents[2] / "dashboard" / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

ONLINE_THRESHOLD_SEC = 120

router = APIRouter(tags=["dashboard"])


def _is_device_online(last_seen_at: datetime | None, now: datetime) -> bool:
    if last_seen_at is None:
        return False
    seen = last_seen_at if last_seen_at.tzinfo else last_seen_at.replace(tzinfo=timezone.utc)
    return (now - seen).total_seconds() <= ONLINE_THRESHOLD_SEC


@router.get("/", include_in_schema=False)
def root_redirect():
    return RedirectResponse(url="/dashboard", status_code=302)


@router.get("/dashboard/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(
        request,
        "login.html",
        {"parent": None, "session": None, "csrf_token": ""},
    )


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_home(
    request: Request,
    db: Session = Depends(get_db),
    sess: SessionModel | None = Depends(get_optional_session),
    parent: Parent | None = Depends(get_optional_parent),
):
    if sess is not None and sess.role == "child-view":
        return RedirectResponse(url=f"/dashboard/child-view/{sess.child_id}", status_code=302)
    if parent is None:
        return RedirectResponse(url="/dashboard/login", status_code=302)

    now = datetime.now(timezone.utc)
    children = db.query(Child).filter(Child.parent_id == parent.id).order_by(Child.created_at).all()
    child_ids = [c.id for c in children]

    pending_requests_count = 0
    if child_ids:
        pending_requests_count = (
            db.query(ChildRequest)
            .filter(ChildRequest.child_id.in_(child_ids), ChildRequest.status == "pending")
            .count()
        )

    children_data = []
    for child in children:
        devices = db.query(Device).filter(Device.child_id == child.id).all()
        dev_views = [
            {
                "id": d.id,
                "name": d.name,
                "is_active": d.is_active,
                "is_online": d.is_active and _is_device_online(d.last_seen_at, now),
            }
            for d in devices
        ]
        children_data.append({"child": child, "devices": dev_views})

    return templates.TemplateResponse(
        request,
        "overview.html",
        {
            "parent": parent,
            "session": sess,
            "csrf_token": get_form_csrf(request),
            "children_data": children_data,
            "pending_requests_count": pending_requests_count,
        },
    )


@router.post("/dashboard/children")
def create_child_profile(
    request: Request,
    name: str = Form(...),
    age_group: str = Form("6-11"),
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
    parent: Parent | None = Depends(get_optional_parent),
):
    if parent is None:
        raise HTTPException(status_code=401, detail="Cần đăng nhập tài khoản phụ huynh")
    sess_token = request.cookies.get(SESSION_COOKIE_NAME, "")
    if not validate_csrf_value(csrf_token, sess_token):
        raise HTTPException(status_code=403, detail="CSRF token không hợp lệ")

    cleaned_name = name.strip()
    if not cleaned_name:
        raise HTTPException(status_code=422, detail="Tên trẻ không được rỗng")
    normalized_age = age_group if age_group in ("6-11", "12-15") else "6-11"

    child = Child(parent_id=parent.id, age_group=normalized_age)
    child.name = cleaned_name
    db.add(child)
    db.flush()

    ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=child.id,
            actor_role=parent.role,
            action="create_child",
            ip_address=ip,
            new_value=f"age_group={normalized_age}",
        )
    )
    db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)


@router.get("/dashboard/child-view/{child_id}", response_class=HTMLResponse)
def child_view_page(
    child_id: str,
    request: Request,
    sess: SessionModel | None = Depends(get_optional_session),
    parent: Parent | None = Depends(get_optional_parent),
):
    if sess is None:
        return RedirectResponse(url="/dashboard/login", status_code=302)
    if sess.role == "child-view" and sess.child_id != child_id:
        return HTMLResponse("Không có quyền xem hồ sơ trẻ khác.", status_code=403)
    return templates.TemplateResponse(
        request,
        "base.html",
        {
            "parent": parent,
            "session": sess,
            "csrf_token": get_form_csrf(request),
            "flash_message": f"Chế độ minh bạch cho trẻ ({child_id}).",
        },
    )
