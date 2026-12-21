"""Ghép đôi máy mới phải có ngay policy v1 đã ký gắn với trẻ (90/120 phút hoặc chép từ máy khác)."""

from __future__ import annotations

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
from app.models.parent import Parent
from app.models.policy import Policy
from app.services.policy_service import canonical_policy_json

EMAIL = "p-initial-policy@example.com"
PASSWORD = "StrongPass123!"


@pytest.fixture()
def env():
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def _override():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override
    from app.core.rate_limit import limiter

    limiter.reset()
    db = Session()
    db.add(Parent(email=EMAIL, password_hash=hash_password(PASSWORD), role="parent"))
    db.commit()
    db.close()
    with TestClient(app, base_url="https://testserver") as client:
        csrf = client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD}).json()[
            "csrf_token"
        ]
        yield client, {"X-CSRF-Token": csrf}, Session
    app.dependency_overrides.clear()


def _create_child(client, headers, name: str, age: str) -> str:
    res = client.post("/children", json={"name": name, "age_group": age}, headers=headers)
    assert res.status_code == 201
    return res.json()["id"]


def _enroll(client, headers, child_id: str, fingerprint: str) -> dict:
    code = client.post(
        "/enroll/create-code",
        json={"child_id": child_id, "consent_confirmed": True},
        headers=headers,
    ).json()["code"]
    res = client.post(
        "/enroll/device", json={"code": code, "fingerprint": fingerprint, "device_name": "PC"}
    )
    assert res.status_code == 200
    return res.json()


def _agent_policy(client, enrolled: dict) -> dict:
    res = client.get(
        f"/policy/{enrolled['device_id']}",
        headers={"Authorization": f"Bearer {enrolled['access_token']}"},
    )
    assert res.status_code == 200
    return res.json()


def test_new_device_gets_signed_default_policy_90_120(env) -> None:
    client, headers, _ = env
    child_id = _create_child(client, headers, "Be An", "6-11")
    enrolled = _enroll(client, headers, child_id, "fp-initial-0001")

    pol = _agent_policy(client, enrolled)
    assert pol["version"] == 1
    assert pol["content"]["quota_weekday_min"] == 90
    assert pol["content"]["quota_weekend_min"] == 120
    assert pol["content"]["domain_rules"]["age_preset"] == "6-11"
    assert set(pol["content"]["domain_rules"]["blocked_categories"]) == {
        "social_media",
        "gaming",
        "inappropriate",
    }
    assert verify_policy_signature(canonical_policy_json(pol["content"]), pol["signature"])

    web = client.get(f"/devices/{enrolled['device_id']}/policy").json()
    assert web["version"] == 1 and web["content"] == pol["content"]


def test_age_12_15_default_only_blocks_inappropriate_and_is_audited(env) -> None:
    client, headers, Session = env
    child_id = _create_child(client, headers, "Be Binh", "12-15")
    enrolled = _enroll(client, headers, child_id, "fp-initial-0002")

    pol = _agent_policy(client, enrolled)
    assert pol["content"]["domain_rules"]["age_preset"] == "12-15"
    assert pol["content"]["domain_rules"]["blocked_categories"] == ["inappropriate"]

    db = Session()
    try:
        log = db.query(AuditLog).filter(AuditLog.action == "create_initial_policy").one()
        assert log.child_id == child_id and log.actor_role == "agent"
        assert "90 phút" in log.new_value and "120 phút" in log.new_value
    finally:
        db.close()


def test_second_device_copies_latest_policy_of_same_child(env) -> None:
    client, headers, Session = env
    child_id = _create_child(client, headers, "Be Chi", "6-11")
    first = _enroll(client, headers, child_id, "fp-initial-0003")

    content = _agent_policy(client, first)["content"]
    content["quota_weekday_min"] = 45
    res = client.post(f"/policy/{first['device_id']}", json={"content": content}, headers=headers)
    assert res.status_code in (200, 201), res.text

    second = _enroll(client, headers, child_id, "fp-initial-0004")
    pol = _agent_policy(client, second)
    assert pol["version"] == 1
    assert pol["content"]["quota_weekday_min"] == 45


def test_reinstall_same_machine_keeps_existing_policy(env) -> None:
    client, headers, Session = env
    child_id = _create_child(client, headers, "Be Dung", "6-11")
    first = _enroll(client, headers, child_id, "fp-initial-0005")
    again = _enroll(client, headers, child_id, "fp-initial-0005")
    assert again["device_id"] == first["device_id"]

    db = Session()
    try:
        assert db.query(Policy).filter(Policy.device_id == first["device_id"]).count() == 1
    finally:
        db.close()
