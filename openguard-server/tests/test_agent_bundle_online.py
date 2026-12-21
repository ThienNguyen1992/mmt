"""Gói cài Agent khi Server deploy online (Render): tên miền công khai, cổng 443, không ghim cert."""

import io
import json
import zipfile

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


def _login_parent(client: TestClient) -> None:
    from app.core.security import hash_password
    from app.database import SessionLocal
    from app.models.parent import Parent

    email = "bundle.online@example.com"
    db = SessionLocal()
    try:
        if not db.query(Parent).filter(Parent.email == email).first():
            db.add(Parent(email=email, password_hash=hash_password("BundleOnline123!"), role="parent"))
            db.commit()
    finally:
        db.close()
    assert client.post("/auth/login", json={"email": email, "password": "BundleOnline123!"}).status_code == 200


def test_online_bundle_uses_public_host_port_and_public_ca(monkeypatch, tmp_path):
    (tmp_path / "OGKAgent.exe").write_bytes(b"MZ-agent")
    (tmp_path / "OGKAgentTray.exe").write_bytes(b"MZ-tray")
    monkeypatch.setattr(settings, "agent_server_host", "openguard-kid-server.onrender.com")
    monkeypatch.setattr(settings, "agent_server_port", 443)
    monkeypatch.setattr(settings, "agent_tls_mode", "public_ca")
    monkeypatch.setattr(settings, "agent_dist_dir", str(tmp_path))

    client = TestClient(app, base_url="https://testserver")
    _login_parent(client)
    # Ô nhập IP trên Web (nếu có) bị bỏ qua: Server tự biết tên miền công khai của mình
    res = client.get("/enroll/agent-bundle?server_host=10.0.0.5")
    assert res.status_code == 200

    with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
        names = set(zf.namelist())
        assert {"OGKAgent.exe", "OGKAgentTray.exe", "setup.bat"} <= names
        assert not any(n.startswith("certs/") for n in names)
        assert zf.getinfo("OGKAgent.exe").compress_type == zipfile.ZIP_STORED
        boot = json.loads(zf.read("agent_bootstrap.json"))
        assert boot == {
            "server_host": "openguard-kid-server.onrender.com",
            "server_port": 443,
            "tls_mode": "public_ca",
        }
        bat = zf.read("setup.bat").decode("utf-8")
        assert "--host openguard-kid-server.onrender.com --port 443 --public-ca" in bat


def test_local_bundle_keeps_pinned_mode_by_default(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "agent_server_host", "")
    monkeypatch.setattr(settings, "agent_server_port", 0)
    monkeypatch.setattr(settings, "agent_tls_mode", "pinned")
    client = TestClient(app, base_url="https://testserver")
    _login_parent(client)
    res = client.get("/enroll/agent-bundle?server_host=192.168.1.10")
    assert res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
        boot = json.loads(zf.read("agent_bootstrap.json"))
        assert boot["server_host"] == "192.168.1.10"
        assert boot["server_port"] == settings.server_port
        assert boot["tls_mode"] == "pinned"
        assert "--public-ca" not in zf.read("setup.bat").decode("utf-8")
