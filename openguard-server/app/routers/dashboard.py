"""Dashboard HTML router (Parent overview, Policy editor, Reports UI, and Child-View)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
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
from app.schemas.policy import AppRule, AppRulesConfig, DomainRulesConfig, PolicyContent
from app.services import report_service
from app.services.policy_service import create_new_policy_version, get_latest_policy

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
    db: Session = Depends(get_db),
    sess: SessionModel | None = Depends(get_optional_session),
    parent: Parent | None = Depends(get_optional_parent),
):
    if sess is None:
        return RedirectResponse(url="/dashboard/login", status_code=302)
    if sess.role == "child-view":
        if sess.child_id != child_id:
            return HTMLResponse("Không có quyền xem hồ sơ trẻ khác.", status_code=403)
        child = db.query(Child).filter(Child.id == child_id).first()
    else:
        child = (
            db.query(Child).filter(Child.id == child_id, Child.parent_id == sess.parent_id).first()
        )
    if not child:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ trẻ")

    daily_apps = report_service.get_daily_app_usage(db, child.id)
    total_today_min = round(sum(item["duration_sec"] for item in daily_apps) / 60.0, 1)
    top_domains = report_service.get_top_domains(db, child.id)
    blocked_domains = report_service.get_blocked_domains_summary(db, child.id)
    blocked_apps = report_service.get_blocked_apps_summary(db, child.id)
    audit_logs = (
        db.query(AuditLog)
        .filter(AuditLog.child_id == child.id)
        .order_by(AuditLog.created_at.desc())
        .limit(30)
        .all()
    )

    return templates.TemplateResponse(
        request,
        "child_view.html",
        {
            "parent": parent,
            "session": sess,
            "csrf_token": get_form_csrf(request),
            "child": child,
            "daily_apps": daily_apps,
            "total_today_min": total_today_min,
            "top_domains": top_domains,
            "blocked_domains": blocked_domains,
            "blocked_apps": blocked_apps,
            "audit_logs": audit_logs,
        },
    )


CATEGORY_OPTIONS = [
    ("education", "Giáo dục"),
    ("entertainment", "Giải trí"),
    ("social_media", "Mạng xã hội"),
    ("gaming", "Trò chơi trực tuyến"),
    ("inappropriate", "Nội dung không phù hợp"),
    ("uncategorized", "Chưa phân loại"),
]


def _parse_domain_lines(raw: str) -> list[str]:
    out: list[str] = []
    for token in raw.replace(",", "\n").splitlines():
        dom = token.strip().lower()
        if dom and dom not in out:
            out.append(dom)
    return out


def _parse_app_rule_lines(raw: str) -> list[AppRule]:
    rules: list[AppRule] = []
    for line in raw.splitlines():
        cleaned = line.strip()
        if not cleaned or cleaned.startswith("#"):
            continue
        parts = [p.strip() for p in cleaned.split("|")]
        if len(parts) == 1:
            rules.append(AppRule(match_type="name", value=parts[0], action="block", group="other"))
        elif len(parts) == 2:
            rules.append(AppRule(match_type="name", value=parts[0], action=parts[1], group="other"))
        elif len(parts) == 3:
            rules.append(
                AppRule(match_type=parts[0], value=parts[1], action=parts[2], group="other")
            )
        else:
            rules.append(
                AppRule(
                    match_type=parts[0],
                    value=parts[1],
                    action=parts[2],
                    group=parts[3] or "other",
                )
            )
    return rules


@router.get("/dashboard/devices/{device_id}/policy", response_class=HTMLResponse)
def policy_editor_page(
    device_id: str,
    request: Request,
    saved: int = 0,
    db: Session = Depends(get_db),
    sess: SessionModel | None = Depends(get_optional_session),
    parent: Parent | None = Depends(get_optional_parent),
):
    if sess is not None and sess.role == "child-view":
        return HTMLResponse("Trẻ em không được chỉnh sửa chính sách.", status_code=403)
    if parent is None:
        return RedirectResponse(url="/dashboard/login", status_code=302)

    device = (
        db.query(Device)
        .join(Child)
        .filter(Device.id == device_id, Child.parent_id == parent.id)
        .first()
    )
    if not device:
        raise HTTPException(status_code=404, detail="Không tìm thấy thiết bị")

    latest = get_latest_policy(db, device_id)
    if latest:
        content = PolicyContent.model_validate(json.loads(latest.content_json))
        current_version = latest.version
    else:
        content = PolicyContent()
        current_version = 0

    game_quota = content.app_rules.group_quotas_min.get("game", "")
    app_rules_text = "\n".join(
        f"{r.match_type}|{r.value}|{r.action}|{r.group}" for r in content.app_rules.rules
    )

    return templates.TemplateResponse(
        request,
        "policy_editor.html",
        {
            "parent": parent,
            "session": sess,
            "csrf_token": get_form_csrf(request),
            "device": device,
            "child": device.child,
            "content": content,
            "current_version": current_version,
            "game_quota_min": game_quota,
            "app_rules_text": app_rules_text,
            "category_options": CATEGORY_OPTIONS,
            "saved": bool(saved),
        },
    )


@router.post("/dashboard/devices/{device_id}/policy")
async def save_policy_editor(
    device_id: str,
    request: Request,
    db: Session = Depends(get_db),
    parent: Parent | None = Depends(get_optional_parent),
):
    if parent is None:
        raise HTTPException(status_code=401, detail="Cần đăng nhập tài khoản phụ huynh")

    form = await request.form()
    sess_token = request.cookies.get(SESSION_COOKIE_NAME, "")
    if not validate_csrf_value(str(form.get("csrf_token", "")), sess_token):
        raise HTTPException(status_code=403, detail="CSRF token thiếu hoặc không hợp lệ")

    device = (
        db.query(Device)
        .join(Child)
        .filter(Device.id == device_id, Child.parent_id == parent.id)
        .first()
    )
    if not device:
        raise HTTPException(status_code=404, detail="Không tìm thấy thiết bị")

    game_quota_raw = str(form.get("game_quota_min", "")).strip()
    group_quotas = {"game": int(game_quota_raw)} if game_quota_raw else {}

    try:
        parsed_rules = _parse_app_rule_lines(str(form.get("app_rules_lines", "")))
        policy_content = PolicyContent(
            quota_weekday_min=int(form.get("quota_weekday_min", 90)),
            quota_weekend_min=int(form.get("quota_weekend_min", 120)),
            weekly_schedule=str(form.get("weekly_schedule", "A" * 336)).strip(),
            app_rules=AppRulesConfig(
                mode=str(form.get("app_mode", "blacklist")).strip(),
                rules=parsed_rules,
                group_quotas_min=group_quotas,
            ),
            domain_rules=DomainRulesConfig(
                age_preset=str(form.get("age_preset", "6-11")).strip(),
                blocked_categories=[str(v) for v in form.getlist("blocked_categories")],
                custom_blocked_domains=_parse_domain_lines(
                    str(form.get("custom_blocked_domains", ""))
                ),
                custom_allowed_domains=_parse_domain_lines(
                    str(form.get("custom_allowed_domains", ""))
                ),
                safesearch_enforce=bool(form.get("safesearch_enforce")),
            ),
        )
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Dữ liệu chính sách không hợp lệ: {exc}")

    old_policy = get_latest_policy(db, device_id)
    old_value = old_policy.content_json if old_policy else None
    new_policy = create_new_policy_version(db, device_id, policy_content, commit=False)

    ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=device.child_id,
            actor_role=parent.role,
            action="update_policy",
            ip_address=ip,
            old_value=old_value,
            new_value=new_policy.content_json,
        )
    )
    db.commit()
    return RedirectResponse(url=f"/dashboard/devices/{device_id}/policy?saved=1", status_code=303)


@router.get("/dashboard/children/{child_id}/reports", response_class=HTMLResponse)
def child_reports_page(
    child_id: str,
    request: Request,
    db: Session = Depends(get_db),
    sess: SessionModel | None = Depends(get_optional_session),
    parent: Parent | None = Depends(get_optional_parent),
):
    if sess is not None and sess.role == "child-view":
        return RedirectResponse(url=f"/dashboard/child-view/{sess.child_id}", status_code=302)
    if parent is None:
        return RedirectResponse(url="/dashboard/login", status_code=302)

    child = db.query(Child).filter(Child.id == child_id, Child.parent_id == parent.id).first()
    if not child:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ trẻ")

    return templates.TemplateResponse(
        request,
        "reports.html",
        {
            "parent": parent,
            "session": sess,
            "csrf_token": get_form_csrf(request),
            "child": child,
        },
    )
