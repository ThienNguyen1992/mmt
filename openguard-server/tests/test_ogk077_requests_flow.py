"""Tests for OGK-077: NT3 ChildRequest -> Parent Approval -> Policy Update / Add Minutes."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.security import generate_device_access_token, hash_password, verify_policy_signature
from app.database import Base, get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.child_request import ChildRequest
from app.models.device import Device
from app.models.event import Event, EventType
from app.models.parent import Parent
from app.models.policy import Policy


@pytest.fixture()
def requests_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def _override():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override
    with TestClient(app, base_url="https://testserver") as c:
        yield c, TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_nt3_extra_time_and_wrong_block_full_approval_loop(requests_env) -> None:
    client, TestingSession = requests_env
    db = TestingSession()
    try:
        pa = Parent(
            email="pa-077@example.com", password_hash=hash_password("Pass123!"), role="parent"
        )
        pb = Parent(
            email="pb-077@example.com", password_hash=hash_password("Pass123!"), role="parent"
        )
        db.add_all([pa, pb])
        db.flush()

        child = Child(parent_id=pa.id, age_group="6-11")
        child.name = "Be Nam"
        db.add(child)
        db.flush()

        dev = Device(child_id=child.id, fingerprint_enc="fp-77", name="PC Nam", is_active=True)
        db.add(dev)
        db.commit()
        cid, did = child.id, dev.id
    finally:
        db.close()

    dev_tok = generate_device_access_token(did)
    now_iso = datetime.now(timezone.utc).isoformat()

    # 1. Agent posts unlock_request events -> creates pending ChildRequest rows
    batch_res = client.post(
        "/events/batch",
        json={
            "events": [
                {
                    "idempotency_key": f"req-time-{uuid.uuid4()}",
                    "ts": now_iso,
                    "device_id": did,
                    "child_id": cid,
                    "type": "unlock_request",
                    "subject": "extra_time_15min",
                    "duration_sec": 0,
                },
                {
                    "idempotency_key": f"req-wb-{uuid.uuid4()}",
                    "ts": now_iso,
                    "device_id": did,
                    "child_id": cid,
                    "type": "unlock_request",
                    "subject": "wrong_block:hocmai.vn",
                    "duration_sec": 0,
                },
            ]
        },
        headers={"Authorization": f"Bearer {dev_tok}"},
    )
    assert batch_res.status_code == 200
    assert batch_res.json()["inserted"] == 2

    # 2. Parent B tries to approve Parent A's request -> 404
    login_b = client.post(
        "/auth/login", json={"email": "pb-077@example.com", "password": "Pass123!"}
    )
    csrf_b = login_b.json()["csrf_token"]
    db = TestingSession()
    reqs = db.query(ChildRequest).order_by(ChildRequest.created_at.asc()).all()
    db.close()
    assert len(reqs) == 2
    req_time, req_wb = reqs[0], reqs[1]

    assert (
        client.post(
            f"/requests/{req_time.id}/respond",
            json={"action": "approve"},
            headers={"X-CSRF-Token": csrf_b},
        ).status_code
        == 404
    )

    # 3. Parent A logs in, views /requests, approves both requests
    login_a = client.post(
        "/auth/login", json={"email": "pa-077@example.com", "password": "Pass123!"}
    )
    csrf_a = login_a.json()["csrf_token"]
    assert "hocmai.vn" in client.get("/requests/api").text

    # Missing CSRF -> 403
    assert (
        client.post(f"/requests/{req_time.id}/respond", json={"action": "approve"}).status_code
        == 403
    )

    # Approve extra_time
    r1 = client.post(
        f"/requests/{req_time.id}/respond",
        json={"action": "approve"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "approved"

    # Approve wrong_block -> updates signed Policy adding hocmai.vn
    r2 = client.post(
        f"/requests/{req_wb.id}/respond",
        json={"action": "approve"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert r2.status_code == 200
    assert r2.json()["status"] == "approved"

    # Offline device retrieves queued add_minutes & notification on Heartbeat
    hb = client.post(
        f"/policy/heartbeat/{did}",
        json={"policy_version": 0, "quota_used_min": 10},
        headers={"Authorization": f"Bearer {dev_tok}"},
    )
    assert hb.status_code == 200
    pending_cmds = hb.json()["pending_commands"]
    assert any(c["type"] == "add_minutes" and c["minutes"] == 15 for c in pending_cmds)

    db = TestingSession()
    try:
        pol = (
            db.query(Policy).filter(Policy.device_id == did).order_by(Policy.version.desc()).first()
        )
        assert pol is not None
        assert verify_policy_signature(pol.content_json, pol.signature) is True
        content = json.loads(pol.content_json)
        assert "hocmai.vn" in content["domain_rules"]["custom_allowed_domains"]
        overrides = db.query(Event).filter(Event.type == EventType.override_granted).all()
        assert len(overrides) == 2
        audits = db.query(AuditLog).filter(AuditLog.action == "respond_child_request").all()
        assert len(audits) == 2
    finally:
        db.close()


def test_extra_time_expires_next_day_while_wrong_block_stays_valid(requests_env) -> None:
    from datetime import datetime, timedelta, timezone

    from app.shared_utils.request_limits import max_extra_time_requests_for_time

    assert max_extra_time_requests_for_time(datetime(2026, 12, 15, 23, 15)) == 3
    assert max_extra_time_requests_for_time(datetime(2026, 12, 15, 23, 30)) == 2
    assert max_extra_time_requests_for_time(datetime(2026, 12, 15, 23, 45)) == 1
    assert max_extra_time_requests_for_time(datetime(2026, 12, 15, 23, 46)) == 0

    client, TestingSession = requests_env
    db = TestingSession()
    try:
        pa = Parent(
            email="pa-exp@example.com", password_hash=hash_password("Pass123!"), role="parent"
        )
        db.add(pa)
        db.flush()
        ca = Child(parent_id=pa.id, age_group="6-11")
        ca.name = "Be An"
        db.add(ca)
        db.flush()
        dev = Device(child_id=ca.id, fingerprint_enc="fp-exp", name="PC An")
        db.add(dev)
        db.flush()

        old_day = (datetime.now().astimezone() - timedelta(days=5)).strftime("%Y-%m-%d")
        req_old_time = ChildRequest(
            child_id=ca.id,
            device_id=dev.id,
            request_type="extra_time",
            subject="extra_time_15min",
            requested_minutes=15,
            requested_date=old_day,
            created_at=datetime.now(timezone.utc) - timedelta(days=5),
        )
        req_old_wb = ChildRequest(
            child_id=ca.id,
            device_id=dev.id,
            request_type="wrong_block",
            subject="olm.vn",
            requested_date=old_day,
            created_at=datetime.now(timezone.utc) - timedelta(days=5),
        )
        db.add_all([req_old_time, req_old_wb])
        db.commit()
        old_time_id, old_wb_id = req_old_time.id, req_old_wb.id
    finally:
        db.close()

    login_a = client.post(
        "/auth/login", json={"email": "pa-exp@example.com", "password": "Pass123!"}
    )
    csrf_a = login_a.json()["csrf_token"]

    listed = client.get("/requests/api").json()["items"]
    by_id = {it["id"]: it for it in listed}
    assert by_id[old_time_id]["status"] == "expired"
    assert by_id[old_wb_id]["status"] == "pending"

    # Expired extra_time cannot be approved/rejected
    exp_res = client.post(
        f"/requests/{old_time_id}/respond",
        json={"action": "approve"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert exp_res.status_code == 409

    # Old wrong_block can still be approved 5 days later
    wb_res = client.post(
        f"/requests/{old_wb_id}/respond",
        json={"action": "approve"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert wb_res.status_code == 200
    assert wb_res.json()["status"] == "approved"
