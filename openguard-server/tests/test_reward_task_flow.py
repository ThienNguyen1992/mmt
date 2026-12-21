"""Luồng nhiệm vụ mới: Làm/Từ chối → Hoàn thành/Bỏ qua → bố mẹ duyệt (tùy số phút), xóa mềm."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.csrf import generate_csrf_token
from app.core.security import generate_device_access_token, generate_session_token, hash_password
from app.core.ws_manager import manager
from app.models.child import Child
from app.models.device import Device
from app.models.misc import Session as SessionModel
from app.models.parent import Parent
from app.models.reward_task import RewardTask
from tests.test_reward_tasks import rewards_env  # noqa: F401 - fixture dùng chung


def _setup(TestingSession):
    db = TestingSession()
    try:
        p = Parent(email="flow-rw@example.com", password_hash=hash_password("StrongPass123!"), role="parent")
        db.add(p)
        db.flush()
        c = Child(parent_id=p.id, age_group="6-11")
        c.name = "Be Flow"
        c2 = Child(parent_id=p.id, age_group="6-11")
        c2.name = "Be Khac"
        db.add_all([c, c2])
        db.flush()
        d = Device(child_id=c.id, fingerprint_enc="fp-flow", name="Laptop Flow")
        d2 = Device(child_id=c2.id, fingerprint_enc="fp-flow-2", name="Laptop Khac")
        db.add_all([d, d2])
        db.commit()
        return p.id, c.id, d.id, d2.id
    finally:
        db.close()


def _login(client):
    client.cookies.clear()
    res = client.post("/auth/login", json={"email": "flow-rw@example.com", "password": "StrongPass123!"})
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def _create(client, h, child_id, title="Don phong", minutes=15):
    res = client.post(
        "/rewards", json={"child_id": child_id, "title": title, "reward_minutes": minutes}, headers=h
    )
    assert res.status_code == 201
    return res.json()["id"]


def _dev(device_id):
    return {"Authorization": f"Bearer {generate_device_access_token(device_id)}"}


def test_create_pushes_notice_and_device_flow_to_approval_with_custom_minutes(rewards_env) -> None:
    client, TS = rewards_env
    _pid, cid, did, did2 = _setup(TS)
    h = _login(client)
    manager.pop_pending_commands(did)

    tid = _create(client, h, cid, minutes=15)
    cmds = manager.pop_pending_commands(did)
    assert any(c["type"] == "reward_task_new" and c["task_id"] == tid for c in cmds)

    # Thiết bị của trẻ khác không thao tác được
    assert client.post(f"/rewards/device/{tid}/action", json={"action": "accept"}, headers=_dev(did2)).status_code == 404
    # Chưa bấm Làm thì chưa Hoàn thành được
    assert client.post(f"/rewards/device/{tid}/action", json={"action": "complete"}, headers=_dev(did)).status_code == 409

    r = client.post(f"/rewards/device/{tid}/action", json={"action": "accept"}, headers=_dev(did))
    assert r.status_code == 200 and r.json()["status"] == "in_progress"

    # Trẻ đã nhận làm → bố mẹ không xóa được, chưa duyệt được
    assert client.delete(f"/rewards/{tid}", headers=h).status_code == 409
    assert client.post(f"/rewards/{tid}/review", json={"action": "approve"}, headers=h).status_code == 409

    r = client.post(
        f"/rewards/device/{tid}/action",
        json={"action": "complete", "child_note": "Xong roi a"},
        headers=_dev(did),
    )
    assert r.json()["status"] == "completed_pending" and r.json()["child_note"] == "Xong roi a"

    listed = client.get(f"/rewards?child_id={cid}").json()["items"]
    assert listed[0]["status"] == "completed_pending"

    manager.pop_pending_commands(did)
    r = client.post(f"/rewards/{tid}/review", json={"action": "approve", "reward_minutes": 40}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "approved" and r.json()["reward_minutes"] == 40
    cmds = manager.pop_pending_commands(did)
    assert any(c["type"] == "add_minutes" and c["minutes"] == 40 for c in cmds)
    # Đã duyệt thì không xóa
    assert client.delete(f"/rewards/{tid}", headers=h).status_code == 409


def test_review_minutes_must_be_1_to_240(rewards_env) -> None:
    client, TS = rewards_env
    _pid, cid, did, _ = _setup(TS)
    h = _login(client)
    tid = _create(client, h, cid)
    client.post(f"/rewards/device/{tid}/action", json={"action": "accept"}, headers=_dev(did))
    client.post(f"/rewards/device/{tid}/action", json={"action": "complete"}, headers=_dev(did))
    for bad in (0, 241):
        r = client.post(f"/rewards/{tid}/review", json={"action": "approve", "reward_minutes": bad}, headers=h)
        assert r.status_code == 422
    r = client.post(f"/rewards/{tid}/review", json={"action": "reject"}, headers=h)
    assert r.json()["status"] == "rejected"


def test_decline_and_skip_show_declined_and_are_kept_for_audit(rewards_env) -> None:
    client, TS = rewards_env
    _pid, cid, did, _ = _setup(TS)
    h = _login(client)
    t_decline = _create(client, h, cid, "Rua bat")
    t_skip = _create(client, h, cid, "Doc sach")

    r = client.post(f"/rewards/device/{t_decline}/action", json={"action": "decline"}, headers=_dev(did))
    assert r.json()["status"] == "declined"
    client.post(f"/rewards/device/{t_skip}/action", json={"action": "accept"}, headers=_dev(did))
    r = client.post(f"/rewards/device/{t_skip}/action", json={"action": "skip"}, headers=_dev(did))
    assert r.json()["status"] == "declined"

    statuses = {t["id"]: t["status"] for t in client.get("/rewards").json()["items"]}
    assert statuses[t_decline] == "declined" and statuses[t_skip] == "declined"

    # Trẻ đã từ chối / bỏ qua → bố mẹ không xóa được, nhiệm vụ vẫn hiện để lưu vết
    assert client.delete(f"/rewards/{t_decline}", headers=h).status_code == 409
    assert client.delete(f"/rewards/{t_skip}", headers=h).status_code == 409
    ids = [t["id"] for t in client.get("/rewards").json()["items"]]
    assert t_decline in ids and t_skip in ids


def test_soft_delete_unstarted_task_becomes_cancelled_for_child(rewards_env) -> None:
    client, TS = rewards_env
    _pid, cid, did, _ = _setup(TS)
    h = _login(client)
    tid = _create(client, h, cid)
    manager.pop_pending_commands(did)

    assert client.delete(f"/rewards/{tid}", headers=h).json()["deleted"] is True
    cmds = manager.pop_pending_commands(did)
    assert any(c["type"] == "reward_task_cancelled" and c["task_id"] == tid for c in cmds)

    db = TS()
    try:
        row = db.query(RewardTask).filter(RewardTask.id == tid).one()  # vẫn còn trong DB
        assert row.status == "cancelled" and row.deleted_at is not None
    finally:
        db.close()

    dev_items = client.get("/rewards/device", headers=_dev(did)).json()["items"]
    assert dev_items[0]["status"] == "cancelled"
    r = client.post(f"/rewards/device/{tid}/action", json={"action": "accept"}, headers=_dev(did))
    assert r.status_code == 409


def test_child_view_web_actions_and_parent_cannot_use_child_action(rewards_env) -> None:
    client, TS = rewards_env
    pid, cid, _did, _ = _setup(TS)
    h = _login(client)
    tid = _create(client, h, cid)
    assert client.post(f"/rewards/{tid}/child-action", json={"action": "accept"}, headers=h).status_code == 403

    tok = generate_session_token()
    db = TS()
    try:
        db.add(
            SessionModel(
                parent_id=pid,
                child_id=cid,
                role="child-view",
                session_token=tok,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
        )
        db.commit()
    finally:
        db.close()
    client.cookies.clear()
    client.cookies.set("ogk_session", tok)
    ch = {"X-CSRF-Token": generate_csrf_token(tok)}

    r = client.post(f"/rewards/{tid}/child-action", json={"action": "accept"}, headers=ch)
    assert r.json()["status"] == "in_progress"
    r = client.post(f"/rewards/{tid}/child-action", json={"action": "complete", "child_note": "ok"}, headers=ch)
    assert r.json()["status"] == "completed_pending"
    assert client.post(f"/rewards/{tid}/child-action", json={"action": "bogus"}, headers=ch).status_code == 422
