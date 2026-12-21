"""End task Tray/Service: watchdog báo phụ huynh, bật lại quản lý; Service báo lần chạy trước bị kill."""

from __future__ import annotations

import json

from agent.core import config as agent_config
from agent.core.tray_watchdog import TrayWatchdog
from agent.service import windows_service
from agent.service.agent_runtime import AgentRuntime


class _Rt:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def stop_enforcement_only(self) -> None:
        self.calls.append("stop")

    def resume_enforcement(self) -> None:
        self.calls.append("resume")

    def on_tray_lost(self) -> None:
        self.calls.append("lost")

    def on_tray_resumed(self) -> None:
        self.calls.append("resumed")


def _wd(rt, clock, hb, session=lambda: True):
    return TrayWatchdog(
        runtime=rt,
        grace_period_sec=30.0,
        timeout_sec=30.0,
        time_fn=lambda: clock[0],
        heartbeat_ts_fn=lambda: hb[0],
        user_session_fn=session,
    )


def test_kill_tray_while_logged_in_alerts_and_resume_restores() -> None:
    rt, clock, hb = _Rt(), [1000.0], [0.0]
    wd = _wd(rt, clock, hb)
    clock[0], hb[0] = 1040.0, 1035.0
    assert wd.check_once() is False
    clock[0] = 1070.0  # Tray bị End task, mất tín hiệu 35s
    assert wd.check_once() is True
    assert wd.check_once() is True  # không lặp
    assert rt.calls == ["stop", "lost"]
    hb[0] = clock[0] = 1100.0  # Tray chạy lại
    assert wd.check_once() is False
    assert rt.calls == ["stop", "lost", "resume", "resumed"]


def test_no_alert_when_nobody_logged_in() -> None:
    rt, clock, hb = _Rt(), [1000.0], [0.0]
    wd = _wd(rt, clock, hb, session=lambda: False)
    clock[0], hb[0] = 1040.0, 1035.0
    wd.check_once()
    clock[0] = 1070.0  # đăng xuất → Tray tắt theo
    wd.check_once()
    assert rt.calls == ["stop"]
    hb[0] = clock[0] = 1200.0  # đăng nhập lại
    wd.check_once()
    assert rt.calls == ["stop", "resume"]


def test_no_alert_before_tray_ever_started() -> None:
    rt, clock, hb = _Rt(), [1000.0], [0.0]
    wd = _wd(rt, clock, hb)
    clock[0] = 1040.0  # màn hình đăng nhập, Tray chưa từng chạy
    wd.check_once()
    assert rt.calls == ["stop"]


class _FlagRt:
    _user_telemetry_at = None
    _user_is_admin = None
    get_security_flags = AgentRuntime.get_security_flags
    clear_sent_security_flags = AgentRuntime.clear_sent_security_flags
    on_tray_lost = AgentRuntime.on_tray_lost
    on_tray_resumed = AgentRuntime.on_tray_resumed
    mark_unexpected_exit = AgentRuntime.mark_unexpected_exit


def test_runtime_flags_are_one_shot_and_ordered() -> None:
    rt = _FlagRt()
    rt.on_tray_lost()
    rt.on_tray_resumed()
    rt.mark_unexpected_exit()
    flags = rt.get_security_flags()
    assert flags.index("tray_stopped") < flags.index("tray_resumed")
    assert "agent_unexpected_exit" in flags
    rt.clear_sent_security_flags(flags)
    assert rt.get_security_flags() == []


def _state_file(tmp_path, monkeypatch, state):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))
    if state is not None:
        (tmp_path / "service_recovery_state.json").write_text(json.dumps(state), encoding="utf-8")


def test_service_start_after_kill_is_unclean(tmp_path, monkeypatch) -> None:
    _state_file(tmp_path, monkeypatch, {"running": True, "unclean_restarts": 0, "last_ts": 1000.0})
    assert windows_service._record_service_start(now=1010.0) is True
    assert windows_service._last_start_unclean is True


def test_service_start_after_clean_stop_or_shutdown(tmp_path, monkeypatch) -> None:
    _state_file(tmp_path, monkeypatch, None)
    windows_service._mark_service_clean_stop()  # SvcStop / SvcShutdown ghi trạng thái này
    assert windows_service._record_service_start(now=2000.0) is True
    assert windows_service._last_start_unclean is False


def test_service_accepts_shutdown_control() -> None:
    assert hasattr(windows_service.OGKAgentService, "SvcShutdown")
