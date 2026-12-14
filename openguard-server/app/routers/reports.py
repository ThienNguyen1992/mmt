"""Router báo cáo thống kê sử dụng an toàn chống IDOR, hỗ trợ cả child-view (/reports)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.dashboard_auth import get_current_viewer
from app.database import get_db
from app.models.child import Child
from app.models.misc import Session as SessionModel
from app.services import report_service

router = APIRouter(prefix="/reports", tags=["reports"])


def authorize_child_report_access(child_id: str, viewer: SessionModel, db: Session) -> Child:
    """Kiểm tra quyền truy cập báo cáo trẻ theo phiên parent (404) hoặc child-view (403).

    Ví dụ Input:
        child_id="child-1", viewer=SessionModel(role="parent", parent_id="p-1"), db=Session()
    Ví dụ Output:
        Child(id="child-1", name="Bé An", age_group="6-11")
    """
    if viewer.role == "admin":
        raise HTTPException(
            status_code=403, detail="Tài khoản quản trị không có quyền xem báo cáo của trẻ"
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
    tz_offset_min: int = Query(default=0, ge=-720, le=840),
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    """Trả về tóm tắt ngày, thời lượng theo ứng dụng và phân bố 24 giờ (giờ địa phương).

    Ví dụ Input:
        child_id="child-1", target_date=date(2026, 5, 1), tz_offset_min=420
    Ví dụ Output:
        {"child_id": "child-1", "date": "2026-05-01", "total_minutes": 42.5,
         "blocked_count": 3, "apps": [...], "hourly": [...]}
    """
    child = authorize_child_report_access(child_id, viewer, db)
    kw = {"target_date": target_date, "tz_offset_min": tz_offset_min}
    return {
        "child_id": child.id,
        **report_service.get_daily_summary(db, child.id, **kw),
        "apps": report_service.get_daily_app_usage(db, child.id, **kw),
        "hourly": report_service.get_daily_hourly_usage(db, child.id, **kw),
    }


@router.get("/{child_id}/weekly")
def report_weekly(
    child_id: str,
    num_days: int = Query(default=7, ge=1, le=90),
    tz_offset_min: int = Query(default=0, ge=-720, le=840),
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    """Trả về xu hướng tổng thời lượng sử dụng thiết bị theo từng ngày trong khoảng chọn.

    Ví dụ Input:
        child_id="child-1", num_days=7, tz_offset_min=420
    Ví dụ Output:
        {"child_id": "child-1", "trend": [{"date": "2026-05-01", "minutes": 45.0}, ...]}
    """
    child = authorize_child_report_access(child_id, viewer, db)
    return {
        "child_id": child.id,
        "trend": report_service.get_weekly_trend(
            db, child.id, num_days=num_days, tz_offset_min=tz_offset_min
        ),
    }


@router.get("/{child_id}/top-apps")
def report_top_apps(
    child_id: str,
    num_days: int = Query(default=7, ge=1, le=90),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    """Trả về danh sách các ứng dụng trẻ sử dụng nhiều nhất trong khoảng thời gian.

    Ví dụ Input:
        child_id="child-1", num_days=7, limit=5
    Ví dụ Output:
        {"child_id": "child-1", "items": [{"app": "word.exe", "minutes": 30.0}]}
    """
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
    """Trả về danh sách tên miền được truy cập nhiều nhất của trẻ.

    Ví dụ Input:
        child_id="child-1", num_days=7, limit=5
    Ví dụ Output:
        {"child_id": "child-1", "items": [{"domain": "hocmai.vn", "count": 12}]}
    """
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
    """Trả về thống kê các tên miền và ứng dụng bị chặn gần đây của trẻ.

    Ví dụ Input:
        child_id="child-1", num_days=7
    Ví dụ Output:
        {"child_id": "child-1", "domains": [...], "apps": [...]}
    """
    child = authorize_child_report_access(child_id, viewer, db)
    return {
        "child_id": child.id,
        "domains": report_service.get_blocked_domains_summary(db, child.id, num_days=num_days),
        "apps": report_service.get_blocked_apps_summary(db, child.id, num_days=num_days),
    }


@router.get("/{child_id}/activity-slots")
def report_activity_slots(
    child_id: str,
    days: int = Query(default=4, ge=1, le=14),
    slot_min: int = Query(default=15, ge=5, le=60),
    tz_offset_min: int = Query(default=420, ge=-720, le=840),
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    """Trả về ma trận khung giờ hoạt động của trẻ (mặc định 4 ngày × 96 ô 15 phút).

    Ví dụ Input:
        child_id="child-1", days=4, slot_min=15
    Ví dụ Output:
        {"child_id": "child-1", "slot_minutes": 15, "slots_per_day": 96, "days": [...]}
    """
    child = authorize_child_report_access(child_id, viewer, db)
    data = report_service.get_activity_slots(
        db,
        child.id,
        num_days=days,
        slot_minutes=slot_min,
        tz_offset_min=tz_offset_min,
    )
    return {"child_id": child.id, **data}
