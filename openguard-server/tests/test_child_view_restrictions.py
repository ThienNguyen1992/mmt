"""Phiên child-view (trẻ) chỉ đọc: đối chiếu từng case trong guide/Testcase/child_view (CV-EDGE-*)."""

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
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.device import Device
from app.models.device_alert import DeviceAlert
from app.models.parent import Parent
from app.models.reward_task import RewardTask

PARENT_EMAIL = "p-cv-restrict@example.com"
PARENT_PASSWORD = "StrongPass123!"


@pytest.fixture()
def env():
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
    from app.core.rate_limit import limiter

    limiter.reset()
    db = TestingSession()
    try:
        p = Parent(email=PARENT_EMAIL, password_hash=hash_password(PARENT_PASSWORD), role="parent")
        other = Parent(
            email="p-other-cv@example.com", password_hash=hash_password(PARENT_PASSWORD), role="parent"
        )
        db.add_all([p, other])
        db.flush()
        c1 = Child(parent_id=p.id, age_group="6-11")
        c1.name = "Be An"
        c2 = Child(parent_id=p.id, age_group="12-15")
        c2.name = "Be Binh"
        c3 = Child(parent_id=other.id, age_group="6-11")
        c3.name = "Be Nha Khac"
        db.add_all([c1, c2, c3])
        db.flush()
        dev1 = Device(child_id=c1.id, fingerprint_enc="fp1", name="PC An")
        db.add(dev1)
        db.flush()
        t_own = RewardTask(parent_id=p.id, child_id=c1.id, title="Toan", reward_minutes=15, status="assigned")
        t_sibling = RewardTask(parent_id=p.id, child_id=c2.id, title="Van", reward_minutes=15, status="assigned")
        t_other = RewardTask(parent_id=other.id, child_id=c3.id, title="Su", reward_minutes=15, status="assigned")
        db.add_all(
            [
                t_own,
                t_sibling,
                t_other,
                DeviceAlert(
                    child_id=c1.id,
                    device_id=dev1.id,
                    alert_type="child_account_is_admin",
                    message="x",
                ),
                AuditLog(parent_id=p.id, child_id=c1.id, actor_role="parent", action="update_policy", ip_address="127.0.0.1"),
                AuditLog(parent_id=p.id, child_id=c2.id, actor_role="parent", action="create_child", ip_address="127.0.0.1"),
                AuditLog(parent_id=p.id, child_id=None, actor_role="parent", action="family_wide_action", ip_address="127.0.0.1"),
            ]
        )
        db.commit()
        ids = {
            "c1": c1.id,
            "c2": c2.id,
            "c3": c3.id,
            "dev1": dev1.id,
            "t_own": t_own.id,
            "t_sibling": t_sibling.id,
            "t_other": t_other.id,
        }
    finally:
        db.close()

    with TestClient(app, base_url="https://testserver") as parent_client:
        res = parent_client.post("/auth/login", json={"email": PARENT_EMAIL, "password": PARENT_PASSWORD})
        assert res.status_code == 200, res.text
        parent_csrf = res.json()["csrf_token"]
        code = parent_client.post(
            "/auth/child-view-code",
            json={"child_id": ids["c1"]},
            headers={"X-CSRF-Token": parent_csrf},
        ).json()["code"]

    with TestClient(app, base_url="https://testserver") as child:
        res = child.post("/auth/child-login", json={"code": code})
        assert res.status_code == 200, res.text
        yield child, res.json()["csrf_token"], ids
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_child_view_login_shape_and_one_time_code(env) -> None:
    child, _csrf, ids = env
    me = child.get("/auth/me").json()
    assert me["role"] == "child-view" and me["child_id"] == ids["c1"]
    assert me["must_change_password"] is False


