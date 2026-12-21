"""Báo cáo chỉ hiện trang trẻ chủ động mở; ẩn quảng cáo/CDN kể cả dữ liệu cũ đã ghi."""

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


def test_top_domains_and_blocked_summary_hide_ads_and_cdn() -> None:
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        p = Parent(email="p-ads@example.com", password_hash="x", role="parent")
        db.add(p)
        db.flush()
        c = Child(parent_id=p.id, age_group="6-11")
        c.name = "Be An"
        db.add(c)
        db.flush()
        now = datetime.now(timezone.utc)
        rows = [
            (EventType.domain_query, "vnexpress.net"),
            (EventType.domain_query, "elearning.vn"),
            (EventType.domain_query, "deepintent.com"),
            (EventType.domain_query, "deepintent.com"),
            (EventType.domain_query, "smaato.net"),
            (EventType.domain_query, "rtb.mx"),
            (EventType.domain_query, "vnecdn.net"),
            (EventType.blocked_domain, "facebook.com"),
            (EventType.blocked_domain, "doubleclick.net"),
        ]
        for i, (etype, subject) in enumerate(rows):
            db.add(
                Event(
                    idempotency_key=f"k-{i}",
                    ts=now,
                    device_id="dev-1",
                    child_id=c.id,
                    type=etype,
                    subject=subject,
                    duration_sec=0,
                )
            )
        db.commit()

        top = {d["domain"] for d in report_service.get_top_domains(db, c.id)}
        assert top == {"vnexpress.net", "elearning.vn"}

        blocked = {d["subject"] for d in report_service.get_blocked_domains_summary(db, c.id)}
        assert blocked == {"facebook.com"}

        transparency = report_service.get_transparency_report(db, c.id)
        text = str(transparency)
        for hidden in ("deepintent.com", "smaato.net", "rtb.mx", "vnecdn.net", "doubleclick.net"):
            assert hidden not in text
        assert "vnexpress.net" in text
    finally:
        db.close()
        engine.dispose()
