"""Tests for OGK-074: /reports API RBAC & IDOR protection (parent 404, child-view 403)."""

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
def reports_api_env():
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


def test_reports_idor_and_child_view_isolation(reports_api_env) -> None:
    client, TestingSession = reports_api_env
    db = TestingSession()
    try:
        pa = Parent(
            email="pa-074@example.com", password_hash=hash_password("Pass123!"), role="parent"
        )
        pb = Parent(
            email="pb-074@example.com", password_hash=hash_password("Pass123!"), role="parent"
        )
        db.add_all([pa, pb])
        db.flush()

        c_an = Child(parent_id=pa.id, age_group="6-11")
        c_an.name = "Be An"
        c_binh = Child(parent_id=pa.id, age_group="6-11")
        c_binh.name = "Be Binh"
        c_other = Child(parent_id=pb.id, age_group="6-11")
        c_other.name = "Be Ngoai"
        db.add_all([c_an, c_binh, c_other])
        db.commit()
        an_id, binh_id, other_id = c_an.id, c_binh.id, c_other.id
    finally:
        db.close()

    login_a = client.post(
        "/auth/login", json={"email": "pa-074@example.com", "password": "Pass123!"}
    )
    csrf_a = login_a.json()["csrf_token"]

    # Parent A can read all 5 endpoints for own child
    for ep in ("daily", "weekly", "top-apps", "top-domains", "blocked"):
        assert client.get(f"/reports/{an_id}/{ep}").status_code == 200
        # Parent A reading Parent B's child -> 404
        assert client.get(f"/reports/{other_id}/{ep}").status_code == 404

    # Switch to child-view for Be An
    client.post("/auth/child-view", json={"child_id": an_id}, headers={"X-CSRF-Token": csrf_a})
    assert client.get(f"/reports/{an_id}/daily").status_code == 200
    act_res = client.get(f"/reports/{an_id}/activity-slots?days=4&slot_min=15")
    assert act_res.status_code == 200
    assert act_res.json()["slots_per_day"] == 96
    assert len(act_res.json()["days"]) == 4
    # child-view for Be An reading Be Binh -> 403
    assert client.get(f"/reports/{binh_id}/daily").status_code == 403
    assert client.get(f"/reports/{binh_id}/activity-slots").status_code == 403
