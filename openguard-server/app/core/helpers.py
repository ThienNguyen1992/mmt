"""Các hàm tiện ích dùng chung cho tầng router và xác thực của OpenGuard Server."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app.models.child import Child
from app.models.device import Device


def as_utc(dt: datetime) -> datetime:
    """Chuẩn hóa đối tượng datetime về múi giờ UTC nếu chưa có tzinfo."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def iso_utc(dt: datetime | None) -> str | None:
    """Chuỗi ISO-8601 có múi giờ UTC (``+00:00``) để trình duyệt tự đổi sang giờ máy (UTC+7).

    SQLite trả datetime không kèm tzinfo; ``isoformat()`` thẳng sẽ thiếu hậu tố múi giờ và
    JavaScript hiểu đó là giờ địa phương nên Web hiển thị lệch 7 tiếng.

    Ví dụ Input: datetime(2026, 12, 21, 2, 58)
    Ví dụ Output: "2026-12-21T02:58:00+00:00"
    """
    return as_utc(dt).isoformat() if dt is not None else None


def as_utc_optional(dt: datetime | None) -> datetime | None:
    """Chuẩn hóa đối tượng datetime về UTC và giữ nguyên None nếu đầu vào rỗng."""
    return as_utc(dt) if dt is not None else None


def get_client_ip(request: Request) -> str:
    """Trích xuất địa chỉ IP client từ request, trả về 'unknown' nếu không có."""
    return request.client.host if request.client else "unknown"


def get_owned_child(
    db: Session,
    child_id: str,
    parent_id: str,
    detail: str = "Không tìm thấy hồ sơ trẻ thuộc tài khoản này",
) -> Child:
    """Truy vấn hồ sơ Child thuộc quyền sở hữu của parent_id hoặc ném HTTP 404."""
    child = (
        db.query(Child)
        .filter(Child.id == child_id, Child.parent_id == parent_id)
        .first()
    )
    if not child:
        raise HTTPException(status_code=404, detail=detail)
    return child


def get_owned_device(
    db: Session,
    device_id: str,
    parent_id: str,
    detail: str = "Không tìm thấy thiết bị",
) -> Device:
    """Truy vấn thiết bị thuộc con của parent_id (chống IDOR) hoặc ném HTTP 404."""
    device = (
        db.query(Device)
        .join(Child)
        .filter(Device.id == device_id, Child.parent_id == parent_id)
        .first()
    )
    if not device:
        raise HTTPException(status_code=404, detail=detail)
    return device
