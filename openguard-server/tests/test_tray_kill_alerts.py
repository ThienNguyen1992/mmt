"""Cảnh báo khi trẻ End task: Tray bị tắt (kèm giờ chạy lại) và Service bị tắt đột ngột."""

from __future__ import annotations

from tests.test_alert_dedup import _hb, _login
from tests.test_disconnect_alerts import alert_env  # noqa: F401 - fixture dùng chung


def _alerts(client):
    return client.get("/devices/alerts").json()["alerts"]


def test_tray_stopped_then_resumed_marks_same_card(alert_env) -> None:
    client, _TS, dev_id, tok = alert_env
    h = {"Authorization": f"Bearer {tok}"}
    _hb(client, dev_id, h, ["tray_stopped"])
    _login(client)
    (a,) = _alerts(client)
    assert a["alert_type"] == "tray_stopped" and a["reconnected_at"] is None
    assert "End task" in a["message"]

    _hb(client, dev_id, h)  # heartbeat thường không đánh dấu đã chạy lại
    assert _alerts(client)[0]["reconnected_at"] is None

    _hb(client, dev_id, h, ["tray_resumed"])
    (a,) = _alerts(client)
    assert a["reconnected_at"] is not None and a["occurrences"] == 1

    # Tắt lần nữa trước khi phụ huynh đọc → gộp vào thẻ cũ, chờ chạy lại
    _hb(client, dev_id, h, ["tray_stopped"])
    (a,) = _alerts(client)
    assert a["occurrences"] == 2 and a["reconnected_at"] is None


def test_tray_resumed_alone_creates_no_card(alert_env) -> None:
    client, _TS, dev_id, tok = alert_env
    _hb(client, dev_id, {"Authorization": f"Bearer {tok}"}, ["tray_resumed"])
    _login(client)
    assert _alerts(client) == []


def test_stopped_and_resumed_in_one_heartbeat(alert_env) -> None:
    client, _TS, dev_id, tok = alert_env
    _hb(client, dev_id, {"Authorization": f"Bearer {tok}"}, ["tray_stopped", "tray_resumed"])
    _login(client)
    (a,) = _alerts(client)
    assert a["reconnected_at"] is not None


def test_agent_unexpected_exit_alert(alert_env) -> None:
    client, _TS, dev_id, tok = alert_env
    _hb(client, dev_id, {"Authorization": f"Bearer {tok}"}, ["agent_unexpected_exit"])
    _login(client)
    (a,) = _alerts(client)
    assert a["alert_type"] == "agent_unexpected_exit" and "tắt đột ngột" in a["message"]
