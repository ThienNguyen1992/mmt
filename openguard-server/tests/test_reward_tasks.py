"""Tests cho cơ chế nhiệm vụ thưởng giờ (F1 - CÓ THÌ TỐT)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.csrf import generate_csrf_token
from app.core.security import generate_session_token, hash_password
from app.core.ws_manager import manager
from app.database import Base, get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.device import Device
from app.models.event import Event, EventType
from app.models.misc import Session as SessionModel
from app.models.parent import Parent


@pytest.fixture()
def rewards_env():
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


def test_reward_task_lifecycle_idor_and_add_minutes_dispatch(rewards_env) -> None:
    client, TestingSession = rewards_env
    db = TestingSession()
    try:
        p1 = Parent(email="p1-rw@example.com", password_hash=hash_password("StrongPass123!"), role="parent")
        p2 = Parent(email="p2-rw@example.com", password_hash=hash_password("StrongPass123!"), role="parent")
        db.add_all([p1, p2])
        db.flush()

        c1 = Child(parent_id=p1.id, age_group="6-11")
        c1.name = "Be A"
        c2 = Child(parent_id=p1.id, age_group="12-15")
        c2.name = "Be B"
        c_other = Child(parent_id=p2.id, age_group="6-11")
        c_other.name = "Be Ngoai"
        db.add_all([c1, c2, c_other])
        db.flush()

        d1 = Device(child_id=c1.id, fingerprint_enc="fp-rw-1", name="Laptop A")
        db.add(d1)
        db.commit()
        c1_id, c2_id, c_other_id, d1_id = c1.id, c2.id, c_other.id, d1.id
    finally:
        db.close()

    # 1. Parent p1 creates a 20-min reward task for c1; cannot create for p2's child (404)
    login_p1 = client.post("/auth/login", json={"email": "p1-rw@example.com", "password": "StrongPass123!"})
    p1_csrf = login_p1.json()["csrf_token"]

    assert (
        client.post(
            "/rewards",
            json={"child_id": c_other_id, "title": "Hack", "reward_minutes": 10},
            headers={"X-CSRF-Token": p1_csrf},
        ).status_code
        == 404
    )

    create_res = client.post(
        "/rewards",
        json={"child_id": c1_id, "title": "Lam xong bai tap Toan", "reward_minutes": 20},
        headers={"X-CSRF-Token": p1_csrf},
    )
    assert create_res.status_code == 201
    task_id = create_res.json()["id"]
    assert create_res.json()["status"] == "assigned"

    # 2. Switch to c1 child-view -> can view/submit c1's task, blocked 403 on sibling c2
    cv_tok = generate_session_token()
    db2 = TestingSession()
    try:
        ch = db2.query(Child).filter(Child.id == c1_id).one()
        db2.add(
            SessionModel(
                parent_id=ch.parent_id,
                child_id=c1_id,
                role="child-view",
                session_token=cv_tok,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
        )
        db2.commit()
    finally:
        db2.close()
    client.cookies.set("ogk_session", cv_tok)
    cv_csrf = generate_csrf_token(cv_tok)

    assert client.get(f"/rewards?child_id={c2_id}").status_code == 403
    list_res = client.get("/rewards")
    assert list_res.status_code == 200
    assert len(list_res.json()["items"]) == 1

    # Child-view cannot review/approve own task (403)
    assert (
        client.post(
            f"/rewards/{task_id}/review",
            json={"action": "approve"},
            headers={"X-CSRF-Token": cv_csrf},
        ).status_code
        == 403
    )

    # Child-view marks task completed
    sub_res = client.post(
        f"/rewards/{task_id}/submit",
        json={"child_note": "Con lam xong roi a"},
        headers={"X-CSRF-Token": cv_csrf},
    )
    assert sub_res.status_code == 200
    assert sub_res.json()["status"] == "completed_pending"

    # 3. Parent approves -> queues add_minutes=20, records override_granted Event + AuditLog
    client.cookies.clear()
    login_p1_b = client.post("/auth/login", json={"email": "p1-rw@example.com", "password": "StrongPass123!"})
    p1_csrf_b = login_p1_b.json()["csrf_token"]
    manager.pop_pending_commands(d1_id)  # clear any leftover

    rev_res = client.post(
        f"/rewards/{task_id}/review",
        json={"action": "approve", "parent_note": "Gioi lam!"},
        headers={"X-CSRF-Token": p1_csrf_b},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "approved"

    pending_cmds = manager.pop_pending_commands(d1_id)
    assert any(cmd.get("type") == "add_minutes" and cmd.get("minutes") == 20 for cmd in pending_cmds)

    db3 = TestingSession()
    try:
        ev = db3.query(Event).filter(Event.child_id == c1_id, Event.type == EventType.override_granted).first()
        assert ev is not None
        assert ev.subject == "reward_task:20min"
        assert ev.duration_sec == 1200
        audit = db3.query(AuditLog).filter(AuditLog.action == "approve_reward_task").first()
        assert audit is not None
    finally:
        db3.close()
