"""Router báo cáo thống kê sử dụng an toàn chống IDOR (/reports)."""

from __future__ import annotations

import json
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.dashboard_auth import get_current_viewer
from app.core.helpers import iso_utc
from app.database import get_db
from app.models.child import Child
from app.models.device import Device
from app.models.misc import Session as SessionModel
from app.schemas.policy import PolicyContent
from app.services import report_service
from app.services.policy_service import get_latest_policy

router = APIRouter(prefix="/reports", tags=["reports"])


# Kiểm tra quyền xem báo cáo của một trẻ:
# 1. Từ chối tài khoản có role "admin" bằng lỗi 403.
# 2. Truy vấn Child khớp child_id và parent_id của viewer (không thấy trả 404) rồi trả về đối tượng Child.
def authorize_child_report_access(child_id: str, viewer: SessionModel, db: Session) -> Child:
    """Kiểm tra quyền truy cập báo cáo trẻ thuộc tài khoản phụ huynh (chặn admin 403, sai chủ 404).

    Ví dụ Input:
        child_id="child-1", viewer=SessionModel(role="parent", parent_id="p-1"), db=Session()
    Ví dụ Output:
        Child(id="child-1", name="Bé An", age_group="6-11")
    """
    if viewer.role == "admin":
        raise HTTPException(
            status_code=403, detail="Tài khoản quản trị không có quyền xem báo cáo của trẻ"
        )
    if viewer.role == "child-view" and viewer.child_id and viewer.child_id != child_id:
        raise HTTPException(
            status_code=403, detail="Chế độ trẻ em chỉ xem được báo cáo của chính mình"
        )

    child = (
        db.query(Child).filter(Child.id == child_id, Child.parent_id == viewer.parent_id).first()
    )
    if not child:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ trẻ thuộc tài khoản này")
    return child


# Web
# Lấy báo cáo tổng hợp theo ngày của trẻ:
# 1. Kiểm tra quyền truy cập hồ sơ trẻ qua authorize_child_report_access.
# 2. Gọi report_service lấy tóm tắt ngày, thời lượng theo ứng dụng và phân bố 24 giờ rồi trả về kết quả.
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
    daily = report_service.get_daily_report(
        db, child.id, target_date=target_date, tz_offset_min=tz_offset_min
    )
    return {"child_id": child.id, **daily}


# Web
# Lấy xu hướng sử dụng thiết bị theo ngày trong khoảng num_days:
# 1. Kiểm tra quyền truy cập hồ sơ trẻ qua authorize_child_report_access.
# 2. Gọi report_service.get_weekly_trend và trả về child_id kèm danh sách trend.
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


# Web
# Lấy danh sách ứng dụng dùng nhiều nhất của trẻ:
# 1. Kiểm tra quyền truy cập hồ sơ trẻ qua authorize_child_report_access.
# 2. Gọi report_service.get_top_apps theo num_days và limit rồi trả về child_id kèm items.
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


# Web
# Lấy danh sách tên miền truy cập nhiều nhất của trẻ:
# 1. Kiểm tra quyền truy cập hồ sơ trẻ qua authorize_child_report_access.
# 2. Gọi report_service.get_top_domains theo num_days và limit rồi trả về child_id kèm items.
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


# Web
# Lấy thống kê tên miền và ứng dụng bị chặn của trẻ:
# 1. Kiểm tra quyền truy cập hồ sơ trẻ qua authorize_child_report_access.
# 2. Gọi get_blocked_domains_summary và get_blocked_apps_summary từ report_service rồi trả về kết quả.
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


# Web
# Lấy ma trận khung giờ hoạt động của trẻ:
# 1. Kiểm tra quyền truy cập hồ sơ trẻ qua authorize_child_report_access.
# 2. Gọi report_service.get_activity_slots theo days, slot_min, tz_offset_min và trả về kèm child_id.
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


# Web (Parent & Child-view)
# Lấy chính sách hiện tại đang áp dụng (hoặc mặc định ban đầu) của trẻ để hiển thị minh bạch NT5.
@router.get("/{child_id}/current-policy")
def report_current_policy(
    child_id: str,
    db: Session = Depends(get_db),
    viewer: SessionModel = Depends(get_current_viewer),
):
    """Trả về bản tóm tắt chính sách hiện tại (hoặc mặc định) áp dụng cho hồ sơ trẻ."""
    child = authorize_child_report_access(child_id, viewer, db)
    devices = (
        db.query(Device)
        .filter(Device.child_id == child.id, Device.is_active == True)  # noqa: E712
        .order_by(Device.created_at.desc())
        .all()
    )
    chosen_device = None
    chosen_policy = None
    for dev in devices:
        pol = get_latest_policy(db, dev.id)
        if pol is not None:
            chosen_device = dev
            chosen_policy = pol
            break
    if chosen_device is None and devices:
        chosen_device = devices[0]

    content = (
        json.loads(chosen_policy.content_json)
        if chosen_policy is not None
        else PolicyContent().model_dump()
    )
    return {
        "child_id": child.id,
        "device_id": chosen_device.id if chosen_device else None,
        "device_name": chosen_device.name if chosen_device else None,
        "version": chosen_policy.version if chosen_policy is not None else 0,
        "updated_at": iso_utc(chosen_policy.created_at) if chosen_policy is not None else None,
        "content": content,
    }
