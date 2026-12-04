"""Tests for OGK-086: Server Dockerfile (non-root + TLS 8443), compose, systemd."""

from __future__ import annotations

from pathlib import Path

DEPLOY_DIR = Path(__file__).resolve().parents[1] / "deploy"


def test_server_dockerfile_non_root_and_tls_port_8443() -> None:
    df = (DEPLOY_DIR / "Dockerfile").read_text(encoding="utf-8")
    assert "USER openguard" in df
    assert "EXPOSE 8443" in df
    assert "--ssl-certfile" in df
    assert "--ssl-keyfile" in df
    assert "uvicorn" in df


def test_compose_and_systemd_persist_sqlite_and_mount_certs() -> None:
    compose = (DEPLOY_DIR / "docker-compose.yml").read_text(encoding="utf-8")
    assert "8443:8443" in compose
    assert "/app/certs" in compose
    assert "/app/data" in compose
    assert "OGK_COOKIE_SECURE=true" in compose

    unit = (DEPLOY_DIR / "openguard-server.service").read_text(encoding="utf-8")
    assert "User=openguard" in unit
    assert "--port 8443" in unit
    assert "--ssl-certfile" in unit
