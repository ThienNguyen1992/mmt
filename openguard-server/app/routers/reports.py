"""IDOR-safe & child-view-aware JSON reporting router under /reports."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.dashboard_auth import get_current_viewer
from app.database import get_db
from app.models.child import Child
from app.models.misc import Session as SessionModel
from app.models.parent import Parent
from app.services import report_service

router = APIRouter(prefix="/reports", tags=["reports"])


def authorize_child_report_access(child_id: str, viewer: SessionModel, db: Session) -> Child:
    """Enforce ownership for parent (404), 403 for admin, and strict child_id match (403)."""
    owner = db.query(Parent).filter(Parent.id == viewer.parent_id).first()
    if owner is None or owner.role == "admin":
        raise HTTPException(
            status_code=403, detail="Tài khoản quản trị không có quyền xem báo cáo trẻ"
        )
    if viewer.role == "child-view":
        if viewer.child_id != child_id:
            raise HTTPException(status_code=403, detail="Chỉ được xem báo cáo của chính mình")
        child = db.query(Child).filter(Child.id == child_id).first()
        if not child:
            raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ trẻ")
        return child

    child = (
        db.query(Child).filter(Child.id == child_id, Child.parent_id == viewer.parent_id).first()
    )
    if not child:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ trẻ thuộc tài khoản này")
    return child


@router.get("/{child_id}/daily")
def report_daily(
    child_id: str,
    target_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    child = authorize_child_report_access(child_id, viewer, db)
    return {
        "child_id": child.id,
        "apps": report_service.get_daily_app_usage(db, child.id, target_date=target_date),
        "hourly": report_service.get_daily_hourly_usage(db, child.id, target_date=target_date),
    }


@router.get("/{child_id}/weekly")
def report_weekly(
    child_id: str,
    num_days: int = Query(default=7, ge=1, le=90),
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    child = authorize_child_report_access(child_id, viewer, db)
    return {
        "child_id": child.id,
        "trend": report_service.get_weekly_trend(db, child.id, num_days=num_days),
    }


@router.get("/{child_id}/top-apps")
def report_top_apps(
    child_id: str,
    num_days: int = Query(default=7, ge=1, le=90),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    child = authorize_child_report_access(child_id, viewer, db)
    return {
        "child_id": child.id,
        "items": report_service.get_top_apps(db, child.id, num_days=num_days, limit=limit),
    }


@router.get("/{child_id}/top-domains")
def report_top_domains(
    child_id: str,
    num_days: int = Query(default=7, ge=1, le=90),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    child = authorize_child_report_access(child_id, viewer, db)
    return {
        "child_id": child.id,
        "items": report_service.get_top_domains(db, child.id, num_days=num_days, limit=limit),
    }


@router.get("/{child_id}/blocked")
def report_blocked(
    child_id: str,
    num_days: int = Query(default=7, ge=1, le=90),
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    child = authorize_child_report_access(child_id, viewer, db)
    return {
        "child_id": child.id,
        "domains": report_service.get_blocked_domains_summary(db, child.id, num_days=num_days),
        "apps": report_service.get_blocked_apps_summary(db, child.id, num_days=num_days),
    }
