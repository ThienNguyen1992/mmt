"""Phụ huynh do admin tạo (mật khẩu tạm) bắt buộc đổi mật khẩu ở lần đăng nhập đầu tiên."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.database import SessionLocal  # noqa: F401  (đảm bảo import app trước khi dùng fixture)
from app.main import app
from tests.test_admin_rbac import (  # noqa: F401
    DEMO_ADMIN_EMAIL,
    DEMO_ADMIN_PASSWORD,
    DEMO_PARENT_EMAIL,
    DEMO_PARENT_PASSWORD,
    _login,
    admin_rbac_env,
)

TEMP_PASSWORD = "MatKhauTam123!"
NEW_PASSWORD = "MatKhauMoi456!"


def _admin_creates_parent(email: str) -> None:
    with TestClient(app, base_url="https://testserver") as admin_client:
        csrf = _login(admin_client, DEMO_ADMIN_EMAIL, DEMO_ADMIN_PASSWORD)["csrf_token"]
        res = admin_client.post(
            "/admin/parents",
            headers={"X-CSRF-Token": csrf},
            json={"email": email, "password": TEMP_PASSWORD},
        )
        assert res.status_code == 201, res.text
        listed = admin_client.get("/admin/parents?page_size=50").json()["items"]
        row = next(p for p in listed if p["email"] == email)
        assert row["must_change_password"] is True


def test_first_login_is_blocked_until_password_changed(admin_rbac_env):
    _admin_creates_parent("first.login@example.com")

    with TestClient(app, base_url="https://testserver") as c:
        login = _login(c, "first.login@example.com", TEMP_PASSWORD)
        csrf = login["csrf_token"]
        assert login["must_change_password"] is True

        me = c.get("/auth/me").json()
        assert me["must_change_password"] is True

        blocked = c.get("/children/overview")
        assert blocked.status_code == 403
        assert blocked.headers.get("X-Password-Change-Required") == "1"
        assert c.get("/audit").status_code == 403
        assert c.get("/auth/totp/status").status_code == 403

        # Mật khẩu hiện tại sai -> 401; mật khẩu mới trùng mật khẩu cũ -> 422; quá ngắn -> 422
        headers = {"X-CSRF-Token": csrf}
        wrong = c.post(
            "/auth/change-password",
            headers=headers,
            json={"current_password": "SaiMatKhau123!", "new_password": NEW_PASSWORD},
        )
        assert wrong.status_code == 401
        same = c.post(
            "/auth/change-password",
            headers=headers,
            json={"current_password": TEMP_PASSWORD, "new_password": TEMP_PASSWORD},
        )
        assert same.status_code == 422
        short = c.post(
            "/auth/change-password",
            headers=headers,
            json={"current_password": TEMP_PASSWORD, "new_password": "ngan"},
        )
        assert short.status_code == 422
        assert c.get("/children/overview").status_code == 403

        ok = c.post(
            "/auth/change-password",
            headers=headers,
            json={"current_password": TEMP_PASSWORD, "new_password": NEW_PASSWORD},
        )
        assert ok.status_code == 200, ok.text
        assert c.get("/auth/me").json()["must_change_password"] is False
        assert c.get("/children/overview").status_code == 200
        actions = {row["action"] for row in c.get("/audit").json()["items"]}
        assert "change_password" in actions

    # Mật khẩu tạm không còn dùng được; mật khẩu mới đăng nhập bình thường, không bị ép đổi nữa
    with TestClient(app, base_url="https://testserver") as c:
        bad = c.post(
            "/auth/login", json={"email": "first.login@example.com", "password": TEMP_PASSWORD}
        )
        assert bad.status_code == 401
        login = _login(c, "first.login@example.com", NEW_PASSWORD)
        assert login["must_change_password"] is False
        assert c.get("/children/overview").status_code == 200


def test_change_password_revokes_other_sessions(admin_rbac_env):
    _admin_creates_parent("two.devices@example.com")

    with TestClient(app, base_url="https://testserver") as other, TestClient(
        app, base_url="https://testserver"
    ) as c:
        _login(other, "two.devices@example.com", TEMP_PASSWORD)
        csrf = _login(c, "two.devices@example.com", TEMP_PASSWORD)["csrf_token"]
        res = c.post(
            "/auth/change-password",
            headers={"X-CSRF-Token": csrf},
            json={"current_password": TEMP_PASSWORD, "new_password": NEW_PASSWORD},
        )
        assert res.status_code == 200, res.text
        assert other.get("/auth/me").status_code == 401
        assert c.get("/auth/me").status_code == 200


def test_seeded_parent_is_not_forced_and_change_requires_csrf(admin_rbac_env):
    with TestClient(app, base_url="https://testserver") as c:
        login = _login(c, DEMO_PARENT_EMAIL, DEMO_PARENT_PASSWORD)
        assert login["must_change_password"] is False
        assert c.get("/children/overview").status_code == 200
        no_csrf = c.post(
            "/auth/change-password",
            json={"current_password": DEMO_PARENT_PASSWORD, "new_password": NEW_PASSWORD},
        )
        assert no_csrf.status_code == 403
