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

    res = client.get("/dashboard")
    assert res.status_code == 200
    assert "Be An" in res.text
    assert "Be Bi Mat" not in res.text
    assert "Laptop Online" in res.text
    assert "PC Offline" in res.text
    assert "Online" in res.text
    assert "Offline" in res.text
    assert "Nghị định 13/2023" in res.text
    assert "Khóa ngay" in res.text
    assert "Cộng 15 phút" in res.text

    # POST /dashboard/children without valid CSRF -> 403
    bad_child = client.post(
        "/dashboard/children",
        data={"name": "Be Moi", "age_group": "6-11", "csrf_token": "wrong"},
    )
    assert bad_child.status_code == 403

    # POST /dashboard/children with valid CSRF -> 303 redirect and child shows on overview
    good_child = client.post(
        "/dashboard/children",
        data={"name": "Be Moi", "age_group": "6-11", "csrf_token": csrf_tok},
        follow_redirects=False,
    )
    assert good_child.status_code == 303
    assert "Be Moi" in client.get("/dashboard").text
