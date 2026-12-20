"""Tests for OGK-079: TrayWatchdog, Tray UI menu safety, LockWorkStation & NT4 poller."""

from __future__ import annotations

import logging

import pytest

from agent.core.tray_watchdog import TrayWatchdog
from agent.tray.notification_poller import NotificationPoller
from agent.tray.tray_app import (
    STARTUP_NOTIFY_MESSAGE,
    TrayTelemetryBridge,
    build_tray_icon_image,
    get_tray_menu_labels,
)


class _DummyRuntime:
    def __init__(self) -> None:
        self.stop_calls = 0

    def stop_enforcement_only(self) -> None:
        self.stop_calls += 1


def test_tray_watchdog_halts_enforcement_after_grace_and_timeout(
    caplog: pytest.LogCaptureFixture,
) -> None:
    now = 1000.0
    last_hb = 0.0
    rt = _DummyRuntime()
    watchdog = TrayWatchdog(
        runtime=rt,
        grace_period_sec=30.0,
        timeout_sec=30.0,
        time_fn=lambda: now,
        heartbeat_ts_fn=lambda: last_hb,
    )

    # Inside 30s startup grace period -> must NOT halt enforcement
    now = 1020.0
    assert watchdog.check_once() is False
    assert rt.stop_calls == 0

    # Tray sends healthy heartbeat at t=1025
    last_hb = 1025.0
    now = 1040.0
    assert watchdog.check_once() is False
    assert rt.stop_calls == 0

    # Tray gets killed and misses heartbeats for >30s (t=1056 -> 31s since 1025)
    now = 1056.0
    with caplog.at_level(logging.CRITICAL):
        triggered = watchdog.check_once()
    assert triggered is True
    assert rt.stop_calls == 1
    assert any("NT1/F5" in rec.message for rec in caplog.records)

    # Repeated ticks while still dead don't re-spam stop_enforcement_only()
    now = 1065.0
    assert watchdog.check_once() is True
    assert rt.stop_calls == 1


def test_tray_menu_has_no_quit_button_and_valid_icon() -> None:
    labels = get_tray_menu_labels()
    assert labels[0] == "Hôm nay em đã dùng gì?"  # tên màn hình theo đề bài
    assert "Xin thêm 15 phút" in labels
    assert "Báo trang bị chặn nhầm" in labels
    assert "Kiểm tra kết nối mạng" in labels
    for forbidden in ("Thoát", "Exit", "Quit", "Tắt"):
        assert all(forbidden.lower() not in lbl.lower() for lbl in labels)

    assert "đang bảo vệ" in STARTUP_NOTIFY_MESSAGE
    img = build_tray_icon_image()
    assert img.size == (64, 64)


def test_tray_telemetry_bridge_triggers_user_session_lock() -> None:
    locked = []

    class _FakeResp:
        status_code = 200

        def json(self):
            return {"ok": True, "should_lock": True, "lock_reason": "quota_exceeded"}

    class _FakeSess:
        def post(self, url, headers=None, json=None, timeout=3.0):
            assert headers == {"X-IPC-Token": "tok-123"}
            assert json["idle_sec"] == 12.0
            assert json["foreground_process"] == "winword.exe"
            return _FakeResp()

    bridge = TrayTelemetryBridge(
        token_provider=lambda: "tok-123",
        session=_FakeSess(),  # type: ignore[arg-type]
        lock_fn=lambda: locked.append(True) or True,
        idle_fn=lambda: 12.0,
        fg_fn=lambda: "winword.exe",
    )
    res = bridge.send_heartbeat_once()
    assert res and res["should_lock"] is True
    assert locked == [True]


def test_notification_poller_formats_nt4_parent_rule_popup() -> None:
    received: list[tuple[str, str]] = []

    class _FakeResp:
        status_code = 200

        def json(self):
            return {
                "ok": True,
                "notifications": [
                    {
                        "type": "blocked_app",
                        "app_name": "roblox.exe",
                        "reason": "Ứng dụng bị hạn chế",
                        "rule_owner": "Phụ huynh",
                    }
                ],
            }

    class _FakeSess:
        def get(self, url, headers=None, timeout=3.0):
            assert headers == {"X-IPC-Token": "tok-xyz"}
            return _FakeResp()

    poller = NotificationPoller(
        ipc_base_url="http://127.0.0.1:17321",
        token_provider=lambda: "tok-xyz",
        on_notification=lambda _n, title, body: received.append((title, body)),
        session=_FakeSess(),  # type: ignore[arg-type]
    )
    items = poller.poll_once()
    assert len(items) == 1
    assert "Roblox" in received[0][0]
    assert "bố mẹ" in received[0][1].lower()


def test_tray_visual_states_icons_and_diagnostics_formatting() -> None:
    from agent.tray.popup_ui import format_diagnostics_summary
    from agent.tray.tray_app import derive_tray_visual_state

    for state in ("healthy", "warning", "offline", "locked"):
        assert build_tray_icon_image(state=state).size == (64, 64)

    assert derive_tray_visual_state(None)[0] == "offline"
    assert derive_tray_visual_state({"is_locked": True})[0] == "locked"
    assert derive_tray_visual_state({"online": False, "quota_remaining_min": 40})[0] == "offline"
    assert derive_tray_visual_state({"online": True, "quota_remaining_min": 5})[0] == "warning"
    st, tip = derive_tray_visual_state({"online": True, "quota_remaining_min": 45})
    assert st == "healthy"
    assert "Còn 45 phút 0 giây" in tip
    _, tip_sec = derive_tray_visual_state(
        {"online": True, "quota_remaining_min": 45, "quota_remaining_sec": 2707}
    )
    assert "Còn 45 phút 7 giây" in tip_sec

    headline, rows = format_diagnostics_summary(
        {
            "status": "healthy",
            "gateway_ip": "192.168.1.1",
            "gateway_probe": {"reachable": True, "avg_ms": 2},
            "internet_probe": {"reachable": True, "avg_ms": 14},
            "server_probe": {
                "reachable": True,
                "host": "10.0.0.2",
                "port": 8443,
                "latency_ms": 3.2,
            },
        }
    )
    assert "ổn định" in headline
    assert len(rows) == 3
    assert all(ok for _, ok, _ in rows)
