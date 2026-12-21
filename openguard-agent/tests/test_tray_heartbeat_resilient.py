"""Luồng heartbeat của Tray không được chết khi một lần đo lường ném lỗi."""

from __future__ import annotations

import threading

from agent.tray import tray_app


def test_heartbeat_loop_survives_measurement_errors(monkeypatch) -> None:
    monkeypatch.setattr(tray_app, "TRAY_HEARTBEAT_INTERVAL_SEC", 0.01)
    app = tray_app.OpenGuardTrayApp.__new__(tray_app.OpenGuardTrayApp)
    app._stop_event = threading.Event()
    calls: list[int] = []

    class _Bridge:
        def send_heartbeat_once(self):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("đo lường lỗi")
            if len(calls) >= 3:
                app._stop_event.set()

    app.bridge = _Bridge()
    app._refresh_tray_visuals = lambda: None  # type: ignore[method-assign]
    app._heartbeat_loop()
    assert len(calls) >= 3  # vẫn tiếp tục gửi sau lỗi đầu tiên


def test_tray_bridge_defaults_to_combined_lock_probe() -> None:
    from agent.core.session_lock_monitor import is_user_session_locked

    bridge = tray_app.TrayTelemetryBridge(token_provider=lambda: "t", admin_fn=lambda: None)
    assert bridge.session_lock_fn is is_user_session_locked