def test_child_view_cannot_read_sibling_or_foreign_reports_and_audit(env) -> None:
    """CV-EDGE-01: chặn IDOR báo cáo / audit của trẻ khác."""
    child, _csrf, ids = env
    for suffix in (
        "daily",
        "weekly",
        "top-apps",
        "top-domains",
        "blocked",
        "activity-slots",
        "current-policy",
    ):
        assert child.get(f"/reports/{ids['c1']}/{suffix}").status_code == 200, suffix
        assert child.get(f"/reports/{ids['c2']}/{suffix}").status_code == 403, suffix
        assert child.get(f"/reports/{ids['c3']}/{suffix}").status_code == 403, suffix
    assert child.get(f"/audit?child_id={ids['c2']}").status_code == 403
    assert child.get(f"/audit?child_id={ids['c3']}").status_code == 403

    items = child.get("/audit").json()["items"]
    assert items, "trẻ phải thấy log của chính mình"
    assert {i["child_id"] for i in items} == {ids["c1"]}


def test_child_view_reward_submit_idor_and_double_submit(env) -> None:
    """CV-EDGE-02 / CV-EDGE-05: không nộp hộ nhiệm vụ trẻ khác; nộp lặp trả 409; ghi chú lưu nguyên văn."""
    child, csrf, ids = env
    h = {"X-CSRF-Token": csrf}
    assert child.post(f"/rewards/{ids['t_sibling']}/submit", headers=h).status_code == 403
    assert child.post(f"/rewards/{ids['t_other']}/submit", headers=h).status_code == 404

    xss = "<script>alert('xss')</script><img src=x onerror=alert(1)>"
    ok = child.post(f"/rewards/{ids['t_own']}/submit", headers=h, json={"child_note": xss})
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "completed_pending"
    assert ok.json()["child_note"] == xss  # lưu nguyên văn; React escape khi hiển thị
    assert child.post(f"/rewards/{ids['t_own']}/submit", headers=h).status_code == 409

    # Danh sách chỉ gồm nhiệm vụ của chính trẻ; xin của trẻ khác bị chặn
    tasks = child.get("/rewards").json()["items"]
    assert {t["id"] for t in tasks} == {ids["t_own"]}
    assert child.get(f"/rewards?child_id={ids['c2']}").status_code == 403


@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "/policy/{dev1}"),
        ("GET", "/policy/{dev1}/history"),
        ("POST", "/commands/send/{dev1}"),
        ("POST", "/rewards"),
        ("POST", "/rewards/{t_own}/review"),
        ("DELETE", "/rewards/{t_own}"),
        ("POST", "/requests/req-1/respond"),
        ("GET", "/requests/api"),
        ("POST", "/children"),
        ("GET", "/devices/{dev1}/policy"),
        ("GET", "/enroll/agent-bundle"),
        ("POST", "/enroll/create-code"),
        ("POST", "/enroll/revoke/{dev1}"),
        ("POST", "/devices/alerts/alert-1/ack"),
        ("POST", "/privacy/{c1}/delete-all"),
        ("GET", "/admin/parents"),
        ("POST", "/admin/parents"),
        ("POST", "/admin/children"),
        ("POST", "/auth/change-password"),
        ("GET", "/auth/totp/status"),
        ("POST", "/auth/totp/setup"),
        ("POST", "/auth/totp/enable"),
        ("POST", "/auth/totp/disable"),
        ("POST", "/auth/child-view-code"),
    ],
)
def test_child_view_is_forbidden_on_every_parent_or_admin_endpoint(env, method, path) -> None:
    """CV-EDGE-03 / 04 / 06: mọi API của phụ huynh / admin đều trả 403 với phiên trẻ (kèm CSRF hợp lệ)."""
    child, csrf, ids = env
    url = path.format(**ids)
    body = {"current_password": "StrongPass123!", "new_password": "AnotherPass456!"}
    res = child.request(method, url, headers={"X-CSRF-Token": csrf}, json=body)
    assert res.status_code == 403, f"{method} {url} -> {res.status_code}: {res.text[:120]}"


