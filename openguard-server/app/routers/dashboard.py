"""Dashboard HTML router (Parent overview, Policy editor, Reports UI, and Child-View)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.dashboard_auth import (
    get_form_csrf,
    get_optional_parent,
    get_optional_session,
)
from app.database import get_db
from app.models.child import Child
from app.models.misc import Session as SessionModel
from app.models.parent import Parent

TEMPLATES_DIR = Path(__file__).resolve().parents[2] / "dashboard" / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["dashboard"])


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

    children = db.query(Child).filter(Child.parent_id == parent.id).all()
    return templates.TemplateResponse(
        request,
        "base.html",
        {
            "parent": parent,
            "session": sess,
            "csrf_token": get_form_csrf(request),
            "flash_message": f"Xin chào {parent.email} — đang quản lý {len(children)} hồ sơ trẻ.",
        },
    )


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
