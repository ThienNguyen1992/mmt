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

    login_res = client.post(
        "/auth/login", json={"email": "p-076@example.com", "password": "Pass123!"}
    )
    csrf_tok = login_res.json()["csrf_token"]
    client.post("/auth/child-view", json={"child_id": cid}, headers={"X-CSRF-Token": csrf_tok})

    res = client.get(f"/dashboard/child-view/{cid}")
    assert res.status_code == 200
    assert "Hôm nay em đã dùng gì?" in res.text
    assert "<svg" in res.text
    assert "winword.exe" in res.text
    assert "khanacademy.org" in res.text
    assert "update_policy" in res.text

    # Child-view cannot edit device policy
    assert client.get(f"/dashboard/devices/{did}/policy").status_code == 403
