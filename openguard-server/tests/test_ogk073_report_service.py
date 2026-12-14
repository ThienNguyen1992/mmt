"""Tests for OGK-073: report_service aggregations (daily, hourly, weekly, top 10, blocked)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.security import hash_password
from app.database import Base
from app.models.child import Child
from app.models.device import Device
from app.models.event import Event, EventType
from app.models.parent import Parent
from app.services import report_service


def test_report_service_aggregates_real_events() -> None:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    try:
        parent = Parent(
            email="rep@example.com", password_hash=hash_password("Pass123!"), role="parent"
        )
        db.add(parent)
        db.flush()
        child = Child(parent_id=parent.id, name_enc="Be A", age_group="6-11")
        db.add(child)
        db.flush()
        dev = Device(child_id=child.id, fingerprint_enc="fp", name="PC")
        db.add(dev)
        db.flush()

        now = datetime.now(timezone.utc)
        today_10 = datetime(now.year, now.month, now.day, 10, 0, tzinfo=timezone.utc)
        yesterday_15 = today_10 - timedelta(days=1)

        events = [
            Event(
                idempotency_key="k1",
                ts=today_10,
                device_id=dev.id,
                child_id=child.id,
                type=EventType.app_stop,
                subject="winword.exe",
                duration_sec=600,
            ),
            Event(
                idempotency_key="k2",
                ts=today_10,
                device_id=dev.id,
                child_id=child.id,
                type=EventType.app_stop,
                subject="chrome.exe",
                duration_sec=300,
            ),
            Event(
                idempotency_key="k3",
                ts=yesterday_15,
                device_id=dev.id,
                child_id=child.id,
                type=EventType.app_stop,
                subject="winword.exe",
                duration_sec=900,
            ),
            Event(
                idempotency_key="k4",
                ts=today_10,
                device_id=dev.id,
                child_id=child.id,
                type=EventType.domain_query,
                subject="khanacademy.org",
            ),
            Event(
                idempotency_key="k5",
                ts=today_10,
                device_id=dev.id,
                child_id=child.id,
                type=EventType.domain_query,
                subject="khanacademy.org",
            ),
            Event(
                idempotency_key="k6",
                ts=today_10,
                device_id=dev.id,
                child_id=child.id,
                type=EventType.blocked_domain,
                subject="tiktok.com",
            ),
            Event(
                idempotency_key="k7",
                ts=today_10,
                device_id=dev.id,
                child_id=child.id,
                type=EventType.blocked_app,
                subject="roblox.exe",
            ),
        ]
        db.add_all(events)
        db.commit()

        daily_apps = report_service.get_daily_app_usage(db, child.id, today_10.date())
        assert daily_apps == [
            {
                "app": "winword.exe",
                "display_name": "Microsoft Word",
                "duration_sec": 600,
                "minutes": 10.0,
            },
            {
                "app": "chrome.exe",
                "display_name": "Google Chrome",
                "duration_sec": 300,
                "minutes": 5.0,
            },
        ]

        hourly = report_service.get_daily_hourly_usage(db, child.id, today_10.date())
        assert len(hourly) == 24
        # app_stop ghi lúc app kết thúc (10:00) nên 10 + 5 phút thuộc khung 9 giờ
        assert hourly[9]["duration_sec"] == 900
        assert hourly[10]["duration_sec"] == 0

        trend = report_service.get_weekly_trend(db, child.id, num_days=7, end_date=today_10.date())
        assert len(trend) == 7
        assert trend[-1]["duration_sec"] == 900
        assert trend[-2]["duration_sec"] == 900

        top_apps = report_service.get_top_apps(db, child.id, limit=10)
        assert top_apps[0]["app"] == "winword.exe"
        assert top_apps[0]["duration_sec"] == 1500

        top_doms = report_service.get_top_domains(db, child.id, limit=10)
        assert top_doms == [{"domain": "khanacademy.org", "count": 2}]

        assert report_service.get_blocked_domains_summary(db, child.id) == [
            {"subject": "tiktok.com", "count": 1}
        ]
        assert report_service.get_blocked_apps_summary(db, child.id) == [
            {"subject": "roblox.exe", "display_name": "Roblox", "count": 1}
        ]

        # 4 ngày × 96 ô (15 phút/ô), múi giờ UTC (tz_offset_min=0) để khớp today_10
        act = report_service.get_activity_slots(
            db,
            child.id,
            num_days=4,
            slot_minutes=15,
            tz_offset_min=0,
            end_date=today_10.date(),
        )
        assert act["slot_minutes"] == 15
        assert act["slots_per_day"] == 96
        assert len(act["days"]) == 4
        # today_10 (10:00 UTC): winword (600s) + chrome (300s) nằm trong 09:45-10:00 (slot 39)
        today_slots = act["days"][0]["slots"]
        assert today_slots[39]["used"] is True
        assert today_slots[39]["minutes"] == 15.0
        # blocked_domain + blocked_app lúc 10:00 nằm ở slot 40 (10:00-10:15)
        assert today_slots[40]["blocked"] == 2
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
