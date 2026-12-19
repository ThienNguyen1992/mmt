"""Dịch vụ tự động dọn dẹp dữ liệu quá hạn 90 ngày (Event, AuditLog, ChildRequest)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.audit import AuditLog
from app.models.child_request import ChildRequest
from app.models.device_alert import DeviceAlert
from app.models.event import Event
from app.models.reward_task import RewardTask

# Số ngày lưu trữ dữ liệu tối đa mặc định trước khi tự động xóa vĩnh viễn.
DEFAULT_RETENTION_DAYS = 90


# Xóa vĩnh viễn các bản ghi đã quá hạn lưu trữ theo retention_days:
# 1. Tính mốc thời gian cutoff lùi retention_days ngày so với now (hoặc UTC hiện tại).
# 2. Xóa các bản ghi Event, AuditLog, ChildRequest và DeviceAlert có thời gian tạo nhỏ hơn cutoff, commit và trả về số lượng đã xóa.
def purge_expired_records(
    db: Session,
    retention_days: int = DEFAULT_RETENTION_DAYS,
    now: datetime | None = None,
) -> dict[str, int]:
    """Xóa các bản ghi Event, AuditLog, ChildRequest và DeviceAlert cũ hơn retention_days ngày.

    Ví dụ Input:
        db=Session(), retention_days=90, now=datetime(2026, 5, 1, tzinfo=timezone.utc)
    Ví dụ Output:
        {"events_deleted": 120, "audit_logs_deleted": 5, "child_requests_deleted": 2,
         "device_alerts_deleted": 1}
    """
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=int(retention_days))

    deleted_events = db.query(Event).filter(Event.ts < cutoff).delete(synchronize_session=False)
    deleted_audits = (
        db.query(AuditLog).filter(AuditLog.created_at < cutoff).delete(synchronize_session=False)
    )
    deleted_requests = (
        db.query(ChildRequest)
        .filter(ChildRequest.created_at < cutoff)
        .delete(synchronize_session=False)
    )
    deleted_alerts = (
        db.query(DeviceAlert)
        .filter(DeviceAlert.created_at < cutoff)
        .delete(synchronize_session=False)
    )
    deleted_rewards = (
        db.query(RewardTask)
        .filter(RewardTask.created_at < cutoff)
        .delete(synchronize_session=False)
    )
    db.commit()
    return {
        "events_deleted": int(deleted_events),
        "audit_logs_deleted": int(deleted_audits),
        "child_requests_deleted": int(deleted_requests),
        "device_alerts_deleted": int(deleted_alerts),
        "reward_tasks_deleted": int(deleted_rewards),
    }


# Vòng lặp nền tự động dọn dữ liệu quá hạn định kỳ:
# 1. Trong khi stop_event chưa bật, mở phiên SessionLocal, gọi purge_expired_records (rollback nếu lỗi, luôn đóng phiên).
# 2. Chờ tín hiệu stop_event với thời gian chờ interval_sec trước khi lặp lại chu kỳ tiếp theo.
async def run_retention_loop(
    stop_event: asyncio.Event,
    retention_days: int = DEFAULT_RETENTION_DAYS,
    interval_sec: float = 24 * 3600,
) -> None:
    """Vòng lặp nền chạy định kỳ mỗi 24 giờ trong vòng đời FastAPI để dọn dữ liệu cũ.

    Ví dụ Input:
        stop_event=asyncio.Event(), retention_days=90, interval_sec=86400
    Ví dụ Output:
        None (chạy nền đến khi stop_event được kích hoạt)
    """
    while not stop_event.is_set():
        db = SessionLocal()
        try:
            purge_expired_records(db, retention_days=retention_days)
        except Exception:
            db.rollback()
        finally:
            db.close()
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_sec)
        except TimeoutError:
            continue
