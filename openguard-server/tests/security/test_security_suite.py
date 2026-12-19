"""OGK-084 Comprehensive F5 Security Suite: Argon2id, Lockout, RateLimit, CSRF, JWT, SQLi, IDOR."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.csrf import generate_csrf_token, validate_csrf_value
from app.core.security import generate_device_access_token, hash_password
from app.database import get_db
from app.main import app
from app.models.child import Child
from app.models.child_request import ChildRequest
from app.models.device import Device
from app.models.parent import Parent


@pytest.fixture()
def sec_client(db_session):
    def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    with TestClient(app, base_url="https://testserver") as c:
        yield c, db_session
    app.dependency_overrides.clear()


@pytest.mark.security
def test_argon2id_hash_and_lockout_and_rate_limit(sec_client) -> None:
    client, db = sec_client
    hashed = hash_password("SecurePass123!")
    assert hashed.startswith("$argon2id$")

    p = Parent(email="lock-084@example.com", password_hash=hashed, role="parent")
    db.add(p)
    db.commit()

    # 5 wrong passwords trigger HTTP 423 lockout on 6th attempt
    for _ in range(5):
        r = client.post(
            "/auth/login",
            json={"email": "lock-084@example.com", "password": "WrongPassword!"},
        )
        assert r.status_code == 401
    locked_res = client.post(
        "/auth/login",
        json={"email": "lock-084@example.com", "password": "SecurePass123!"},
    )
    assert locked_res.status_code == 423

    # Burst > 10/minute -> HTTP 429 rate limit
    codes = [
        client.post(
            "/auth/login", json={"email": "rate-084@example.com", "password": "x"}
        ).status_code
        for _ in range(6)
    ]
    assert 429 in codes


@pytest.mark.security
def test_csrf_validation_and_sqli_and_jwt_revocation(sec_client) -> None:
    client, db = sec_client
    tok = generate_csrf_token("sess-abc")
    assert validate_csrf_value(tok, "sess-abc") is True
    assert validate_csrf_value(tok, "sess-xyz") is False
    assert validate_csrf_value("tampered", "sess-abc") is False

    # SQL injection payload in login email
    sqli = client.post(
        "/auth/login",
        json={"email": "admin@example.com' OR '1'='1", "password": "x"},
    )
    assert sqli.status_code in (401, 422)

    p = Parent(
        email="jwt-084@example.com", password_hash=hash_password("SecurePass123!"), role="parent"
    )
    db.add(p)
    db.flush()
    c = Child(parent_id=p.id, name_enc="Be JWT", age_group="6-11")
    db.add(c)
    db.flush()
    d = Device(child_id=c.id, fingerprint_enc="fp-jwt", name="PC", is_active=True)
    db.add(d)
    db.commit()

    dev_jwt = generate_device_access_token(d.id)
    login = client.post(
        "/auth/login", json={"email": "jwt-084@example.com", "password": "SecurePass123!"}
    )
    csrf_tok = login.json()["csrf_token"]

    # Missing CSRF rejected with 403
    assert (
        client.post(
            "/enroll/create-code",
            json={"child_id": c.id, "consent_confirmed": True},
        ).status_code
        == 403
    )

    # Revoke device -> bearer JWT immediately fails (401) on policy pull
    rev = client.post(f"/enroll/revoke/{d.id}", headers={"X-CSRF-Token": csrf_tok})
    assert rev.status_code == 200
    assert (
        client.get(f"/policy/{d.id}", headers={"Authorization": f"Bearer {dev_jwt}"}).status_code
        == 401
    )


@pytest.mark.security
def test_idor_parent_isolation_and_3_role_rbac(sec_client) -> None:
    client, db = sec_client
    pa = Parent(email="pa-084@example.com", password_hash=hash_password("Pass123!"), role="parent")
    pb = Parent(email="pb-084@example.com", password_hash=hash_password("Pass123!"), role="parent")
    db.add_all([pa, pb])
    db.flush()

    ca1 = Child(parent_id=pa.id, name_enc="An A", age_group="6-11")
    ca2 = Child(parent_id=pa.id, name_enc="Binh A", age_group="6-11")
    cb = Child(parent_id=pb.id, name_enc="Chi B", age_group="6-11")
    db.add_all([ca1, ca2, cb])
    db.flush()

    da = Device(child_id=ca1.id, fingerprint_enc="fp-a", name="PC A")
    db_dev = Device(child_id=cb.id, fingerprint_enc="fp-b", name="PC B")
    db.add_all([da, db_dev])
    db.flush()

    req_b = ChildRequest(
        child_id=cb.id,
        device_id=db_dev.id,
        request_type="extra_time",
        subject="extra_time_15min",
        requested_minutes=15,
    )
    db.add(req_b)
    db.commit()

    # Login as Parent A -> attempt IDOR across Parent B's endpoints (all 404!)
    login_a = client.post(
        "/auth/login", json={"email": "pa-084@example.com", "password": "Pass123!"}
    )
    csrf_a = login_a.json()["csrf_token"]

    assert (
        client.post(
            "/enroll/create-code",
            json={"child_id": cb.id, "consent_confirmed": True},
            headers={"X-CSRF-Token": csrf_a},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/policy/{db_dev.id}",
            json={"content": {}},
            headers={"X-CSRF-Token": csrf_a},
        ).status_code
        == 404
    )
    assert client.get(f"/reports/{cb.id}/daily").status_code == 404
    assert client.get(f"/audit?child_id={cb.id}").status_code == 404
    assert (
        client.post(
            f"/requests/{req_b.id}/respond",
            json={"action": "approve"},
            headers={"X-CSRF-Token": csrf_a},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/privacy/{cb.id}/delete-all",
            json={},
            headers={"X-CSRF-Token": csrf_a},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/commands/send/{db_dev.id}",
            json={"type": "lock_now"},
            headers={"X-CSRF-Token": csrf_a},
        ).status_code
        == 404
    )

    # Non-parent session cannot write parent endpoints (403)
    from datetime import datetime, timedelta, timezone

    from app.core.csrf import generate_csrf_token
    from app.core.security import generate_session_token
    from app.models.misc import Session as SessionModel

    cv_tok = generate_session_token()
    db.add(
        SessionModel(
            parent_id=pa.id,
            child_id=ca1.id,
            role="child-view",
            session_token=cv_tok,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
    )
    db.commit()
    client.cookies.set("ogk_session", cv_tok)
    csrf_a = generate_csrf_token(cv_tok)
    assert client.post(
        f"/policy/{da.id}",
        json={"content": {}},
        headers={"X-CSRF-Token": csrf_a},
    ).status_code in (401, 403)
    assert client.post(
        "/children",
        json={"name": "Blocked Child", "age_group": "6-11"},
        headers={"X-CSRF-Token": csrf_a},
    ).status_code in (401, 403)
