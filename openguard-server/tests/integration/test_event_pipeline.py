"""OGK-081 Integration Test: End-to-End Enroll -> Policy Ed25519 -> Event Batch -> Report."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

AGENT_DIR = Path(__file__).resolve().parents[3] / "openguard-agent"
if str(AGENT_DIR) not in sys.path:
    sys.path.append(str(AGENT_DIR))

from agent.core import config as agent_cfg  # noqa: E402
from agent.core import event_queue, local_store  # noqa: E402
from agent.core.policy_enforcer import PolicyEnforcer  # noqa: E402

from app.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.child import Child  # noqa: E402
from app.services import report_service  # noqa: E402


@pytest.fixture()
def pipeline_client(db_session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(agent_cfg, "DATA_DIR", str(tmp_path / "agent_data"))
    monkeypatch.setattr(agent_cfg, "CONFIG_PATH", str(tmp_path / "agent_data" / "config.json"))
    local_store.init_schema()

    def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    with TestClient(app, base_url="https://testserver") as client:
        yield client, db_session
    app.dependency_overrides.clear()


def test_e2e_enroll_ed25519_policy_idempotent_event_batch_and_report(pipeline_client) -> None:
    client, db = pipeline_client

    # 1. Parent created in DB & logs in
    from app.core.security import hash_password
    from app.models.parent import Parent

    p = Parent(
        email="e2e-081@example.com",
        password_hash=hash_password("StrongPassword123!"),
        role="parent",
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    parent_id = p.id

    login = client.post(
        "/auth/login",
        json={"email": "e2e-081@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    csrf_tok = login.json()["csrf_token"]

    # 2. Create AES-GCM encrypted Child & 8-char enrollment code
    child_res = client.post(
        "/children",
        json={"name": "Bé An E2E", "age_group": "6-11"},
        headers={"X-CSRF-Token": csrf_tok},
    )
    assert child_res.status_code == 201
    child = db.query(Child).filter(Child.parent_id == parent_id).first()
    assert child is not None
    assert child.name == "Bé An E2E"
    assert child.name_enc != "Bé An E2E"

    code_res = client.post(
        "/enroll/create-code",
        json={"child_id": child.id, "consent_confirmed": True},
        headers={"X-CSRF-Token": csrf_tok},
    )
    assert code_res.status_code == 200
    enroll_code = code_res.json()["code"]

    # 3. Device enrolls -> obtains device_id, access_token & Ed25519 public key
    dev_res = client.post(
        "/enroll/device",
        json={"code": enroll_code, "fingerprint": "hw-fp-e2e-081", "device_name": "PC-An"},
    )
    assert dev_res.status_code == 200
    dev_data = dev_res.json()
    device_id = dev_data["device_id"]
    device_jwt = dev_data["access_token"]
    pub_pem = dev_data["policy_public_key_pem"]

    # 4. Parent sets Policy -> Server signs Ed25519 -> Agent PolicyEnforcer verifies & caches
    pol_res = client.post(
        f"/policy/{device_id}",
        json={
            "content": {
                "quota_weekday_min": 60,
                "quota_weekend_min": 120,
                "weekly_schedule": "A" * 336,
                "app_rules": {"mode": "blacklist", "rules": [], "group_quotas_min": {}},
                "domain_rules": {
                    "blocked_categories": ["social_media", "inappropriate"],
                    "custom_blocked_domains": [],
                    "custom_allowed_domains": [],
                    "safesearch_enforce": True,
                    "age_preset": "6-11",
                },
            }
        },
        headers={"X-CSRF-Token": csrf_tok},
    )
    assert pol_res.status_code == 200

    pulled = client.get(
        f"/policy/{device_id}",
        headers={"Authorization": f"Bearer {device_jwt}"},
    )
    assert pulled.status_code == 200
    pol_payload = pulled.json()

    enforcer = PolicyEnforcer(device_id=device_id, public_key_pem=pub_pem)
    applied = enforcer.apply_new_policy(
        version=pol_payload["version"],
        content=pol_payload["content"],
        signature=pol_payload["bound_signature"],
        policy_id=pol_payload["policy_id"],
    )
    assert applied is True

    # Phát lại chính sách cũ (bản v0 giả định) hoặc đổi phiên bản đều phải bị agent từ chối
    assert not enforcer.apply_new_policy(
        version=pol_payload["version"] + 5,
        content=pol_payload["content"],
        signature=pol_payload["bound_signature"],
        policy_id=pol_payload["policy_id"],
    )
    assert json.loads(json.dumps(enforcer.get_content()))["quota_weekday_min"] == 60

    # 5. Agent enqueues events (600s word.exe + domain/block) & sends batch TWICE (idempotency!)
    event_queue.enqueue_event(
        event_type="app_stop",
        subject="winword.exe",
        duration_sec=600,
        policy_id=pol_payload["policy_id"],
        device_id=device_id,
        child_id=child.id,
    )
    event_queue.enqueue_event(
        event_type="blocked_app",
        subject="roblox.exe",
        duration_sec=0,
        policy_id=pol_payload["policy_id"],
        device_id=device_id,
        child_id=child.id,
    )
    event_queue.enqueue_event(
        event_type="blocked_domain",
        subject="tiktok.com",
        duration_sec=0,
        policy_id=pol_payload["policy_id"],
        device_id=device_id,
        child_id=child.id,
    )
    event_queue.enqueue_event(
        event_type="domain_query",
        subject="google.com",
        duration_sec=0,
        policy_id=pol_payload["policy_id"],
        device_id=device_id,
        child_id=child.id,
    )

    batch = event_queue.get_pending_batch(50)
    assert len(batch) == 4
    api_events = [
        {
            "idempotency_key": item["idempotency_key"],
            "ts": item["ts"],
            "device_id": item["device_id"],
            "child_id": item["child_id"],
            "type": item["type"],
            "subject": item["subject"],
            "duration_sec": item["duration_sec"],
            "policy_id": item["policy_id"],
        }
        for item in batch
    ]

    send_1 = client.post(
        "/events/batch",
        json={"events": api_events},
        headers={"Authorization": f"Bearer {device_jwt}"},
    )
    assert send_1.status_code == 200
    assert send_1.json() == {"inserted": 4, "skipped_duplicates": 0}

    # Replay same batch -> zero duplicates inserted!
    send_2 = client.post(
        "/events/batch",
        json={"events": api_events},
        headers={"Authorization": f"Bearer {device_jwt}"},
    )
    assert send_2.status_code == 200
    assert send_2.json() == {"inserted": 0, "skipped_duplicates": 4}

    # 6. Verify ReportService aggregates exact 10.0 minutes (600s), no double-counting
    daily_apps = report_service.get_daily_app_usage(db, child.id)
    assert daily_apps == [
        {
            "app": "winword.exe",
            "display_name": "Microsoft Word",
            "duration_sec": 600,
            "minutes": 10.0,
        }
    ]

    top_dom_res = client.get(f"/reports/{child.id}/top-domains")
    assert top_dom_res.status_code == 200
    assert top_dom_res.json()["items"] == [{"domain": "google.com", "count": 1}]
