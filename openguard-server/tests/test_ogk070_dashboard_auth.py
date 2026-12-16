"""Tests for OGK-070: mobile-responsive dashboard layout, local Chart.js, and RBAC auth guard."""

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
from app.models.child import Child
from app.models.parent import Parent


@pytest.fixture()
def server_client():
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


def test_auth_me_requires_session_and_returns_role_and_csrf(server_client) -> None:
    client, TestingSession = server_client
    assert client.get("/auth/me").status_code == 401

    db = TestingSession()
    try:
        db.add(
            Parent(
                email="me-070@example.com",
                password_hash=hash_password("StrongPass123!"),
                role="parent",
            )
        )
        db.commit()
    finally:
        db.close()

    login_res = client.post(
        "/auth/login",
        json={"email": "me-070@example.com", "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200

    me = client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "parent"
    assert me.json()["csrf_token"]


def test_admin_blocked_from_parent_dashboard_and_reports(server_client) -> None:
    client, TestingSession = server_client
    db = TestingSession()
    try:
        parent = Parent(
            email="parent-070@example.com",
            password_hash=hash_password("StrongPass123!"),
            role="parent",
        )
        admin = Parent(
            email="admin-070@example.com",
            password_hash=hash_password("StrongPass123!"),
            role="admin",
        )
        db.add_all([parent, admin])
        db.flush()
        child_a = Child(parent_id=parent.id, name_enc="Be A", age_group="6-11")
        db.add(child_a)
        db.commit()
        child_a_id = child_a.id
    finally:
        db.close()

    login_res = client.post(
        "/auth/login",
        json={"email": "admin-070@example.com", "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200

    me = client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "admin"

    assert client.get("/children/overview").status_code == 403
    assert client.get(f"/reports/{child_a_id}/daily").status_code == 403
