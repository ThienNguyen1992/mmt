from unittest.mock import MagicMock

from agent.core import config as agent_config
from agent.service import windows_service
from agent.service.agent_runtime import AgentRuntime


def test_agent_runtime_lifecycle_lock_unlock_and_telemetry(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))
    agent_config.save_config({"device_id": "dev-034", "child_id": "child-034", "enrolled": True})

    rt = AgentRuntime(start_network=False)
    rt.start()
    try:
        assert rt.is_locked() is False

        rt.update_tray_telemetry(idle_sec=12.5, fg_process="word.exe", session_locked=False)
        assert rt._user_idle_sec == 12.5
        assert rt._user_fg_process == "word.exe"
        assert rt._user_session_locked is False

        rt.lock_device("quota_exceeded")
        assert rt.is_locked() is True

        # Adding minutes while quota_exceeded unlocks automatically
        rt.add_extra_minutes(15)
        assert rt._extra_minutes_today == 15
        assert rt.is_locked() is False

        snap = rt.get_status_snapshot()
        assert snap["device_id"] == "dev-034"
        assert snap["is_locked"] is False
    finally:
        rt.stop()
        assert rt.wait(timeout=0.1) is True


def test_windows_service_metadata_and_cli_flags(monkeypatch):
    assert windows_service.OGKAgentService._svc_name_ == "OGKAgent"

    called = []
    monkeypatch.setattr(windows_service, "_handle_setup_acl", lambda: called.append("setup-acl"))
    monkeypatch.setattr(windows_service, "_handle_install", lambda: called.append("install"))
    monkeypatch.setattr(windows_service, "_handle_uninstall", lambda: called.append("uninstall"))
    monkeypatch.setattr(windows_service, "run_console", lambda: called.append("console"))

    assert windows_service.main(["--setup-acl"]) == 0
    assert windows_service.main(["--install"]) == 0
    assert windows_service.main(["--uninstall"]) == 0
    assert windows_service.main(["console"]) == 0
    assert called == ["setup-acl", "install", "uninstall", "console"]

    enroll_calls = []
    import agent.main as agent_main

    monkeypatch.setattr(
        agent_main,
        "run_enroll_mode",
        lambda **kw: enroll_calls.append(kw) or 0,
    )
    assert (
        windows_service.main(
            ["--enroll", "--code", "ABCD1234", "--host", "10.0.0.2", "--port", "8443"]
        )
        == 0
    )
    assert enroll_calls[0]["code"] == "ABCD1234"
    assert enroll_calls[0]["host"] == "10.0.0.2"

    if windows_service.HAS_PYWIN32:
        mock_hcl = MagicMock()
        monkeypatch.setattr(windows_service.win32serviceutil, "HandleCommandLine", mock_hcl)
        assert windows_service.main(["start"]) == 0
        mock_hcl.assert_called_once()


def test_windows_service_limits_auto_restarts_to_three(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))

    # Lần chạy gốc + tối đa 3 lần tự bật lại sau khi bị kill; lần thứ 4 dừng lại
    assert windows_service._record_service_start(now=1000.0) is True
    assert windows_service._record_service_start(now=1010.0) is True
    assert windows_service._record_service_start(now=1020.0) is True
    assert windows_service._record_service_start(now=1030.0) is True
    assert windows_service._record_service_start(now=1040.0) is False

    # Sau khi đạt giới hạn hoặc stop sạch, lần start thủ công tiếp theo chạy lại bình thường
    assert windows_service._record_service_start(now=2000.0) is True


