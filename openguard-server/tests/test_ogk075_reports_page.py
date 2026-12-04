"""Tests for OGK-075: Offline Chart.js reporting page and Stored-XSS textContent protection."""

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
from app.models.device import Device
from app.models.event import Event, EventType
from app.models.parent import Parent


@pytest.fixture()
def reports_ui_env():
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


def test_reports_page_uses_local_chartjs_and_xss_safe_textcontent(reports_ui_env) -> None:
    client, TestingSession = reports_ui_env
    db = TestingSession()
    try:
        p = Parent(
            email="p-075@example.com", password_hash=hash_password("Pass123!"), role="parent"
        )
        db.add(p)
        db.flush()
        c = Child(parent_id=p.id, age_group="6-11")
        c.name = "<script>alert(1)</script>"
        db.add(c)
        db.flush()
        d = Device(child_id=c.id, fingerprint_enc="fp", name="PC")
        db.add(d)
        db.flush()
        db.add(
            Event(
                idempotency_key="xss-1",
                device_id=d.id,
                child_id=c.id,
                type=EventType.app_stop,
                subject="<script>alert(2)</script>",
                duration_sec=120,
            )
        )
        db.commit()
        cid = c.id
    finally:
        db.close()

    client.post("/auth/login", json={"email": "p-075@example.com", "password": "Pass123!"})
    res = client.get(f"/dashboard/children/{cid}/reports")
    assert res.status_code == 200
    assert "/static/js/chart.umd.min.js" in res.text
    assert "cdn." not in res.text
    # Ensure DOM rendering uses textContent and avoids unsafe innerHTML
    assert "td.textContent" in res.text
    assert "innerHTML" not in res.text
    # Jinja autoescapes child.name containing <script>
    assert "<script>alert(1)</script>" not in res.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in res.text

    # /reports API still returns the raw JSON subject safely for textContent rendering
    api_res = client.get(f"/reports/{cid}/top-apps")
    assert api_res.status_code == 200
    assert api_res.json()["items"][0]["app"] == "<script>alert(2)</script>"
