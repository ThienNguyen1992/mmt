"""Consolidated E8 integration tests: Audit, Retention 90d, Wipe Local + Server, Export."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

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
from app.models.child_request import ChildRequest
from app.models.device import Device
from app.models.event import Event, EventType
from app.models.parent import Parent
from app.services.retention_service import purge_expired_records


@pytest.fixture()
def e8_env():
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


def test_audit_readonly_for_child_view_and_privacy_delete_all_triggers_agent_wipe(
    e8_env,
) -> None:
    client, TestingSession = e8_env
    db = TestingSession()
    try:
        p = Parent(
            email="p-078@example.com", password_hash=hash_password("Pass123!"), role="parent"
        )
        db.add(p)
        db.flush()
        child = Child(parent_id=p.id, age_group="6-11")
        child.name = "Be Hoa"
        db.add(child)
        db.flush()
        dev = Device(child_id=child.id, fingerprint_enc="fp-78", name="PC Hoa", is_active=True)
        db.add(dev)
        db.flush()

        db.add_all(
            [
                Event(
                    idempotency_key=f"ev-{uuid.uuid4()}",
                    device_id=dev.id,
                    child_id=child.id,
                    type=EventType.domain_query,
                    subject="khanacademy.org",
                ),
                ChildRequest(
                    child_id=child.id,
                    device_id=dev.id,
                    request_type="extra_time",
                    subject="extra_time_15min",
                    requested_minutes=15,
                ),
                AuditLog(
                    parent_id=p.id,
                    child_id=child.id,
                    actor_role="parent",
                    action="create_child",
                    ip_address="127.0.0.1",
                    new_value="age_group=6-11",
                ),
            ]
        )
        db.commit()
        cid, did = child.id, dev.id
    finally:
        db.close()

    login_res = client.post(
        "/auth/login", json={"email": "p-078@example.com", "password": "Pass123!"}
    )
    csrf_tok = login_res.json()["csrf_token"]

    # Export transparency JSON works for parent
    exp = client.get(f"/dashboard/transparency/{cid}/export.json")
    assert exp.status_code == 200
    assert len(exp.json()["audit_logs"]) == 1

    # Switch temporarily to child-view -> read-only /audit works, delete-all forbidden (401/403)!
    from datetime import datetime, timedelta, timezone

    from app.core.security import generate_session_token
    from app.models.misc import Session as SessionModel

    cv_tok = generate_session_token()
    db2 = TestingSession()
    try:
        ch = db2.query(Child).filter(Child.id == cid).one()
        db2.add(
            SessionModel(
                parent_id=ch.parent_id,
                child_id=cid,
                role="child-view",
                session_token=cv_tok,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
        )
        db2.commit()
    finally:
        db2.close()
    client.cookies.set("ogk_session", cv_tok)
    audit_res = client.get(f"/audit?child_id={cid}")
    assert audit_res.status_code == 200
    assert audit_res.json()["items"][0]["action"] == "create_child"
    assert (
        client.post(f"/privacy/{cid}/delete-all", json={"csrf_token": csrf_tok}).status_code == 403
    )

    # Re-login as parent -> missing CSRF returns 403 -> valid delete-all wipes data
    client.cookies.clear()
    login_p = client.post(
        "/auth/login", json={"email": "p-078@example.com", "password": "Pass123!"}
    )
    csrf_p = login_p.json()["csrf_token"]
    assert client.post(f"/privacy/{cid}/delete-all", json={"csrf_token": "bad"}).status_code == 403

    wipe_res = client.post(
        f"/privacy/{cid}/delete-all",
        json={},
        headers={"X-CSRF-Token": csrf_p},
    )
    assert wipe_res.status_code == 200
    assert wipe_res.json()["deleted_events"] == 1
    assert wipe_res.json()["deleted_requests"] == 1

    db = TestingSession()
    try:
        assert db.query(Event).filter(Event.child_id == cid).count() == 0
        assert db.query(ChildRequest).filter(ChildRequest.child_id == cid).count() == 0
    finally:
        db.close()

    # Offline agent picks up wipe_local_cache command on next heartbeat!
    dev_tok = generate_device_access_token(did)
    hb = client.post(
        f"/policy/heartbeat/{did}",
        json={"policy_version": 0, "quota_used_min": 0},
        headers={"Authorization": f"Bearer {dev_tok}"},
    )
    assert any(c["type"] == "wipe_local_cache" for c in hb.json()["pending_commands"])


def test_retention_90_days_deletes_only_expired_records(e8_env) -> None:
    _, TestingSession = e8_env
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    old_ts = now - timedelta(days=95)
    fresh_ts = now - timedelta(days=30)

    db = TestingSession()
    try:
        p = Parent(email="ret@example.com", password_hash=hash_password("Pass123!"), role="parent")
        db.add(p)
        db.flush()
        c = Child(parent_id=p.id, name_enc="Be Ret", age_group="6-11")
        db.add(c)
        db.flush()
        d = Device(child_id=c.id, fingerprint_enc="fp-ret", name="PC")
        db.add(d)
        db.flush()

        db.add_all(
            [
                Event(
                    idempotency_key="old-ev",
                    ts=old_ts,
                    device_id=d.id,
                    child_id=c.id,
                    type=EventType.domain_query,
                    subject="old.example",
                ),
                Event(
                    idempotency_key="new-ev",
                    ts=fresh_ts,
                    device_id=d.id,
                    child_id=c.id,
                    type=EventType.domain_query,
                    subject="fresh.example",
                ),
                AuditLog(
                    parent_id=p.id,
                    child_id=c.id,
                    actor_role="parent",
                    action="old_action",
                    ip_address="127.0.0.1",
                    created_at=old_ts,
                ),
                AuditLog(
                    parent_id=p.id,
                    child_id=c.id,
                    actor_role="parent",
                    action="fresh_action",
                    ip_address="127.0.0.1",
                    created_at=fresh_ts,
                ),
                ChildRequest(
                    child_id=c.id,
                    device_id=d.id,
                    request_type="extra_time",
                    subject="extra_time_15min",
                    created_at=old_ts,
                ),
                ChildRequest(
                    child_id=c.id,
                    device_id=d.id,
                    request_type="extra_time",
                    subject="extra_time_15min",
                    created_at=fresh_ts,
                ),
            ]
        )
        db.commit()

        summary = purge_expired_records(db, retention_days=90, now=now)
        assert summary == {
            "events_deleted": 1,
            "audit_logs_deleted": 1,
            "child_requests_deleted": 1,
            "device_alerts_deleted": 0,
            "reward_tasks_deleted": 0,
        }
        assert db.query(Event).count() == 1
        assert db.query(AuditLog).count() == 1
        assert db.query(ChildRequest).count() == 1
    finally:
        db.close()
