"""Kiểm thử hồi quy cho các tối ưu hóa và sửa lỗi tầng Server."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.config import settings
from app.core import crypto
from app.core.security import hash_password
from app.core.ws_manager import MAX_PENDING_PER_DEVICE, ConnectionManager
from app.database import Base
from app.models.child import Child
from app.models.device import Device
from app.models.event import Event, EventType
from app.models.parent import Parent
from app.services import report_service


def test_ws_manager_caps_pending_queue_and_pops_atomically() -> None:
    mgr = ConnectionManager()

    async def _fill():
        for i in range(MAX_PENDING_PER_DEVICE + 15):
            await mgr.enqueue_or_send_command("dev-cap", {"type": "unlock", "seq": i})

    asyncio.run(_fill())
    popped = mgr.pop_pending_commands("dev-cap")
    assert len(popped) == MAX_PENDING_PER_DEVICE
    assert popped[0]["seq"] == 15
    assert popped[-1]["seq"] == MAX_PENDING_PER_DEVICE + 14
    assert mgr.pop_pending_commands("dev-cap") == []


def test_crypto_cache_reacts_to_settings_override(monkeypatch) -> None:
    import base64

    key1 = base64.b64encode(b"1" * 32).decode("ascii")
    key2 = base64.b64encode(b"2" * 32).decode("ascii")

    monkeypatch.setattr(settings, "aes_gcm_key_b64", key1)
    token = crypto.encrypt_aes_gcm("Bé An")
    assert crypto.decrypt_aes_gcm(token) == "Bé An"

    monkeypatch.setattr(settings, "aes_gcm_key_b64", key2)
    with pytest.raises(InvalidTag):
        crypto.decrypt_aes_gcm(token)


def test_report_service_combined_queries_match_individual_outputs() -> None:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    try:
        parent = Parent(email="parity@example.com", password_hash=hash_password("StrongPass123!"))
        db.add(parent)
        db.flush()
        child = Child(parent_id=parent.id, name="Bé Bình", age_group="6-11")
        db.add(child)
        db.flush()
        dev = Device(child_id=child.id, fingerprint="fp-parity", name="PC")
        db.add(dev)
        db.flush()

        now = datetime.now(timezone.utc)
        today_10 = datetime(now.year, now.month, now.day, 10, 0, tzinfo=timezone.utc)
        db.add_all(
            [
                Event(
                    idempotency_key="p1",
                    ts=today_10,
                    device_id=dev.id,
                    child_id=child.id,
                    type=EventType.app_stop,
                    subject="winword.exe",
                    duration_sec=600,
                ),
                Event(
                    idempotency_key="p2",
                    ts=today_10,
                    device_id=dev.id,
                    child_id=child.id,
                    type=EventType.domain_query,
                    subject="hocmai.vn",
                ),
                Event(
                    idempotency_key="p3",
                    ts=today_10,
                    device_id=dev.id,
                    child_id=child.id,
                    type=EventType.blocked_domain,
                    subject="tiktok.com",
                ),
                Event(
                    idempotency_key="p4",
                    ts=today_10,
                    device_id=dev.id,
                    child_id=child.id,
                    type=EventType.blocked_app,
                    subject="roblox.exe",
                ),
            ]
        )
        db.commit()

        combined_daily = report_service.get_daily_report(db, child.id, target_date=today_10.date())
        expected_daily = {
            **report_service.get_daily_summary(db, child.id, target_date=today_10.date()),
            "apps": report_service.get_daily_app_usage(db, child.id, target_date=today_10.date()),
            "hourly": report_service.get_daily_hourly_usage(
                db, child.id, target_date=today_10.date()
            ),
        }
        assert combined_daily == expected_daily

        combined_tx = report_service.get_transparency_report(db, child.id)
        expected_tx = {
            "daily_apps": report_service.get_daily_app_usage(db, child.id),
            "weekly_trend": report_service.get_weekly_trend(db, child.id),
            "top_apps": report_service.get_top_apps(db, child.id),
            "top_domains": report_service.get_top_domains(db, child.id),
            "blocked": {
                "domains": report_service.get_blocked_domains_summary(db, child.id),
                "apps": report_service.get_blocked_apps_summary(db, child.id),
            },
        }
        assert combined_tx == expected_tx
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_shared_utils_stay_in_sync_with_agent() -> None:
    """Bảo đảm các module dùng chung giữa Server và Agent không bị lệch bản sao."""
    server_shared = Path(__file__).resolve().parents[1] / "app" / "shared_utils"
    agent_shared = (
        Path(__file__).resolve().parents[2] / "openguard-agent" / "agent" / "shared_utils"
    )
    if not agent_shared.exists():
        pytest.skip("openguard-agent workspace not present beside openguard-server")

    for filename in (
        "app_names.py",
        "policy_history.py",
        "request_limits.py",
        "schedule_utils.py",
        "tracking_domains.py",
    ):
        server_text = (server_shared / filename).read_text(encoding="utf-8")
        agent_text = (
            (agent_shared / filename)
            .read_text(encoding="utf-8")
            .replace("from agent.shared_utils.", "from app.shared_utils.")
        )
        assert server_text == agent_text, (
            f"Shared module {filename} drifted between server and agent"
        )
