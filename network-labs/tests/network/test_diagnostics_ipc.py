"""Tests for loopback IPC GET /diagnostics auth and fault recovery flow (OGK-098)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import pytest
from agent.core import config as agent_config
from agent.core import local_store
from agent.core.ipc_server import IPCServer
from agent.core.ipc_token import rotate_ipc_token
from agent.core.offline_tracker import OfflineTracker


class _DummyRuntime:
    def get_status_snapshot(self) -> dict:
        return {"enrolled": True, "quota_remaining_min": 60}


def test_ipc_diagnostics_endpoint_auth_and_payload(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))
    agent_config.save_config({"server_host": "127.0.0.1", "server_port": 59998})
    local_store.init_schema()
    token = rotate_ipc_token()

    # Keep test deterministic & fast without waiting for real LAN gateway ping
    fake_diag = {
        "status": "server_down",
        "gateway_ip": "192.168.1.1",
        "gateway_probe": {"host": "192.168.1.1", "reachable": True, "loss_pct": 0.0, "avg_ms": 2.0},
        "internet_probe": {"host": "8.8.8.8", "reachable": True, "loss_pct": 0.0, "avg_ms": 15.0},
        "server_probe": {"host": "127.0.0.1", "port": 59998, "reachable": False, "rtt_ms": None},
        "arp_entries": [{"ip": "192.168.1.1", "mac": "aa-bb-cc-dd-ee-ff", "type": "dynamic"}],
    }
    monkeypatch.setattr("agent.core.ipc_server.handle_diagnostics_request", lambda: fake_diag)

    srv = IPCServer(runtime=_DummyRuntime(), port=0)
    srv.start()
    try:
        base_url = f"http://127.0.0.1:{srv.port}/diagnostics"

        # Unauthorized request must be rejected with HTTP 401
        unauth_req = urllib.request.Request(base_url, headers={"X-IPC-Token": "wrong-token"})
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(unauth_req, timeout=3)
        assert exc_info.value.code == 401

        # Authorized request returns full diagnostic breakdown
        auth_req = urllib.request.Request(base_url, headers={"X-IPC-Token": token})
        with urllib.request.urlopen(auth_req, timeout=3) as resp:
            assert resp.status == 200
            payload = json.loads(resp.read().decode("utf-8"))

        assert payload["ok"] is True
        assert payload["data"]["status"] == "server_down"
        assert payload["data"]["server_probe"]["reachable"] is False
    finally:
        srv.stop()


def test_offline_tracker_transitions_on_simulated_packet_drop(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))
    tracker = OfflineTracker(failure_threshold=3)

    assert tracker.is_offline() is False
    assert tracker.record_failure() is False
    assert tracker.record_failure() is False
    assert tracker.record_failure() is True
    assert tracker.get_offline_since_iso() is not None

    tracker.record_success()
    assert tracker.is_offline() is False
