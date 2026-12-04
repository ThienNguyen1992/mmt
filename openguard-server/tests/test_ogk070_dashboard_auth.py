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


def test_login_page_and_local_static_assets_without_external_cdn(server_client) -> None:
    client, _ = server_client
    resp = client.get("/dashboard/login")
    assert resp.status_code == 200
    assert 'name="viewport"' in resp.text
    assert 'href="/static/css/style.css"' in resp.text
    assert "/auth/login" in resp.text
    assert "cdn.jsdelivr.net" not in resp.text

    chart_js = client.get("/static/js/chart.umd.min.js")
    assert chart_js.status_code == 200
    assert len(chart_js.content) > 50_000

    css = client.get("/static/css/style.css")
    assert css.status_code == 200


def test_child_view_session_blocked_from_parent_dashboard_and_isolated(server_client) -> None:
    client, TestingSession = server_client
    db = TestingSession()
    try:
        parent = Parent(
            email="parent-070@example.com",
            password_hash=hash_password("StrongPass123!"),
            role="parent",
        )
        db.add(parent)
        db.flush()
        child_a = Child(parent_id=parent.id, name_enc="Be A", age_group="6-11")
        child_b = Child(parent_id=parent.id, name_enc="Be B", age_group="6-11")
        db.add_all([child_a, child_b])
        db.commit()
        child_a_id = child_a.id
        child_b_id = child_b.id
    finally:
        db.close()

    login_res = client.post(
        "/auth/login",
        json={"email": "parent-070@example.com", "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200
    csrf_tok = login_res.json()["csrf_token"]

    cv_res = client.post(
        "/auth/child-view",
        json={"child_id": child_a_id},
        headers={"X-CSRF-Token": csrf_tok},
    )
    assert cv_res.status_code == 200

    dash = client.get("/dashboard", follow_redirects=False)
    assert dash.status_code == 302
    assert dash.headers["location"] == f"/dashboard/child-view/{child_a_id}"

    other = client.get(f"/dashboard/child-view/{child_b_id}")
    assert other.status_code == 403
