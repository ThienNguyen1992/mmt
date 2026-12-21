"""Mất kết nối mà trẻ vẫn dùng máy: chỉ báo khi có mạng lại và dùng từ 10 phút trở lên."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.test_alert_dedup import _login
from tests.test_disconnect_alerts import alert_env  # noqa: F401 - fixture dùng chung


def _hb(client, dev_id, tok, since=None, used=None):
    body = {"policy_version": 0, "quota_used_min": 0}
    if since is not None:
        body["offline_since_iso"] = since
    if used is not None:
        body["offline_used_sec"] = used
    res = client.post(f"/policy/heartbeat/{dev_id}", json=body, headers={"Authorization": f"Bearer {tok}"})
    assert res.status_code == 200


def _ago(minutes):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()


def test_offline_with_usage_creates_card_with_detail(alert_env) -> None:
    client, _TS, dev_id, tok = alert_env
    _hb(client, dev_id, tok, since=_ago(45), used=25 * 60)
    _login(client)
    (a,) = client.get("/devices/alerts").json()["alerts"]
    assert a["alert_type"] == "offline_while_using"
    assert a["detail"]["used_sec"] == 25 * 60 and a["detail"]["offline_since"]
    assert "25 phút" in a["message"]

    _hb(client, dev_id, tok, since=_ago(30), used=15 * 60)  # lần nữa → gộp
    (a,) = client.get("/devices/alerts").json()["alerts"]
    assert a["occurrences"] == 2 and a["detail"]["used_sec"] == 15 * 60


def test_offline_without_real_usage_is_silent(alert_env) -> None:
    client, _TS, dev_id, tok = alert_env
    _hb(client, dev_id, tok, since=_ago(600), used=0)  # tắt máy qua đêm
    _hb(client, dev_id, tok, since=_ago(20), used=5 * 60)  # dùng 5 phút: dưới ngưỡng
    _hb(client, dev_id, tok)  # heartbeat thường
    _login(client)
    assert client.get("/devices/alerts").json()["alerts"] == []


def test_used_time_capped_by_offline_duration(alert_env) -> None:
    client, _TS, dev_id, tok = alert_env
    _hb(client, dev_id, tok, since=_ago(5), used=3 * 3600)  # số liệu ảo: 3 giờ trong 5 phút
    _hb(client, dev_id, tok, since="không-phải-ngày", used=3600)
    _login(client)
    assert client.get("/devices/alerts").json()["alerts"] == []
