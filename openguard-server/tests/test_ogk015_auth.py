import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import verify_password
from app.database import Base, get_db
from app.main import app
from app.models.parent import Parent


@pytest.fixture
def test_setup():
    test_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, base_url="https://testserver") as client:
        yield client, TestingSessionLocal
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)


def _admin_csrf(client, session_factory):
    from app.config import settings
    from app.core.security import hash_password

    db = session_factory()
    try:
        if not db.query(Parent).filter(Parent.email == settings.admin_email).first():
            db.add(
                Parent(
                    email=settings.admin_email,
                    password_hash=hash_password(settings.admin_password),
                    role="admin",
                )
            )
            db.commit()
    finally:
        db.close()

    res = client.post(
        "/auth/login",
        json={"email": settings.admin_email, "password": settings.admin_password},
    )
    assert res.status_code == 200
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_public_register_disabled(test_setup):
    client, _ = test_setup
    res = client.post(
        "/auth/register",
        json={"email": "phuhuynh@example.com", "password": "PasswordStrong123"},
    )
    assert res.status_code == 404


def test_admin_create_parent_success_argon2id(test_setup):
    client, session_factory = test_setup
    headers = _admin_csrf(client, session_factory)
    payload = {
        "email": "phuhuynh@example.com",
        "password": "PasswordStrong123",
    }
    res = client.post("/admin/parents", json=payload, headers=headers)
    assert res.status_code == 201
    data = res.json()
    assert data["email"] == payload["email"]
    assert data["role"] == "parent"
    assert "id" in data

    # Kiểm tra trực tiếp trong DB
    db = session_factory()
    try:
        parent = db.query(Parent).filter(Parent.email == payload["email"]).first()
        assert parent is not None
        assert parent.password_hash.startswith("$argon2id$")
        assert verify_password("PasswordStrong123", parent.password_hash) is True
        assert verify_password("WrongPassword!", parent.password_hash) is False
    finally:
        db.close()


def test_admin_create_parent_password_too_short(test_setup):
    client, session_factory = test_setup
    headers = _admin_csrf(client, session_factory)
    payload = {
        "email": "short@example.com",
        "password": "Short1234",
    }
    res = client.post("/admin/parents", json=payload, headers=headers)
    assert res.status_code == 422


def test_admin_create_parent_duplicate_email(test_setup):
    client, session_factory = test_setup
    headers = _admin_csrf(client, session_factory)
    payload = {
        "email": "duplicate@example.com",
        "password": "ValidPassword123",
    }
    res1 = client.post("/admin/parents", json=payload, headers=headers)
    assert res1.status_code == 201

    res2 = client.post("/admin/parents", json=payload, headers=headers)
    assert res2.status_code == 409
    assert res2.json()["detail"] == "Email đã được đăng ký"


def test_admin_create_parent_invalid_email(test_setup):
    client, session_factory = test_setup
    headers = _admin_csrf(client, session_factory)
    payload = {
        "email": "khong-phai-email",
        "password": "ValidPassword123",
    }
    res = client.post("/admin/parents", json=payload, headers=headers)
    assert res.status_code == 422
