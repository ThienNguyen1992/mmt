"""Mọi mốc giờ Server trả ra phải kèm múi giờ để Web hiển thị đúng giờ máy (UTC+7).

Lỗi gốc: SQLite trả datetime không có tzinfo, ``isoformat()`` thiếu hậu tố múi giờ nên
JavaScript hiểu là giờ địa phương và Web hiển thị lệch 7 tiếng so với giờ thật.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.core.helpers import iso_utc

from tests.test_ogk027_policy_router import policy_env  # noqa: F401
from app.schemas.policy import PolicyContent


def test_iso_utc_adds_offset_to_naive_datetimes() -> None:
    assert iso_utc(datetime(2026, 12, 21, 2, 58, 0)) == "2026-12-21T02:58:00+00:00"
    assert iso_utc(datetime(2026, 12, 21, 2, 58, tzinfo=timezone.utc)) == "2026-12-21T02:58:00+00:00"
    assert iso_utc(None) is None


def test_policy_and_history_times_are_utc_aware(policy_env) -> None:  # noqa: F811
    client, _session_factory, ids = policy_env
    login = client.post(
        "/auth/login", json={"email": "pa027@example.com", "password": "StrongPass123!"}
    )
    csrf = {"X-CSRF-Token": login.json()["csrf_token"]}
    dev = ids["dev_a"]
    saved = client.post(
        f"/policy/{dev}",
        json={"content": PolicyContent(quota_weekday_min=60).model_dump()},
        headers=csrf,
    )
    assert saved.status_code == 200
    assert saved.json()["created_at"].endswith("+00:00")

    history = client.get(f"/policy/{dev}/history")
    assert history.status_code == 200
    items = history.json()["items"]
    assert items and all(i["created_at"].endswith("+00:00") for i in items)

    audit = client.get("/audit")
    assert audit.status_code == 200
    rows = audit.json() if isinstance(audit.json(), list) else audit.json().get("items", [])
    assert rows and all(r["created_at"].endswith("+00:00") for r in rows)
