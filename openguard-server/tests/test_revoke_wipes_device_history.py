"""Xóa máy trên Dashboard cũng xóa lịch sử web/app của máy đó để cài lại bắt đầu trắng."""

from __future__ import annotations

from datetime import datetime, timezone

from app.models.app_name import AppDisplayName
from app.models.audit import AuditLog
from app.models.device import Device
from app.models.event import Event, EventType
from app.services import report_service
from tests.test_initial_policy_on_enroll import _create_child, _enroll, env  # noqa: F401


def _event(db, device_id: str, child_id: str, key: str, etype: EventType, subject: str) -> None:
    db.add(
        Event(
            idempotency_key=key,
            ts=datetime.now(timezone.utc),
            device_id=device_id,
            child_id=child_id,
            type=etype,
            subject=subject,
            duration_sec=300 if etype == EventType.app_stop else 0,
        )
    )


def test_revoke_deletes_only_that_devices_history_and_reinstall_starts_blank(env) -> None:  # noqa: F811
    client, headers, Session = env
    child_id = _create_child(client, headers, "Be Xoa May", "6-11")
    pc1 = _enroll(client, headers, child_id, "FP-PC-ONE-0001")
    pc2 = _enroll(client, headers, child_id, "FP-PC-TWO-0002")

    db = Session()
    try:
        _event(db, pc1["device_id"], child_id, "a1", EventType.domain_query, "hocmai.vn")
        _event(db, pc1["device_id"], child_id, "a2", EventType.app_stop, "word.exe")
        _event(db, pc1["device_id"], child_id, "a3", EventType.blocked_domain, "facebook.com")
        _event(db, pc2["device_id"], child_id, "b1", EventType.domain_query, "vnexpress.net")
        db.add(
            AppDisplayName(
                device_id=pc1["device_id"],
                child_id=child_id,
                process_name="word.exe",
                display_name="Word",
            )
        )
        db.commit()
    finally:
        db.close()

    res = client.post(f"/enroll/revoke/{pc1['device_id']}", headers=headers)
    assert res.status_code == 200
    assert res.json()["deleted_events"] == 3

    db = Session()
    try:
        assert db.query(Event).filter(Event.device_id == pc1["device_id"]).count() == 0
        assert db.query(AppDisplayName).filter(
            AppDisplayName.device_id == pc1["device_id"]
        ).count() == 0
        # Máy khác của trẻ không bị ảnh hưởng
        assert db.query(Event).filter(Event.device_id == pc2["device_id"]).count() == 1
        assert {d["domain"] for d in report_service.get_top_domains(db, child_id)} == {
            "vnexpress.net"
        }
        assert db.query(Device).filter(Device.id == pc1["device_id"]).one().is_active is False
        audit = db.query(AuditLog).filter(AuditLog.action == "revoke_device").one()
        assert "3 sự kiện" in audit.new_value
    finally:
        db.close()

    # Cài lại sau khi xóa: là máy mới, báo cáo trắng với máy đó
    again = _enroll(client, headers, child_id, "FP-PC-ONE-0001")
    assert again["device_id"] != pc1["device_id"]
    db = Session()
    try:
        assert db.query(Event).filter(Event.device_id == again["device_id"]).count() == 0
    finally:
        db.close()
