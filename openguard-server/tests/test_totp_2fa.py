"""Tests cho xác thực 2 yếu tố TOTP 2FA cho phụ huynh (F5 - điểm cộng)."""

from __future__ import annotations

import pyotp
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
from app.models.parent import Parent


@pytest.fixture()
def totp_env():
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


def test_totp_setup_enable_two_step_login_backup_code_and_disable(totp_env) -> None:
    client, TestingSession = totp_env
    db = TestingSession()
    try:
        p = Parent(
            email="p-totp@example.com",
            password_hash=hash_password("StrongPass123!"),
            role="parent",
        )
        db.add(p)
        db.commit()
    finally:
        db.close()

    # Login initially (2FA disabled) -> immediate session
    login1 = client.post("/auth/login", json={"email": "p-totp@example.com", "password": "StrongPass123!"})
    assert login1.status_code == 200
    assert login1.json().get("requires_totp") is None
    csrf = login1.json()["csrf_token"]

    # Setup TOTP -> returns secret + SVG QR data URL
    setup_res = client.post("/auth/totp/setup", headers={"X-CSRF-Token": csrf})
    assert setup_res.status_code == 200
    secret = setup_res.json()["secret"]
    assert setup_res.json()["qr_data_url"].startswith("data:image/svg+xml;base64,")
    assert "otpauth://totp/" in setup_res.json()["otpauth_uri"]

    # Wrong OTP fails enable
    assert (
        client.post(
            "/auth/totp/enable",
            json={"otp_code": "000000"},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 400
    )

    # Valid OTP enables 2FA and returns 8 one-time backup codes
    valid_otp = pyotp.TOTP(secret).now()
    enable_res = client.post(
        "/auth/totp/enable",
        json={"otp_code": valid_otp},
        headers={"X-CSRF-Token": csrf},
    )
    assert enable_res.status_code == 200
    assert enable_res.json()["totp_enabled"] is True
    backup_codes = enable_res.json()["backup_codes"]
    assert len(backup_codes) == 8

    # Secret in DB is encrypted (not stored in plaintext)
    db2 = TestingSession()
    try:
        row = db2.query(Parent).filter(Parent.email == "p-totp@example.com").one()
        assert row.totp_enabled is True
        assert row.totp_secret_enc != secret
    finally:
        db2.close()

    # Logout and re-login -> requires_totp=True without setting session cookie yet
    assert client.post("/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    client.cookies.clear()

    step1 = client.post("/auth/login", json={"email": "p-totp@example.com", "password": "StrongPass123!"})
    assert step1.status_code == 200
    assert step1.json()["requires_totp"] is True
    challenge = step1.json()["challenge_token"]
    assert client.get("/auth/me").status_code == 401

    # Wrong OTP fails 401
    bad_step2 = client.post("/auth/login/totp", json={"challenge_token": challenge, "otp_code": "000000"})
    assert bad_step2.status_code == 401

    # Valid TOTP logs in
    ok_step2 = client.post(
        "/auth/login/totp",
        json={"challenge_token": challenge, "otp_code": pyotp.TOTP(secret).now()},
    )
    assert ok_step2.status_code == 200
    assert ok_step2.json()["role"] == "parent"
    assert ok_step2.json()["csrf_token"]
    assert client.get("/auth/me").status_code == 200

    # Backup code works once to log in and cannot be reused
    client.cookies.clear()
    step1_b = client.post("/auth/login", json={"email": "p-totp@example.com", "password": "StrongPass123!"})
    ch_b = step1_b.json()["challenge_token"]
    used_backup = backup_codes[0]
    assert (
        client.post("/auth/login/totp", json={"challenge_token": ch_b, "otp_code": used_backup}).status_code
        == 200
    )
    client.cookies.clear()
    step1_c = client.post("/auth/login", json={"email": "p-totp@example.com", "password": "StrongPass123!"})
    ch_c = step1_c.json()["challenge_token"]
    assert (
        client.post("/auth/login/totp", json={"challenge_token": ch_c, "otp_code": used_backup}).status_code
        == 401
    )

    # Login with OTP and disable 2FA
    ok_c = client.post(
        "/auth/login/totp",
        json={"challenge_token": ch_c, "otp_code": pyotp.TOTP(secret).now()},
    )
    csrf3 = ok_c.json()["csrf_token"]
    dis_res = client.post(
        "/auth/totp/disable",
        json={"password": "StrongPass123!", "otp_code": pyotp.TOTP(secret).now()},
        headers={"X-CSRF-Token": csrf3},
    )
    assert dis_res.status_code == 200
    assert dis_res.json()["totp_enabled"] is False

    db3 = TestingSession()
    try:
        actions = [a.action for a in db3.query(AuditLog).all()]
        assert "enable_totp" in actions
        assert "disable_totp" in actions
    finally:
        db3.close()
