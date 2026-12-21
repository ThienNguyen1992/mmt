"""Báo cáo ngày/tuần trả đủ số liệu cho web và tính theo giờ địa phương (vd UTC+7)."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database import Base
from app.models.child import Child
from app.models.device import Device
from app.models.event import Event, EventType
from app.models.parent import Parent
from app.services import report_service

VN = 420  # UTC+7


def _db():
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    parent = Parent(email="tz@example.com", password_hash="x", role="parent")
    db.add(parent)
    db.flush()
    child = Child(parent_id=parent.id, name_enc="Be", age_group="6-11")
    db.add(child)
    db.flush()
    dev = Device(child_id=child.id, fingerprint_enc="fp", name="PC")
    db.add(dev)
    db.flush()
    return db, child.id, dev.id


def _ev(db, child_id, dev_id, key, ts, typ, subject, dur=0):
    db.add(
        Event(
            idempotency_key=key,
            ts=ts,
            device_id=dev_id,
            child_id=child_id,
            type=typ,
            subject=subject,
            duration_sec=dur,
        )
    )


def test_daily_summary_and_local_day_boundaries() -> None:
    db, cid, did = _db()
    # 00:30 ngày 14/12 giờ VN = 17:30 ngày 13/12 UTC -> phải tính vào ngày 14 theo giờ VN
    _ev(
        db,
        cid,
        did,
        "a",
        datetime(2026, 12, 13, 17, 30, tzinfo=timezone.utc),
        EventType.app_stop,
        "chrome.exe",
        1200,
    )
    # 10:00 ngày 14/12 giờ VN
    _ev(
        db,
        cid,
        did,
        "b",
        datetime(2026, 12, 14, 3, 0, tzinfo=timezone.utc),
        EventType.app_stop,
        "solitaire.exe",
        600,
    )
    _ev(
        db,
        cid,
        did,
        "c",
        datetime(2026, 12, 14, 3, 0, tzinfo=timezone.utc),
        EventType.blocked_domain,
        "tiktok.com",
    )
    _ev(
        db,
        cid,
        did,
        "d",
        datetime(2026, 12, 14, 3, 0, tzinfo=timezone.utc),
        EventType.blocked_app,
        "roblox.exe",
    )
    db.commit()

    day = date(2026, 12, 14)
    vn = report_service.get_daily_summary(db, cid, day, tz_offset_min=VN)
    assert vn == {
        "date": "2026-12-14",
        "total_minutes": 30.0,
        "total_seconds": 1800,
        "blocked_count": 2,
    }

    utc = report_service.get_daily_summary(db, cid, day, tz_offset_min=0)
    assert utc["total_minutes"] == 10.0  # phiên 17:30 UTC thuộc ngày 13 theo UTC

    hourly = report_service.get_daily_hourly_usage(db, cid, day, tz_offset_min=VN)
    by_hour = {h["hour"]: h["duration_sec"] for h in hourly}
    # 00:10–00:30 -> giờ 0 (phiên bắt đầu 00:10); 09:50–10:00 -> giờ 9
    assert by_hour[0] == 1200
    assert by_hour[9] == 600
    assert sum(by_hour.values()) == 1800

    trend = report_service.get_weekly_trend(db, cid, num_days=2, end_date=day, tz_offset_min=VN)
    assert [(t["date"], t["duration_sec"]) for t in trend] == [
        ("2026-12-13", 0),
        ("2026-12-14", 1800),
    ]


def test_hourly_splits_session_across_hours_and_clips_to_day() -> None:
    db, cid, did = _db()
    # Kết thúc 09:20 UTC sau 30 phút -> 08:50–09:20: 10 phút giờ 8, 20 phút giờ 9
    _ev(
        db,
        cid,
        did,
        "x",
        datetime(2026, 12, 14, 9, 20, tzinfo=timezone.utc),
        EventType.app_stop,
        "a.exe",
        1800,
    )
    # Kết thúc 00:10 sau 30 phút -> chỉ 10 phút thuộc ngày 14
    _ev(
        db,
        cid,
        did,
        "y",
        datetime(2026, 12, 14, 0, 10, tzinfo=timezone.utc),
        EventType.app_stop,
        "b.exe",
        1800,
    )
    db.commit()
    hourly = report_service.get_daily_hourly_usage(db, cid, date(2026, 12, 14))
    by_hour = {h["hour"]: h["duration_sec"] for h in hourly}
    assert by_hour[8] == 600 and by_hour[9] == 1200 and by_hour[0] == 600
