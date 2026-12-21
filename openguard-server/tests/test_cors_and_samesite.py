"""Kiểm thử cấu hình CORS và Cookie SameSite phục vụ tách Frontend lên Cloudflare Pages."""

from __future__ import annotations

import pytest
from fastapi import Response
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.routers import auth as auth_router
from app.routers.auth import SESSION_COOKIE_NAME


def test_settings_rejects_samesite_none_without_secure():
    with pytest.raises(ValueError, match="COOKIE_SECURE"):
        Settings(app_env="dev", cookie_secure=False, cookie_samesite="none")


def test_settings_accepts_samesite_none_with_secure():
    cfg = Settings(
        app_env="dev",
        cookie_secure=True,
        cookie_samesite="none",
        cors_origins="https://openguard-kids.pages.dev, https://api.example.com",
    )
    assert cfg.cookie_samesite == "none"
    assert cfg.cors_origin_list == [
        "https://openguard-kids.pages.dev",
        "https://api.example.com",
    ]


def test_cors_preflight_allows_configured_origin_and_blocks_unknown():
    origin = auth_router.settings.cors_origin_list[0]
    with TestClient(app, base_url="https://testserver") as client:
        ok_res = client.options(
            "/auth/login",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type, X-CSRF-Token",
            },
        )
        blocked_res = client.options(
            "/auth/login",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "POST",
            },
        )
    assert ok_res.status_code == 200
    assert ok_res.headers.get("access-control-allow-origin") == origin
    assert ok_res.headers.get("access-control-allow-credentials") == "true"
    assert "x-csrf-token" in (ok_res.headers.get("access-control-allow-headers") or "").lower()
    assert blocked_res.headers.get("access-control-allow-origin") is None


def test_set_and_delete_cookie_respects_samesite_none(monkeypatch):
    monkeypatch.setattr(auth_router.settings, "cookie_secure", True)
    monkeypatch.setattr(auth_router.settings, "cookie_samesite", "none")

    resp_set = Response()
    auth_router._set_session_cookie(resp_set, "tok_cross_origin")
    set_hdr = resp_set.headers.get("set-cookie", "").lower()
    assert "samesite=none" in set_hdr
    assert "secure" in set_hdr
    assert "httponly" in set_hdr

    resp_del = Response()
    resp_del.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=auth_router.settings.cookie_secure,
        samesite=auth_router.settings.cookie_samesite,
    )
    del_hdr = resp_del.headers.get("set-cookie", "").lower()
    assert "samesite=none" in del_hdr
    assert "secure" in del_hdr
