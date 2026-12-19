"""Tests for OGK-076: 'Hôm nay em đã dùng gì' child-view screen (NT5 + read-only AuditLog)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.security import hash_password
from app.database import Base, get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.device import Device
from app.models.event import Event, EventType
from app.models.parent import Parent


@pytest.fixture()
def child_view_env():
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


def test_child_view_displays_shared_usage_svg_and_readonly_audit(child_view_env) -> None:
    client, TestingSession = child_view_env
    db = TestingSession()
    try:
        p = Parent(
            email="p-076@example.com", password_hash=hash_password("Pass123!"), role="parent"
        )
        db.add(p)
        db.flush()
        c = Child(parent_id=p.id, age_group="6-11")
        c.name = "Be Minh"
        db.add(c)
        db.flush()
        d = Device(child_id=c.id, fingerprint_enc="fp", name="PC Minh")
        db.add(d)
        db.flush()
        db.add_all(
            [
                Event(
                    idempotency_key="cv-1",
                    device_id=d.id,
                    child_id=c.id,
                    type=EventType.app_stop,
                    subject="winword.exe",
                    duration_sec=300,
                ),
                Event(
                    idempotency_key="cv-2",
                    device_id=d.id,
                    child_id=c.id,
                    type=EventType.domain_query,
                    subject="khanacademy.org",
                ),
                AuditLog(
                    parent_id=p.id,
                    child_id=c.id,
                    actor_role="parent",
                    action="update_policy",
                    ip_address="127.0.0.1",
                    new_value="quota_weekday_min=90",
                ),
            ]
        )
        db.commit()
        cid, did = c.id, d.id
    finally:
        db.close()

    from datetime import datetime, timedelta, timezone

    from app.core.csrf import generate_csrf_token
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
    csrf_tok = generate_csrf_token(cv_tok)

    apps_res = client.get(f"/reports/{cid}/top-apps")
    assert apps_res.status_code == 200
    assert "winword.exe" in apps_res.text

    dom_res = client.get(f"/reports/{cid}/top-domains")
    assert dom_res.status_code == 200
    assert "khanacademy.org" in dom_res.text

    audit_res = client.get("/audit")
    assert audit_res.status_code == 200
    assert "update_policy" in audit_res.text

    # Child-view cannot edit device policy
    assert (
        client.post(
            f"/policy/{did}", json={"content": {}}, headers={"X-CSRF-Token": csrf_tok}
        ).status_code
        == 403
    )


def test_child_view_login_code_and_sibling_idor_isolation(child_view_env) -> None:
    client, TestingSession = child_view_env
    db = TestingSession()
    try:
        p = Parent(
            email="p-cv-login@example.com",
            password_hash=hash_password("StrongPass123!"),
            role="parent",
        )
        db.add(p)
        db.flush()
        c1 = Child(parent_id=p.id, age_group="6-11")
        c1.name = "Be Mot"
        c2 = Child(parent_id=p.id, age_group="12-15")
        c2.name = "Be Hai"
        db.add_all([c1, c2])
        db.flush()
        db.add_all(
            [
                AuditLog(
                    parent_id=p.id,
                    child_id=c1.id,
                    actor_role="parent",
                    action="update_policy",
                    ip_address="127.0.0.1",
                    old_value="quota_weekday_min=90",
                    new_value="quota_weekday_min=60",
                ),
                AuditLog(
                    parent_id=p.id,
                    child_id=c2.id,
                    actor_role="parent",
                    action="create_child",
                    ip_address="127.0.0.1",
                    new_value="age_group=12-15",
                ),
            ]
        )
        db.commit()
        c1_id, c2_id = c1.id, c2.id
    finally:
        db.close()

    # Parent logs in and generates one-time child-view code for c1
    login_res = client.post(
        "/auth/login",
        json={"email": "p-cv-login@example.com", "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200
    p_csrf = login_res.json()["csrf_token"]

    code_res = client.post(
        "/auth/child-view-code",
        json={"child_id": c1_id},
        headers={"X-CSRF-Token": p_csrf},
    )
    assert code_res.status_code == 200
    code = code_res.json()["code"]
    assert len(code) == 8

    # Child logs in using the 8-char code (new session replaces parent session)
    client.cookies.clear()
    child_login_res = client.post("/auth/child-login", json={"code": code})
    assert child_login_res.status_code == 200
    assert child_login_res.json()["role"] == "child-view"
    assert child_login_res.json()["child_id"] == c1_id

    # One-time code cannot be reused
    assert client.post("/auth/child-login", json={"code": code}).status_code == 401

    me_res = client.get("/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["role"] == "child-view"
    assert me_res.json()["child_id"] == c1_id

    # Query-level anti-IDOR: c1 child-view can read c1, blocked 403 on sibling c2
    assert client.get(f"/reports/{c1_id}/daily").status_code == 200
    assert client.get(f"/reports/{c2_id}/daily").status_code == 403
    assert client.get(f"/audit?child_id={c2_id}").status_code == 403

    audit_res = client.get("/audit")
    assert audit_res.status_code == 200
    assert all(item["child_id"] == c1_id for item in audit_res.json()["items"])
    assert any(item["old_value"] == "quota_weekday_min=90" for item in audit_res.json()["items"])
