"""Báo cáo ngày trả thêm số giây chính xác để trang của trẻ hiện giờ:phút:giây như Tray."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database import Base
from app.models.child import Child
from app.models.event import Event, EventType
from app.models.parent import Parent
from app.services import report_service


def test_daily_report_and_summary_expose_exact_seconds() -> None:
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        parent = Parent(email="p-sec@example.com", password_hash="x", role="parent")
        db.add(parent)
        db.flush()
        child = Child(parent_id=parent.id, age_group="6-11")
        child.name = "Be Giay"
        db.add(child)
        db.flush()
        now = datetime.now(timezone.utc)
        for i, (app_name, sec) in enumerate((("word.exe", 4530), ("chrome.exe", 47))):
            db.add(
                Event(
                    idempotency_key=f"sec-{i}",
                    ts=now,
                    device_id="dev-1",
                    child_id=child.id,
                    type=EventType.app_stop,
                    subject=app_name,
                    duration_sec=sec,
                )
            )
        db.commit()

        daily = report_service.get_daily_report(db, child.id)
        assert daily["total_seconds"] == 4577  # 1 giờ 16 phút 17 giây, không bị làm tròn phút
        assert {a["app"]: a["duration_sec"] for a in daily["apps"]} == {
            "word.exe": 4530,
            "chrome.exe": 47,
        }
        assert report_service.get_daily_summary(db, child.id)["total_seconds"] == 4577
    finally:
        db.close()
        engine.dispose()
