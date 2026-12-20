"""Phân quyền admin: chỉ quản lý tài khoản, không chạm vào dữ liệu và thao tác của trẻ."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core import crypto
from app.core.rate_limit import limiter
from app.database import Base, get_db
from app.main import app
from app.schemas.policy import PolicyContent
from scripts.seed_demo_data import (
    DEMO_ADMIN_EMAIL,
    DEMO_ADMIN_PASSWORD,
    DEMO_PARENT_EMAIL,
    DEMO_PARENT_PASSWORD,
    seed_demo_data,
)


@pytest.fixture
def admin_rbac_env(tmp_path):
    db_file = tmp_path / "admin_rbac.db"
    engine = create_engine(
        f"sqlite:///{db_file}", connect_args={"check_same_thread": False}, future=True
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    priv_pem, _ = crypto.ensure_ed25519_keypair(
        str(tmp_path / "certs" / "priv.pem"),
        str(tmp_path / "certs" / "pub.pem"),
    )

    db = SessionLocal()
    try:
        summary = seed_demo_data(
            db,
            signer=lambda msg: crypto.sign_ed25519(msg.encode("utf-8"), priv_pem),
        )
    finally:
        db.close()

    def override_get_db():
        sess = SessionLocal()
        try:
            yield sess
        finally:
            sess.close()

    app.dependency_overrides[get_db] = override_get_db
    limiter.reset()
    try:
        yield summary
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _login(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


def test_admin_can_only_create_parent_and_child_and_cannot_run_parent_ops(admin_rbac_env):
    with TestClient(app, base_url="https://testserver") as admin_client:
        login_data = _login(admin_client, DEMO_ADMIN_EMAIL, DEMO_ADMIN_PASSWORD)
        assert login_data["role"] == "admin"
        csrf = login_data["csrf_token"]

        # Admin lists seeded parents
        list_res = admin_client.get("/admin/parents")
        assert list_res.status_code == 200
        emails = {p["email"] for p in list_res.json()["items"]}
        assert DEMO_PARENT_EMAIL in emails

        # Admin creates a new parent account
        create_parent_res = admin_client.post(
            "/admin/parents",
            headers={"X-CSRF-Token": csrf},
            json={"email": "new.parent@example.com", "password": "ParentPass123!"},
        )
        assert create_parent_res.status_code == 201, create_parent_res.text
        new_parent = create_parent_res.json()
        assert new_parent["role"] == "parent"

        # Admin creates a child assigned to the newly created parent
        create_child_res = admin_client.post(
            "/admin/children",
            headers={"X-CSRF-Token": csrf},
            json={
                "parent_id": new_parent["id"],
                "name": "Bé Bông",
                "age_group": "6-11",
            },
        )
        assert create_child_res.status_code == 201, create_child_res.text
        assert create_child_res.json()["parent_id"] == new_parent["id"]
        assert create_child_res.json()["name"] == "Bé Bông"

        # Thao tác của admin được ghi vào nhật ký của chính phụ huynh đó (NT5)
        # -> kiểm tra ở phần đăng nhập phụ huynh bên dưới

        # Admin is strictly blocked (403) from all parent operational endpoints
        assert admin_client.get("/children/overview").status_code == 403
        assert (
            admin_client.post(
                "/children",
                headers={"X-CSRF-Token": csrf},
                json={"name": "Nope", "age_group": "6-11"},
            ).status_code
            == 403
        )
        assert (
            admin_client.post(
                "/enroll/create-code",
                headers={"X-CSRF-Token": csrf},
                json={"child_id": "any", "parent_consent_confirmed": True},
            ).status_code
            == 403
        )
        assert admin_client.get("/enroll/agent-bundle").status_code == 403
        assert (
            admin_client.post(
                "/enroll/revoke/dev-1",
                headers={"X-CSRF-Token": csrf},
            ).status_code
            == 403
        )
        assert (
            admin_client.post(
                "/policy/dev-1",
                headers={"X-CSRF-Token": csrf},
                json={"content": PolicyContent().model_dump()},
            ).status_code
            == 403
        )
        assert admin_client.get("/devices/dev-1/policy").status_code == 403
        assert (
            admin_client.post(
                "/commands/send/dev-1",
                headers={"X-CSRF-Token": csrf},
                json={"type": "lock_now"},
            ).status_code
            == 403
        )
        assert admin_client.get("/requests/api").status_code == 403
        assert (
            admin_client.post(
                "/requests/req-1/respond",
                headers={"X-CSRF-Token": csrf},
                json={"action": "approve"},
            ).status_code
            == 403
        )
        assert (
            admin_client.post(
                "/privacy/child-1/delete-all",
                headers={"X-CSRF-Token": csrf},
            ).status_code
            == 403
        )
        assert admin_client.get("/audit").status_code == 403
        assert admin_client.get("/reports/child-1/daily").status_code == 403

    # Newly created parent logs in, sees child created by admin, creates code & downloads bundle
    with TestClient(app, base_url="https://testserver") as new_parent_client:
        p_login = _login(new_parent_client, "new.parent@example.com", "ParentPass123!")
        assert p_login["role"] == "parent"
        assert p_login["must_change_password"] is True
        p_csrf = p_login["csrf_token"]

        # Mật khẩu do admin đặt là mật khẩu tạm: bị chặn tới khi đổi mật khẩu
        assert new_parent_client.get("/children/overview").status_code == 403
        change = new_parent_client.post(
            "/auth/change-password",
            headers={"X-CSRF-Token": p_csrf},
            json={"current_password": "ParentPass123!", "new_password": "ParentPassMoi456!"},
        )
        assert change.status_code == 200, change.text

        ov = new_parent_client.get("/children/overview")
        assert ov.status_code == 200
        children = ov.json()["children"]
        assert len(children) == 1
        assert children[0]["name"] == "Bé Bông"

        code_res = new_parent_client.post(
            "/enroll/create-code",
            headers={"X-CSRF-Token": p_csrf},
            json={"child_id": children[0]["id"], "parent_consent_confirmed": True},
        )
        assert code_res.status_code == 200, code_res.text
        assert "code" in code_res.json()

        bundle_res = new_parent_client.get("/enroll/agent-bundle")
        assert bundle_res.status_code == 200

        audit = new_parent_client.get("/audit").json()
        actions = {row["action"] for row in audit["items"]}
        assert {"admin_create_parent", "admin_create_child"} <= actions

        # Parent cannot access /admin/* endpoints
        assert new_parent_client.get("/admin/parents").status_code == 403
        assert (
            new_parent_client.post(
                "/admin/parents",
                headers={"X-CSRF-Token": p_csrf},
                json={"email": "other@example.com", "password": "ParentPass123!"},
            ).status_code
            == 403
        )
        assert (
            new_parent_client.post(
                "/admin/children",
                headers={"X-CSRF-Token": p_csrf},
                json={"parent_id": p_login["parent_id"], "name": "X", "age_group": "6-11"},
            ).status_code
            == 403
        )


def test_seeded_demo_parent_can_create_child_and_enroll(admin_rbac_env):
    with TestClient(app, base_url="https://testserver") as parent_client:
        p_login = _login(parent_client, DEMO_PARENT_EMAIL, DEMO_PARENT_PASSWORD)
        assert p_login["role"] == "parent"
        p_csrf = p_login["csrf_token"]

        create_res = parent_client.post(
            "/children",
            headers={"X-CSRF-Token": p_csrf},
            json={"name": "Bé Bi", "age_group": "12-15"},
        )
        assert create_res.status_code == 201, create_res.text
        assert create_res.json()["name"] == "Bé Bi"


def test_admin_unlocks_parent_locked_by_bruteforce(admin_rbac_env):
    with TestClient(app, base_url="https://testserver") as c:
        for _ in range(5):
            c.post("/auth/login", json={"email": DEMO_PARENT_EMAIL, "password": "SaiMatKhau1!"})
        locked = c.post(
            "/auth/login", json={"email": DEMO_PARENT_EMAIL, "password": DEMO_PARENT_PASSWORD}
        )
        assert locked.status_code == 423

    with TestClient(app, base_url="https://testserver") as admin_client:
        csrf = _login(admin_client, DEMO_ADMIN_EMAIL, DEMO_ADMIN_PASSWORD)["csrf_token"]
        items = admin_client.get("/admin/parents").json()["items"]
        demo = next(p for p in items if p["email"] == DEMO_PARENT_EMAIL)
        assert demo["locked"] is True
        assert "password_hash" not in demo
        assert admin_client.post(f"/admin/parents/{demo['id']}/unlock").status_code == 403
        res = admin_client.post(
            f"/admin/parents/{demo['id']}/unlock", headers={"X-CSRF-Token": csrf}
        )
        assert res.status_code == 200, res.text

    limiter.reset()
    with TestClient(app, base_url="https://testserver") as c:
        _login(c, DEMO_PARENT_EMAIL, DEMO_PARENT_PASSWORD)


def test_admin_list_parents_pagination(admin_rbac_env):
    with TestClient(app, base_url="https://testserver") as admin_client:
        csrf = _login(admin_client, DEMO_ADMIN_EMAIL, DEMO_ADMIN_PASSWORD)["csrf_token"]
        for i in range(11):
            r = admin_client.post(
                "/admin/parents",
                headers={"X-CSRF-Token": csrf},
                json={"email": f"page.parent.{i}@example.com", "password": "ParentPass123!"},
            )
            assert r.status_code == 201, r.text

        p1 = admin_client.get("/admin/parents?page=1&page_size=10").json()
        assert (p1["page"], p1["pages"], p1["total"], len(p1["items"])) == (1, 2, 12, 10)

        p2 = admin_client.get("/admin/parents?page=2&page_size=10").json()
        assert (p2["page"], p2["pages"], p2["total"], len(p2["items"])) == (2, 2, 12, 2)


def test_admin_cannot_create_duplicate_child_name_for_same_parent(admin_rbac_env):
    with TestClient(app, base_url="https://testserver") as admin_client:
        csrf = _login(admin_client, DEMO_ADMIN_EMAIL, DEMO_ADMIN_PASSWORD)["csrf_token"]
        parents = admin_client.get("/admin/parents").json()["items"]
        parent_id = parents[0]["id"]

        r1 = admin_client.post(
            "/admin/children",
            headers={"X-CSRF-Token": csrf},
            json={"parent_id": parent_id, "name": "Bé Trân", "age_group": "12-15"},
        )
        assert r1.status_code == 201

        r2 = admin_client.post(
            "/admin/children",
            headers={"X-CSRF-Token": csrf},
            json={"parent_id": parent_id, "name": "  bé trân ", "age_group": "12-15"},
        )
        assert r2.status_code == 409
