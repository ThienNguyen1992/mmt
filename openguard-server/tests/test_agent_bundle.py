"""Tests for GET /enroll/agent-bundle standalone EXE ZIP download endpoint."""

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app


@pytest.fixture
def isolated_db():
    """Database SQLite riêng trong bộ nhớ, không ghi vào openguard.db thật."""
    import app.models as _models  # noqa: F401  (đăng ký bảng; không đè biến app)
    from app.database import Base, get_db

    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        sess = TestingSession()
        try:
            yield sess
        finally:
            sess.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestingSession
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_download_agent_bundle_requires_auth_and_returns_valid_zip(isolated_db):
    client = TestClient(app, base_url="https://testserver")

    unauth = client.get("/enroll/agent-bundle")
    assert unauth.status_code == 401

    from app.core.security import hash_password
    from app.models.parent import Parent

    db = isolated_db()
    try:
        if not db.query(Parent).filter(Parent.email == "bundle.parent@example.com").first():
            db.add(
                Parent(
                    email="bundle.parent@example.com",
                    password_hash=hash_password("BundlePassword123!"),
                    role="parent",
                )
            )
            db.commit()
    finally:
        db.close()
    login = client.post(
        "/auth/login",
        json={"email": "bundle.parent@example.com", "password": "BundlePassword123!"},
    )
    assert login.status_code == 200

    res = client.get("/enroll/agent-bundle?server_host=172.21.192.1")
    assert res.status_code == 200
    assert "application/zip" in res.headers["content-type"]

    with zipfile.ZipFile(io.BytesIO(res.content), "r") as zf:
        names = set(zf.namelist())
        assert "agent_bootstrap.json" in names
        assert "setup.bat" in names
        assert "start_hidden.bat" in names
        assert "uninstall.bat" in names
        assert "run_hidden.vbs" in names
        assert "OGKAgent.exe" in names
        assert "OGKAgentTray.exe" in names
        assert "README_INSTALL.txt" in names
        bootstrap = json.loads(zf.read("agent_bootstrap.json").decode("utf-8"))
        assert bootstrap["server_host"] == "172.21.192.1"
        bat_text = zf.read("setup.bat").decode("utf-8")
        assert "net session" in bat_text
        assert "INSTALL_DIR=%ProgramFiles%\\OpenGuardKids" in bat_text
        assert "OGKAgent.exe --enroll" in bat_text
        assert "OGKAgent.exe --setup-acl" in bat_text
        assert "OGKAgent.exe --install" in bat_text
        assert "OGKAgentTray.exe" in bat_text
        assert "172.21.192.1" in bat_text
