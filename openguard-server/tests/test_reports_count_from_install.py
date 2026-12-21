"""Báo cáo web/app chỉ tính từ lần cài (ghép đôi) gần nhất của từng máy, kể cả khi cài lại cùng máy."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models.device import Device
from app.models.event import Event, EventType
from app.services import report_service
from tests.test_initial_policy_on_enroll import _create_child, _enroll, env  # noqa: F401


def _add(db, device_id: str, child_id: str, etype: EventType, subject: str, ts: datetime) -> None:
    db.add(
        Event(
            idempotency_key=f"{subject}-{ts.isoformat()}",
            ts=ts,
            device_id=device_id,
            child_id=child_id,
            type=etype,
            subject=subject,
            duration_sec=600 if etype == EventType.app_stop else 0,
        )
    )


def test_reinstall_same_machine_restarts_web_and_app_counts(env) -> None:  # noqa: F811
    client, headers, Session = env
    child_id = _create_child(client, headers, "Be Cai Lai", "6-11")
    first = _enroll(client, headers, child_id, "FP-REINSTALL")

    db = Session()
    try:
        dev = db.query(Device).filter(Device.id == first["device_id"]).one()
        assert dev.enrolled_at is not None
        # Giả lập lần cài trước đã có dữ liệu từ sáng
        dev.enrolled_at = datetime.now(timezone.utc) - timedelta(hours=6)
        old = datetime.now(timezone.utc) - timedelta(hours=1)
        _add(db, dev.id, child_id, EventType.domain_query, "old-site.vn", old)
        _add(db, dev.id, child_id, EventType.app_stop, "oldgame.exe", old)
        db.commit()
        assert {d["domain"] for d in report_service.get_top_domains(db, child_id)} == {
            "old-site.vn"
        }
    finally:
        db.close()

    # Cài lại trên cùng máy: dùng lại device_id nhưng mốc đếm chuyển sang lúc cài xong
    second = _enroll(client, headers, child_id, "FP-REINSTALL")
    assert second["device_id"] == first["device_id"]

    db = Session()
    try:
        now = datetime.now(timezone.utc) + timedelta(seconds=5)
        _add(db, second["device_id"], child_id, EventType.domain_query, "hocmai.vn", now)
        _add(db, second["device_id"], child_id, EventType.app_stop, "word.exe", now)
        db.commit()

        domains = {d["domain"] for d in report_service.get_top_domains(db, child_id)}
        assert domains == {"hocmai.vn"}
        text = str(report_service.get_transparency_report(db, child_id))
        assert "old-site.vn" not in text and "oldgame" not in text
        assert "hocmai.vn" in text
    finally:
        db.close()
