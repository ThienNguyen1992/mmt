"""Tests for instant Agent disconnect alerts (Service Manager Stop & >3 restarts) and Web Ack."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.security import generate_device_access_token, hash_password
from app.database import Base, get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.device import Device
from app.models.parent import Parent


@pytest.fixture()
def alert_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    db = TestingSession()
    p1 = Parent(
        email="p1-alert@example.com",
        password_hash=hash_password("StrongPass123!"),
        role="parent",
    )
    p2 = Parent(
        email="p2-alert@example.com",
        password_hash=hash_password("StrongPass123!"),
        role="parent",
    )
    db.add_all([p1, p2])
    db.flush()

    c1 = Child(parent_id=p1.id, age_group="6-11")
    c1.name = "Bé Minh"
    db.add(c1)
    db.flush()

    dev = Device(child_id=c1.id, fingerprint="FP-ALERT-001", name="Laptop-Win11", is_active=True)
    db.add(dev)
    db.commit()
    dev_id = dev.id
    db.close()

    def _override():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override
    with TestClient(app, base_url="https://testserver") as client:
        yield client, TestingSession, dev_id, generate_device_access_token(dev_id)
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_agent_disconnect_creates_alert_sets_offline_and_parent_can_ack(alert_env):
    client, TestingSession, dev_id, dev_token = alert_env
    dev_headers = {"Authorization": f"Bearer {dev_token}"}

    # 1. Agent gửi heartbeat -> online
    hb = client.post(
        f"/policy/heartbeat/{dev_id}",
        json={"policy_version": 0, "quota_used_min": 5, "is_locked": False},
        headers=dev_headers,
    )
    assert hb.status_code == 200

    # 2. Agent báo tắt từ Service Manager -> offline ngay & tạo cảnh báo
    disc = client.post(
        f"/policy/disconnect/{dev_id}",
        json={"reason": "service_manager_stop"},
        headers=dev_headers,
    )
    assert disc.status_code == 200
    alert_id = disc.json()["alert_id"]

    # Token thiết bị khác (device_id mismatch) -> 403
    bad_disc = client.post(
        "/policy/disconnect/other-device",
        json={"reason": "service_manager_stop"},
        headers=dev_headers,
    )
    assert bad_disc.status_code == 403

    # 3. Phụ huynh đăng nhập xem overview & alerts
    login_p1 = client.post(
        "/auth/login",
        json={"email": "p1-alert@example.com", "password": "StrongPass123!"},
    )
    assert login_p1.status_code == 200
    csrf_p1 = login_p1.json()["csrf_token"]

    overview = client.get("/children/overview")
    assert overview.status_code == 200
    ov_data = overview.json()
    assert ov_data["children"][0]["devices"][0]["is_online"] is False
    assert len(ov_data["alerts"]) == 1
    assert ov_data["alerts"][0]["id"] == alert_id
    assert ov_data["alerts"][0]["alert_type"] == "service_manager_stop"
    assert "Windows Service Manager" in ov_data["alerts"][0]["message"]

    alerts_res = client.get("/devices/alerts")
    assert alerts_res.status_code == 200
    assert len(alerts_res.json()["alerts"]) == 1

    # Audit log cũng lưu sự kiện ngắt kết nối
    db = TestingSession()
    audit_row = (
        db.query(AuditLog)
        .filter(AuditLog.action == "agent_disconnect:service_manager_stop")
        .first()
    )
    assert audit_row is not None
    db.close()

    # 4. Phụ huynh khác không thể ack cảnh báo (IDOR) -> 404
    client2 = TestClient(app, base_url="https://testserver")
    login_p2 = client2.post(
        "/auth/login",
        json={"email": "p2-alert@example.com", "password": "StrongPass123!"},
    )
    csrf_p2 = login_p2.json()["csrf_token"]
    idor_ack = client2.post(
        f"/devices/alerts/{alert_id}/ack",
        headers={"X-CSRF-Token": csrf_p2},
    )
    assert idor_ack.status_code == 404

    # 5. Chủ tài khoản ack cảnh báo -> biến mất khỏi danh sách chưa đọc
    ack = client.post(
        f"/devices/alerts/{alert_id}/ack",
        headers={"X-CSRF-Token": csrf_p1},
    )
    assert ack.status_code == 200
    assert client.get("/devices/alerts").json()["alerts"] == []


def test_heartbeat_security_flag_creates_single_admin_alert(alert_env):
    from app.models.device_alert import DeviceAlert

    client, TestingSession, dev_id, dev_token = alert_env
    dev_headers = {"Authorization": f"Bearer {dev_token}"}
    body = {
        "policy_version": 0,
        "quota_used_min": 0,
        "security_flags": ["child_account_is_admin", "made_up_flag"],
    }
    for _ in range(3):  # heartbeat lặp lại không tạo cảnh báo trùng
        res = client.post(f"/policy/heartbeat/{dev_id}", json=body, headers=dev_headers)
        assert res.status_code == 200, res.text

    db = TestingSession()
    try:
        alerts = db.query(DeviceAlert).filter(DeviceAlert.device_id == dev_id).all()
        assert [a.alert_type for a in alerts] == ["child_account_is_admin"]
        assert "Administrators" in alerts[0].message
        assert "Laptop-Win11" in alerts[0].message
        # Phụ huynh đã xác nhận -> nếu trẻ vẫn là admin thì cảnh báo lại
        alerts[0].acknowledged = True
        db.commit()
    finally:
        db.close()

    client.post(f"/policy/heartbeat/{dev_id}", json=body, headers=dev_headers)
    db = TestingSession()
    try:
        pending = db.query(DeviceAlert).filter(DeviceAlert.acknowledged.is_(False)).count()
        assert pending == 1
    finally:
        db.close()

    too_many = dict(body, security_flags=["x"] * 9)
    assert (
        client.post(f"/policy/heartbeat/{dev_id}", json=too_many, headers=dev_headers).status_code
        == 422
    )
