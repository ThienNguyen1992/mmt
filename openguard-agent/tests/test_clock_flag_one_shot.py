"""Cờ "chỉnh đồng hồ" chỉ gửi lên Server một lần cho mỗi sự cố, cờ admin thì giữ nguyên."""

from __future__ import annotations

from unittest.mock import MagicMock

from agent.core import config as agent_config
from agent.core import sync_client
from agent.service.agent_runtime import AgentRuntime


class _Rt:
    _user_telemetry_at = None
    _user_is_admin = None
    _clock_tamper_detected = False
    clear_sent_security_flags = AgentRuntime.clear_sent_security_flags
    get_security_flags = AgentRuntime.get_security_flags
    mark_clock_tamper = AgentRuntime.mark_clock_tamper


def _worker(tmp_path, monkeypatch, rt, post_side_effect=None):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))
    agent_config.save_config(
        {"device_id": "dev-clk", "child_id": "c", "access_token": "jwt", "refresh_token": "r", "enrolled": True}
    )
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"server_policy_version": 0, "pending_commands": []}
    session = MagicMock()
    session.post.return_value = resp
    if post_side_effect is not None:
        session.post.side_effect = post_side_effect
    w = sync_client.HeartbeatWorker(
        "https://127.0.0.1:8443",
        state_provider=lambda: {"policy_version": 0, "security_flags": rt.get_security_flags()},
        interval_sec=60.0,
        session=session,
        on_security_flags_sent=rt.clear_sent_security_flags,
    )
    return w, session


def _sent_flags(session):
    return session.post.call_args.kwargs["json"].get("security_flags")


def test_clock_flag_sent_once_then_cleared(tmp_path, monkeypatch) -> None:
    rt = _Rt()
    rt.mark_clock_tamper()
    w, session = _worker(tmp_path, monkeypatch, rt)
    w.tick_once()
    assert _sent_flags(session) == ["clock_tamper_detected"]
    w.tick_once()
    assert not _sent_flags(session)
    rt.mark_clock_tamper()  # sự cố mới → gửi lại
    w.tick_once()
    assert _sent_flags(session) == ["clock_tamper_detected"]


def test_clock_flag_kept_when_heartbeat_fails(tmp_path, monkeypatch) -> None:
    rt = _Rt()
    rt.mark_clock_tamper()
    w, _session = _worker(tmp_path, monkeypatch, rt, post_side_effect=RuntimeError("down"))
    assert w.tick_once() is None
    assert rt.get_security_flags() == ["clock_tamper_detected"]


def test_admin_flag_is_not_cleared() -> None:
    import time

    rt = _Rt()
    rt._user_telemetry_at = time.monotonic()
    rt._user_is_admin = True
    rt.clear_sent_security_flags(["child_account_is_admin"])
    assert rt.get_security_flags() == ["child_account_is_admin"]
