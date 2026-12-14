"""Hồi quy cho các lỗi tìm thấy khi review: race WebSocket, lệnh khẩn bị mất, chèn lệnh .bat."""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.security import generate_device_access_token, hash_password
from app.core.ws_manager import ConnectionManager, manager
from app.database import Base, get_db
from app.main import app
from app.models import Child, Device, Parent


@pytest.fixture
def env():
    test_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=test_engine)

    db = TestingSessionLocal()
    parent = Parent(email="review.fix@example.com", password_hash=hash_password("StrongPass123!"))
    db.add(parent)
    db.flush()
    child = Child(parent_id=parent.id, name="Bé Review")
    db.add(child)
    db.flush()
    device = Device(child_id=child.id, fingerprint="FP-REVIEW", is_active=True)
    db.add(device)
    db.commit()
    ids = {"dev": device.id, "tok": generate_device_access_token(device.id)}
    db.close()

    def override_get_db():
        s = TestingSessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    manager.pending_offline.pop(ids["dev"], None)
    with TestClient(app, base_url="https://testserver") as client:
        login = client.post(
            "/auth/login",
            json={"email": "review.fix@example.com", "password": "StrongPass123!"},
        )
        csrf = {"X-CSRF-Token": login.json()["csrf_token"]}
        yield client, ids, csrf
    manager.pending_offline.pop(ids["dev"], None)
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


class _FakeWS:
    def __init__(self):
        self.sent: list[str] = []

    async def accept(self):
        pass

    async def send_text(self, text: str):
        self.sent.append(text)


def test_stale_ws_disconnect_does_not_remove_newer_connection():
    async def scenario():
        mgr = ConnectionManager()
        old_ws, new_ws = _FakeWS(), _FakeWS()
        await mgr.connect("dev-1", old_ws)
        await mgr.connect("dev-1", new_ws)  # Agent kết nối lại trước khi kết nối cũ bị đóng
        await mgr.disconnect("dev-1", old_ws)  # Kết nối cũ ngắt muộn
        assert mgr.active_connections["dev-1"] is new_ws
        assert await mgr.send_command("dev-1", {"type": "lock_now"}) is True
        assert json.loads(new_ws.sent[0])["type"] == "lock_now"

    asyncio.run(scenario())


def test_emergency_command_to_offline_device_is_queued_and_flushed_on_ws_connect(env):
    client, ids, csrf = env
    dev = ids["dev"]

    res = client.post(f"/commands/send/{dev}", json={"type": "lock_now"}, headers=csrf)
    assert res.status_code == 200
    assert res.json()["delivered"] is False
    assert [c["type"] for c in manager.pending_offline[dev]] == ["lock_now"]

    with client.websocket_connect(
        f"/commands/ws/{dev}", headers={"Authorization": f"Bearer {ids['tok']}"}
    ) as ws:
        pushed = json.loads(ws.receive_text())
        assert pushed["type"] == "lock_now"
    assert not manager.pending_offline.get(dev)


@pytest.mark.parametrize(
    "bad_host",
    ["x&calc", "1.2.3.4 & del C:\\x", 'evil" --host x', "a|b", "%TEMP%", "host^name", "a b"],
)
def test_agent_bundle_rejects_cmd_injection_in_server_host(env, bad_host):
    client, _, _ = env
    res = client.get("/enroll/agent-bundle", params={"server_host": bad_host})
    assert res.status_code == 422


@pytest.mark.parametrize("good_host", ["192.168.1.10", "ogk.local", "server-01.example.vn", "::1"])
def test_agent_bundle_accepts_valid_hosts(env, good_host):
    client, _, _ = env
    res = client.get("/enroll/agent-bundle", params={"server_host": good_host})
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/zip"