def test_notify_server_disconnect_reads_config_and_calls_sync_client(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))
    agent_config.save_config(
        {
            "device_id": "dev-disc-1",
            "child_id": "child-1",
            "enrolled": True,
            "server_host": "10.0.0.5",
            "server_port": 8443,
        }
    )

    sent = []
    import agent.core.sync_client as sync_client

    monkeypatch.setattr(
        sync_client,
        "send_disconnect_notice",
        lambda **kw: sent.append(kw) or {"status": "recorded"},
    )

    assert windows_service._notify_server_disconnect(reason="service_manager_stop") is True
    assert windows_service._notify_server_disconnect(reason="max_restarts_exceeded") is True
    assert [item["reason"] for item in sent] == [
        "service_manager_stop",
        "max_restarts_exceeded",
    ]
    assert sent[0]["server_base_url"] == "https://10.0.0.5:8443"
    assert sent[0]["timeout"] == 3.0

    windows_service._mark_service_clean_stop()
    assert windows_service._record_service_start(now=2010.0) is True


def test_trigger_self_uninstall_skips_when_not_service_and_spawns_when_installed(monkeypatch):
    from agent.service import install_service

    spawned = []
    monkeypatch.setattr(install_service, "is_installed_service", lambda _name="OGKAgent": False)
    assert install_service.trigger_self_uninstall(spawner=lambda *a, **kw: spawned.append(a)) is False
    assert spawned == []

    monkeypatch.setattr(install_service, "is_installed_service", lambda _name="OGKAgent": True)
    assert install_service.trigger_self_uninstall(spawner=lambda *a, **kw: spawned.append((a, kw))) is True
    assert len(spawned) == 1
    cmd_args = spawned[0][0][0]
    assert cmd_args[0] == "cmd.exe"
    assert "sc stop OGKAgent" in cmd_args[2]
    assert "sc delete OGKAgent" in cmd_args[2]
    assert "OGKAgentTray.exe" in cmd_args[2]


def test_agent_runtime_handle_device_removed_stops_wipes_and_uninstalls(tmp_path, monkeypatch):
    from agent.core import config as cfg_mod
    from agent.service import agent_runtime, install_service

    monkeypatch.setattr(cfg_mod, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(cfg_mod, "IPC_DIR", str(tmp_path / "ipc"))
    cfg_mod.save_config({"device_id": "dev-rm", "enrolled": True})

    rt = agent_runtime.AgentRuntime(start_network=False, start_dns=False)
    rt._lock_flag = True
    called = []
    monkeypatch.setattr(rt, "unlock_device", lambda: called.append("unlock"))
    monkeypatch.setattr(rt, "stop", lambda: called.append("stop"))
    monkeypatch.setattr(rt, "wipe_local_data", lambda: called.append("wipe"))
    monkeypatch.setattr(install_service, "trigger_self_uninstall", lambda: called.append("uninstall") or True)

    rt.handle_device_removed()
    # Second call is a no-op (idempotent)
    rt.handle_device_removed()
    assert called == ["unlock", "stop", "wipe", "uninstall"]


def test_self_uninstall_retries_and_wipes_program_files_and_program_data(monkeypatch):
    from agent.service import install_service

    monkeypatch.setattr(install_service, "is_installed_service", lambda _name="OGKAgent": True)
    spawned = []
    assert install_service.trigger_self_uninstall(spawner=lambda *a, **kw: spawned.append((a, kw)))
    script = spawned[0][0][0][2]

    # Thử xóa lại nhiều lần vì file exe còn khóa vài giây sau khi kill tiến trình
    assert f"for /L %i in (1,1,{install_service.SELF_UNINSTALL_RMDIR_RETRIES})" in script
    # Xóa cả thư mục cài đặt lẫn dữ liệu cục bộ (DB sự kiện, cấu hình, log, IPC)
    assert 'rmdir /S /Q "%ProgramFiles%\\OpenGuardKids"' in script
    assert 'rmdir /S /Q "%ProgramData%\\OpenGuardKids"' in script
    # Chỉ xóa thư mục sau khi đã kill tiến trình Agent
    assert script.index("taskkill /F /IM OGKAgent.exe") < script.index("rmdir /S /Q")
    # Không đứng trong thư mục sắp xóa
    assert spawned[0][1]["cwd"].lower().endswith("windows")
