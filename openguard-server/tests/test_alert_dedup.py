"""Cảnh báo không lặp: gộp ngắt kết nối, ghi lúc kết nối lại, admin không báo lại 24 giờ sau khi đọc."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models.device_alert import DeviceAlert
from tests.test_disconnect_alerts import alert_env  # noqa: F401 - fixture dùng chung


def _hb(client, dev_id, headers, flags=None):
    body = {"policy_version": 0, "quota_used_min": 0}
    if flags:
        body["security_flags"] = flags
    assert client.post(f"/policy/heartbeat/{dev_id}", json=body, headers=headers).status_code == 200


def _login(client):
    res = client.post("/auth/login", json={"email": "p1-alert@example.com", "password": "StrongPass123!"})
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def _age_alerts(TS, seconds):
    db = TS()
    try:
        for a in db.query(DeviceAlert).all():
            a.created_at = a.created_at - timedelta(seconds=seconds)
            if a.last_occurred_at:
                a.last_occurred_at = a.last_occurred_at - timedelta(seconds=seconds)
        db.commit()
    finally:
        db.close()


def test_repeated_service_stop_merges_into_one_card_with_reconnect(alert_env) -> None:
    client, TS, dev_id, tok = alert_env
    h = {"Authorization": f"Bearer {tok}"}
    for _ in range(3):
        assert client.post(f"/policy/disconnect/{dev_id}", json={"reason": "service_manager_stop"}, headers=h).status_code == 200

    _login(client)
    alerts = client.get("/devices/alerts").json()["alerts"]
    assert len(alerts) == 1
    a = alerts[0]
    assert a["occurrences"] == 3 and a["reconnected_at"] is None
    assert "Windows Service Manager" in a["message"] and "Device" not in a["message"]

    _hb(client, dev_id, h)  # heartbeat sát ngay sau lúc tắt → chưa tính là kết nối lại
    assert client.get("/devices/alerts").json()["alerts"][0]["reconnected_at"] is None

    _age_alerts(TS, 30)
    _hb(client, dev_id, h)
    assert client.get("/devices/alerts").json()["alerts"][0]["reconnected_at"] is not None

    # Tắt lần nữa → vẫn một thẻ, số lần 4, chờ kết nối lại
    client.post(f"/policy/disconnect/{dev_id}", json={"reason": "service_manager_stop"}, headers=h)
    a = client.get("/devices/alerts").json()["alerts"][0]
    assert a["occurrences"] == 4 and a["reconnected_at"] is None


def test_after_ack_new_stop_creates_new_card(alert_env) -> None:
    client, _TS, dev_id, tok = alert_env
    h = {"Authorization": f"Bearer {tok}"}
    client.post(f"/policy/disconnect/{dev_id}", json={"reason": "service_manager_stop"}, headers=h)
    ch = _login(client)
    aid = client.get("/devices/alerts").json()["alerts"][0]["id"]
    assert client.post(f"/devices/alerts/{aid}/ack", headers=ch).status_code == 200
    client.post(f"/policy/disconnect/{dev_id}", json={"reason": "service_manager_stop"}, headers=h)
    alerts = client.get("/devices/alerts").json()["alerts"]
    assert len(alerts) == 1 and alerts[0]["id"] != aid and alerts[0]["occurrences"] == 1


def test_admin_alert_not_raised_again_for_24h_after_ack(alert_env) -> None:
    client, TS, dev_id, tok = alert_env
    h = {"Authorization": f"Bearer {tok}"}
    _hb(client, dev_id, h, ["child_account_is_admin"])
    _hb(client, dev_id, h, ["child_account_is_admin"])
    ch = _login(client)
    alerts = client.get("/devices/alerts").json()["alerts"]
    assert len(alerts) == 1 and alerts[0]["occurrences"] == 1
    client.post(f"/devices/alerts/{alerts[0]['id']}/ack", headers=ch)

    _hb(client, dev_id, h, ["child_account_is_admin"])
    assert client.get("/devices/alerts").json()["alerts"] == []  # trong 24 giờ: im lặng

    db = TS()
    try:
        row = db.query(DeviceAlert).one()
        row.acknowledged_at = datetime.now(timezone.utc) - timedelta(hours=25)
        db.commit()
    finally:
        db.close()
    _hb(client, dev_id, h, ["child_account_is_admin"])
    assert len(client.get("/devices/alerts").json()["alerts"]) == 1


def test_clock_tamper_repeats_merge_and_new_after_ack(alert_env) -> None:
    client, _TS, dev_id, tok = alert_env
    h = {"Authorization": f"Bearer {tok}"}
    _hb(client, dev_id, h, ["clock_tamper_detected"])
    _hb(client, dev_id, h, ["clock_tamper_detected"])
    ch = _login(client)
    alerts = client.get("/devices/alerts").json()["alerts"]
    assert len(alerts) == 1 and alerts[0]["occurrences"] == 2
    client.post(f"/devices/alerts/{alerts[0]['id']}/ack", headers=ch)
    _hb(client, dev_id, h)  # Agent không còn gửi cờ → không có thẻ mới
    assert client.get("/devices/alerts").json()["alerts"] == []
    _hb(client, dev_id, h, ["clock_tamper_detected"])  # sự cố mới → báo lại
    assert len(client.get("/devices/alerts").json()["alerts"]) == 1
