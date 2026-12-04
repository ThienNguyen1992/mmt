"""90-day data retention service purging expired Events, AuditLogs, and ChildRequests."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.audit import AuditLog
from app.models.child_request import ChildRequest
from app.models.event import Event

DEFAULT_RETENTION_DAYS = 90


def purge_expired_records(
    db: Session,
    retention_days: int = DEFAULT_RETENTION_DAYS,
    now: datetime | None = None,
) -> dict[str, int]:
    """Delete Events, AuditLogs, and ChildRequests older than ``retention_days``."""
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
    db.commit()
    return {
        "events_deleted": int(deleted_events),
        "audit_logs_deleted": int(deleted_audits),
        "child_requests_deleted": int(deleted_requests),
    }


async def run_retention_loop(
    stop_event: asyncio.Event,
    retention_days: int = DEFAULT_RETENTION_DAYS,
    interval_sec: float = 24 * 3600,
) -> None:
    """Periodic 24-hour background retention job started during FastAPI lifespan."""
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
        except asyncio.TimeoutError:
            continue
