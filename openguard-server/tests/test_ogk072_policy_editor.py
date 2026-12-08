"""Tests for OGK-072: Visual 7x48 Policy Editor, Pydantic validation, Ed25519 sign, CSRF, Audit."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.security import hash_password, verify_policy_signature
from app.database import Base, get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.device import Device
from app.models.parent import Parent
from app.models.policy import Policy


@pytest.fixture()
def policy_editor_env():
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


def test_policy_editor_saves_signed_version_writes_audit_and_enforces_csrf(
    policy_editor_env,
) -> None:
    client, TestingSession = policy_editor_env
    db = TestingSession()
    try:
        p1 = Parent(
            email="parent-072@example.com",
            password_hash=hash_password("StrongPass123!"),
            role="parent",
        )
        p2 = Parent(
            email="other-072@example.com",
            password_hash=hash_password("StrongPass123!"),
            role="parent",
        )
        db.add_all([p1, p2])
        db.flush()

        c1 = Child(parent_id=p1.id, age_group="6-11")
        c1.name = "Be An"
        c2 = Child(parent_id=p2.id, age_group="6-11")
        c2.name = "Be Khac"
        db.add_all([c1, c2])
        db.flush()

        d1 = Device(child_id=c1.id, fingerprint_enc="fp1", name="May Tinh")
        d2 = Device(child_id=c2.id, fingerprint_enc="fp2", name="May Nguoi Khac")
        db.add_all([d1, d2])
        db.commit()
        d1_id, d2_id = d1.id, d2.id
    finally:
        db.close()

    login_res = client.post(
        "/auth/login",
        json={"email": "parent-072@example.com", "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200
    csrf_tok = login_res.json()["csrf_token"]

    page = client.get(f"/devices/{d1_id}/policy")
    assert page.status_code == 200
    assert page.json()["device_id"] == d1_id

    # Unowned device returns 404
    assert client.get(f"/devices/{d2_id}/policy").status_code == 404

    schedule_336 = ("B" * 14 + "A" * 28 + "B" * 6) * 7
    policy_payload = {
        "content": {
            "quota_weekday_min": 75,
            "quota_weekend_min": 150,
            "weekly_schedule": schedule_336,
            "app_rules": {
                "mode": "blacklist",
                "rules": [
                    {
                        "match_type": "name",
                        "value": "roblox.exe",
                        "action": "block",
                        "group": "game",
                    },
                    {
                        "match_type": "name",
                        "value": "winword.exe",
                        "action": "allow",
                        "group": "study",
                    },
                ],
                "group_quotas_min": {"game": 40},
            },
            "domain_rules": {
                "age_preset": "6-11",
                "safesearch_enforce": True,
                "blocked_categories": ["social_media", "inappropriate"],
                "custom_blocked_domains": ["tiktok.com", "game-bad.example"],
                "custom_allowed_domains": ["hocmai.vn"],
            },
        }
    }

    # Missing CSRF -> 403
    bad_post = client.post(
        f"/policy/{d1_id}",
        json=policy_payload,
        headers={"X-CSRF-Token": "tampered"},
    )
    assert bad_post.status_code == 403

    # Valid POST -> creates signed Policy v1 + AuditLog
    ok_post = client.post(
        f"/policy/{d1_id}",
        json=policy_payload,
        headers={"X-CSRF-Token": csrf_tok},
    )
    assert ok_post.status_code == 200

    db = TestingSession()
    try:
        pol = db.query(Policy).filter(Policy.device_id == d1_id).first()
        assert pol is not None
        assert pol.version == 1
        assert verify_policy_signature(pol.content_json, pol.signature) is True
        parsed = json.loads(pol.content_json)
        assert parsed["quota_weekday_min"] == 75
        assert parsed["app_rules"]["group_quotas_min"] == {"game": 40}
        assert len(parsed["weekly_schedule"]) == 336

        audit = db.query(AuditLog).filter(AuditLog.action == "update_policy").first()
        assert audit is not None
        assert audit.new_value == pol.content_json
    finally:
        db.close()
