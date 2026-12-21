"""Lỗi 3: IPC không được fail-open và không tin telemetry giả do script của trẻ gửi."""

import sys

import requests

from agent.core import config as agent_config
from agent.core import ipc_peer, ipc_server, local_store
from agent.core.ipc_server import IPCServer, sanitize_tray_telemetry
from agent.core.ipc_token import rotate_ipc_token
from agent.service.agent_runtime import AgentRuntime


def test_verify_token_fails_closed_when_ipc_token_module_missing(monkeypatch):
    # Giả lập không nạp được mô-đun kiểm tra token: trước đây trả True (mở toang IPC)
    monkeypatch.setitem(sys.modules, "agent.core.ipc_token", None)
    assert ipc_server._verify_token("bat-ky-token-nao") is False


def test_sanitize_telemetry_rejects_wrong_types_and_absurd_values():
    bad = sanitize_tray_telemetry(
        {
            "idle_sec": "9999",
            "foreground_process": "C:/Games/dota2.exe",
            "session_locked": 1,
            "user_is_admin": "yes",
        }
    )
    assert bad == {
        "idle_sec": None,
        "fg_process": None,
        "session_locked": None,
        "user_is_admin": None,
    }
    for value in (True, -1, 1e18, float("nan"), float("inf"), None, [1]):
        assert sanitize_tray_telemetry({"idle_sec": value})["idle_sec"] is None

    ok = sanitize_tray_telemetry(
        {
            "idle_sec": 12,
            "foreground_process": "chrome.exe",
            "session_locked": False,
            "user_is_admin": True,
        }
    )
    assert ok == {
        "idle_sec": 12.0,
        "fg_process": "chrome.exe",
        "session_locked": False,
        "user_is_admin": True,
    }
    assert sanitize_tray_telemetry({"foreground_process": "a" * 300})["fg_process"] is None
    assert sanitize_tray_telemetry({"foreground_process": "x\x00.exe"})["fg_process"] is None


def test_is_trusted_tray_exe_requires_same_dir_and_name():
    service = r"C:\Program Files\OpenGuardKids\OGKAgent.exe"
    assert ipc_peer.is_trusted_tray_exe(r"C:\Program Files\OpenGuardKids\OGKAgentTray.exe", service)
    # Tên đúng nhưng nằm ở thư mục trẻ ghi được -> từ chối
    assert not ipc_peer.is_trusted_tray_exe(r"C:\Users\kid\Downloads\OGKAgentTray.exe", service)
    # Cùng thư mục nhưng là tiến trình khác (python/powershell...) -> từ chối
    assert not ipc_peer.is_trusted_tray_exe(r"C:\Program Files\OpenGuardKids\python.exe", service)
    assert not ipc_peer.is_trusted_tray_exe(None, service)
    assert not ipc_peer.is_trusted_tray_exe("", service)


def test_is_trusted_peer_fails_closed_when_process_unknown(monkeypatch):
    monkeypatch.setattr(ipc_peer, "find_peer_pid", lambda *_: None)
    assert ipc_peer.is_trusted_peer(50000, 17321) is False


def _start_server(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))
    agent_config.save_config({"device_id": "dev-ipc", "child_id": "child-ipc", "enrolled": True})
    local_store.init_schema()
    token = rotate_ipc_token()
    rt = AgentRuntime(start_network=False)
    srv = IPCServer(runtime=rt, port=0)
    srv.start()
    return rt, srv, token


def test_post_rejected_from_untrusted_process_when_peer_check_enabled(tmp_path, monkeypatch):
    rt, srv, token = _start_server(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(ipc_server, "peer_check_enabled", lambda: True)
        monkeypatch.setattr(ipc_server, "is_trusted_peer", lambda *_: False)
        resp = requests.post(
            f"http://127.0.0.1:{srv.port}/tray/heartbeat",
            headers={"X-IPC-Token": token},
            json={"idle_sec": 99999, "session_locked": True},
            timeout=3,
        )
        # Token đúng nhưng tiến trình lạ -> 403 và telemetry KHÔNG được ghi nhận
        assert resp.status_code == 403
        assert rt._user_idle_sec is None

        monkeypatch.setattr(ipc_server, "is_trusted_peer", lambda *_: True)
        resp = requests.post(
            f"http://127.0.0.1:{srv.port}/tray/heartbeat",
            headers={"X-IPC-Token": token},
            json={"idle_sec": 5, "session_locked": False},
            timeout=3,
        )
        assert resp.status_code == 200
        assert rt._user_idle_sec == 5.0
    finally:
        srv.stop()


def test_heartbeat_endpoint_sanitizes_spoofed_values(tmp_path, monkeypatch):
    rt, srv, token = _start_server(tmp_path, monkeypatch)
    try:
        resp = requests.post(
            f"http://127.0.0.1:{srv.port}/tray/heartbeat",
            headers={"X-IPC-Token": token},
            json={"idle_sec": 1e18, "foreground_process": "..\\evil.exe", "session_locked": "x"},
            timeout=3,
        )
        assert resp.status_code == 200
        assert rt._user_idle_sec is None
        assert rt._user_fg_process is None
        assert rt._user_session_locked is None
    finally:
        srv.stop()
