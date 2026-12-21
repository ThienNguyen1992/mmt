"""Tests for OGK-071: Parent overview dashboard (1:n:m), 120s online status, CSRF, Decree 13."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.security import hash_password
from app.database import Base, get_db
from app.main import app
from app.models.child import Child
from app.models.device import Device
from app.models.parent import Parent


@pytest.fixture()
def overview_env():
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


def test_overview_renders_only_owned_children_online_offline_and_decree13_controls(
    overview_env,
) -> None:
    client, TestingSession = overview_env
    now = datetime.now(timezone.utc)
    db = TestingSession()
    try:
        p1 = Parent(
            email="parent1-071@example.com",
            password_hash=hash_password("StrongPass123!"),
            role="parent",
        )
        p2 = Parent(
            email="parent2-071@example.com",
            password_hash=hash_password("StrongPass123!"),
            role="parent",
        )
        db.add_all([p1, p2])
        db.flush()

        c1 = Child(parent_id=p1.id, age_group="6-11")
        c1.name = "Be An"
        c2 = Child(parent_id=p2.id, age_group="12-15")
        c2.name = "Be Bi Mat"
        db.add_all([c1, c2])
        db.flush()

        d_online = Device(
            child_id=c1.id,
            fingerprint_enc="fp1",
            name="Laptop Online",
            is_active=True,
            is_locked=True,
            last_seen_at=now - timedelta(seconds=30),
        )
        d_offline = Device(
            child_id=c1.id,
            fingerprint_enc="fp2",
            name="PC Offline",
            is_active=True,
            last_seen_at=now - timedelta(seconds=180),
        )
        db.add_all([d_online, d_offline])
        db.commit()
    finally:
        db.close()

    login_res = client.post(
        "/auth/login",
        json={"email": "parent1-071@example.com", "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200
    csrf_tok = login_res.json()["csrf_token"]

    res = client.get("/children/overview")
    assert res.status_code == 200
    payload = res.json()
    assert len(payload["children"]) == 1
    assert payload["children"][0]["name"] == "Be An"
    devs = {d["name"]: d["is_online"] for d in payload["children"][0]["devices"]}
    assert devs == {"Laptop Online": True, "PC Offline": False}
    lock_states = {d["name"]: d["is_locked"] for d in payload["children"][0]["devices"]}
    assert lock_states == {"Laptop Online": True, "PC Offline": False}

    # POST /children without valid CSRF -> 403
    bad_child = client.post(
        "/children",
        json={"name": "Be Moi", "age_group": "6-11"},
        headers={"X-CSRF-Token": "wrong"},
    )
    assert bad_child.status_code == 403

    # POST /children with valid CSRF -> 201 and child shows on overview
    good_child = client.post(
        "/children",
        json={"name": "Be Moi", "age_group": "6-11"},
        headers={"X-CSRF-Token": csrf_tok},
    )
    assert good_child.status_code == 201
    new_child_id = good_child.json()["id"]
    names = [c["name"] for c in client.get("/children/overview").json()["children"]]
    assert "Be Moi" in names

    # Active pairing code created by parent persists across overview refreshes / browsers
    code_res = client.post(
        "/enroll/create-code",
        json={"child_id": new_child_id, "consent_confirmed": True},
        headers={"X-CSRF-Token": csrf_tok},
    )
    assert code_res.status_code == 200
    created_code = code_res.json()["code"]
    ov_after = client.get("/children/overview").json()["children"]
    new_child_entry = next(c for c in ov_after if c["id"] == new_child_id)
    assert new_child_entry["active_enrollment_code"]["code"] == created_code
    assert new_child_entry["active_enrollment_code"]["expires_in_sec"] > 0