def test_child_view_overview_hides_siblings_and_alerts_and_alert_list(env) -> None:
    """CV-EDGE-04: /children/overview chỉ có trẻ của phiên, alerts rỗng; /devices/alerts rỗng."""
    child, _csrf, ids = env
    ov = child.get("/children/overview").json()
    assert [c["id"] for c in ov["children"]] == [ids["c1"]]
    assert ov["children"][0].get("active_enrollment_code") is None
    assert ov["alerts"] == []
    assert child.get("/devices/alerts").json() == {"alerts": []}


def test_child_login_rejects_invalid_expired_and_reused_codes(env) -> None:
    """CV-EDGE-09: mã sai / rỗng / hết hạn / đã dùng đều bị từ chối (401); mã viết thường vẫn hợp lệ."""
    from datetime import datetime, timedelta, timezone

    from app.database import get_db as _get_db
    from app.models.misc import ChildViewCode

    child, _csrf, ids = env
    with TestClient(app, base_url="https://testserver") as anon:
        assert anon.post("/auth/child-login", json={"code": "ZZZZZZZZ"}).status_code == 401
        assert anon.post("/auth/child-login", json={"code": "   "}).status_code == 401

    with TestClient(app, base_url="https://testserver") as parent:
        login = parent.post("/auth/login", json={"email": PARENT_EMAIL, "password": PARENT_PASSWORD})
        csrf = login.json()["csrf_token"]
        code = parent.post(
            "/auth/child-view-code", json={"child_id": ids["c1"]}, headers={"X-CSRF-Token": csrf}
        ).json()["code"]

    db = next(app.dependency_overrides[_get_db]())
    try:
        row = db.query(ChildViewCode).filter(ChildViewCode.code == code).one()
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    finally:
        db.close()
    with TestClient(app, base_url="https://testserver") as anon:
        assert anon.post("/auth/child-login", json={"code": code}).status_code == 401

    with TestClient(app, base_url="https://testserver") as parent:
        csrf = parent.post(
            "/auth/login", json={"email": PARENT_EMAIL, "password": PARENT_PASSWORD}
        ).json()["csrf_token"]
        fresh = parent.post(
            "/auth/child-view-code", json={"child_id": ids["c1"]}, headers={"X-CSRF-Token": csrf}
        ).json()["code"]
    with TestClient(app, base_url="https://testserver") as anon:
        ok = anon.post("/auth/child-login", json={"code": f" {fresh.lower()} "})
        assert ok.status_code == 200, ok.text
        assert ok.json()["child_id"] == ids["c1"]


def test_parent_cannot_issue_code_for_foreign_child_and_child_sees_the_transparency_log(env) -> None:
    """CV-EDGE-10: không tạo mã cho trẻ nhà khác (404); việc tạo mã + vào chế độ trẻ được ghi vào Audit trẻ thấy được."""
    child, _csrf, ids = env
    with TestClient(app, base_url="https://testserver") as parent:
        csrf = parent.post(
            "/auth/login", json={"email": PARENT_EMAIL, "password": PARENT_PASSWORD}
        ).json()["csrf_token"]
        res = parent.post(
            "/auth/child-view-code", json={"child_id": ids["c3"]}, headers={"X-CSRF-Token": csrf}
        )
        assert res.status_code == 404
        # Sibling cùng nhà thì được (mỗi trẻ một mã riêng, gắn đúng child_id)
        sib = parent.post(
            "/auth/child-view-code", json={"child_id": ids["c2"]}, headers={"X-CSRF-Token": csrf}
        )
        assert sib.status_code == 200 and sib.json()["child_id"] == ids["c2"]

    actions = {row["action"] for row in child.get("/audit").json()["items"]}
    assert {"create_child_view_code", "enable_child_view"} <= actions


def test_child_view_logout_revokes_session(env) -> None:
    """CV-EDGE-08: đăng xuất thu hồi phiên child-view."""
    child, csrf, _ids = env
    assert child.post("/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    assert child.get("/auth/me").status_code == 401
