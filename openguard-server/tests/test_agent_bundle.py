"""Tests for GET /enroll/agent-bundle standalone EXE ZIP download endpoint."""

import io
import json
import zipfile

from fastapi.testclient import TestClient

from app.main import app


def test_download_agent_bundle_requires_auth_and_returns_valid_zip():
    client = TestClient(app, base_url="https://testserver")

    unauth = client.get("/enroll/agent-bundle")
    assert unauth.status_code == 401

    reg = client.post(
        "/auth/register",
        json={"email": "bundle.parent@example.com", "password": "BundlePassword123!"},
    )
    assert reg.status_code in (201, 409)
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
