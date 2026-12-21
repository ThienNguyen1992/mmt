"""Đếm thời gian trẻ dùng máy khi mất kết nối và gửi kèm heartbeat đầu tiên lúc có mạng lại."""

from __future__ import annotations

from unittest.mock import MagicMock

from agent.core import config as agent_config
from agent.core import sync_client
from agent.core.offline_tracker import OfflineTracker


def _env(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))
    agent_config.save_config(
        {"device_id": "dev-off", "child_id": "c", "access_token": "jwt", "refresh_token": "r", "enrolled": True}
    )


def test_usage_counted_only_while_offline_and_reset_on_success(tmp_path, monkeypatch) -> None:
    _env(tmp_path, monkeypatch)
    tr = OfflineTracker(failure_threshold=3)
    tr.add_offline_use(5)  # đang online → không đếm
    assert tr.get_offline_used_sec() == 0
    for _ in range(3):
        tr.record_failure()
    for _ in range(4):
        tr.add_offline_use(5)
    assert tr.get_offline_used_sec() == 20
    assert OfflineTracker().get_offline_used_sec() == 20  # lưu DB: khởi động lại không mất
    tr.record_success()
    assert tr.get_offline_used_sec() == 0 and not tr.is_offline()


def test_first_heartbeat_after_outage_carries_usage(tmp_path, monkeypatch) -> None:
    _env(tmp_path, monkeypatch)
    tr = OfflineTracker(failure_threshold=1)
    tr.record_failure()
    tr.add_offline_use(900)
    resp = MagicMock(status_code=200)
    resp.json.return_value = {"server_policy_version": 0, "pending_commands": []}
    session = MagicMock()
    session.post.return_value = resp
    w = sync_client.HeartbeatWorker(
        "https://127.0.0.1:8443",
        state_provider=lambda: {"policy_version": 0},
        interval_sec=60.0,
        session=session,
        offline_tracker=tr,
    )
    w.tick_once()
    body = session.post.call_args.kwargs["json"]
    assert body["offline_since_iso"] and body["offline_used_sec"] == 900
    w.tick_once()  # đã online: heartbeat thường không gửi lại
    body = session.post.call_args.kwargs["json"]
    assert body["offline_since_iso"] is None and "offline_used_sec" not in body
