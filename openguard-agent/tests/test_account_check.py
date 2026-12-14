"""Cảnh báo phụ huynh khi tài khoản Windows của trẻ thuộc nhóm Administrators."""

from __future__ import annotations

import sys
import time
from types import SimpleNamespace

import pytest

from agent.core import account_check
from agent.core.account_check import (
    ADMINISTRATORS_SID,
    FLAG_CHILD_ACCOUNT_IS_ADMIN,
    is_member_of_administrators,
)


def test_membership_is_decided_by_sid_not_group_name() -> None:
    standard = ["S-1-1-0", "S-1-5-32-545", "S-1-5-4"]
    assert is_member_of_administrators(standard) is False
    assert is_member_of_administrators(standard + [ADMINISTRATORS_SID]) is True


def test_api_failure_returns_none_instead_of_false_alarm(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom() -> list[str]:
        raise OSError("access denied")

    monkeypatch.setattr(account_check, "token_group_sids", boom)
    monkeypatch.setattr(sys, "platform", "win32")
    assert is_member_of_administrators() is None


@pytest.mark.skipif(sys.platform != "win32", reason="cần Windows")
def test_reads_real_token_groups() -> None:
    sids = account_check.token_group_sids()
    assert "S-1-1-0" in sids  # Everyone luôn có trong token
    assert is_member_of_administrators() in (True, False)


def test_runtime_reports_flag_only_with_fresh_tray_telemetry() -> None:
    from agent.service.agent_runtime import AgentRuntime

    rt = SimpleNamespace(_user_is_admin=None, _user_telemetry_at=None)
    rt.update = lambda **kw: AgentRuntime.update_tray_telemetry(rt, **kw)
    flags = lambda: AgentRuntime.get_security_flags(rt)  # noqa: E731

    assert flags() == []
    rt.update(idle_sec=0.0, fg_process=None, session_locked=False, user_is_admin=True)
    assert flags() == [FLAG_CHILD_ACCOUNT_IS_ADMIN]

    rt._user_telemetry_at = time.monotonic() - 120  # Tray im lặng (đã đăng xuất)
    assert flags() == []

    rt.update(idle_sec=0.0, fg_process=None, session_locked=False, user_is_admin=False)
    assert flags() == []
    rt.update(idle_sec=0.0, fg_process=None, session_locked=False, user_is_admin="yes")
    assert rt._user_is_admin is None  # dữ liệu sai kiểu bị bỏ qua


def test_tray_sends_admin_flag_in_heartbeat() -> None:
    from agent.tray.tray_app import TrayTelemetryBridge

    sent: dict = {}

    class _Resp:
        status_code = 200

        def json(self) -> dict:
            return {"ok": True, "should_lock": False}

    class _Session:
        def post(self, url, headers, json, timeout):
            sent.update(json)
            return _Resp()

    bridge = TrayTelemetryBridge(
        token_provider=lambda: "tok",
        session=_Session(),
        idle_fn=lambda: 1.0,
        fg_fn=lambda: "notepad.exe",
        session_lock_fn=lambda: False,
        admin_fn=lambda: True,
    )
    bridge.send_heartbeat_once()
    assert sent["user_is_admin"] is True


def test_heartbeat_payload_carries_security_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    from agent.core import sync_client

    captured: dict = {}

    class _Resp:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return {"server_policy_version": 0}

    def fake_call(method, url, base, **kw):
        captured.update(kw["json"])
        return _Resp()

    monkeypatch.setattr(sync_client, "load_config", lambda: {"device_id": "dev-1"})
    monkeypatch.setattr(sync_client, "call_with_auto_refresh", fake_call)
    sync_client.send_heartbeat("https://x", 1, 0, security_flags=[FLAG_CHILD_ACCOUNT_IS_ADMIN])
    assert captured["security_flags"] == [FLAG_CHILD_ACCOUNT_IS_ADMIN]

    captured.clear()
    sync_client.send_heartbeat("https://x", 1, 0)
    assert "security_flags" not in captured
