"""Tests for OGK-060: NIC selection, virtual adapter exclusion, crash-safe DNS recovery."""

from __future__ import annotations

import socket
import subprocess
from pathlib import Path

import pytest

from agent.core import config as cfg
from agent.core import local_store
from agent.core.dns_proxy import netsh_config as nc


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    return tmp_path / "ogk_agent.db"


def test_get_active_interface_skips_vmware_loopback_and_picks_gateway_nic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ps_out = "VMware Network Adapter VMnet8\nLoopback Pseudo-Interface 1\nWi-Fi\n"
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: ps_out)

    assert nc.get_active_interface_name() == "Wi-Fi"


def test_get_active_interface_falls_back_to_netsh_skipping_virtual(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fail_ps(*_a, **_kw):
        raise RuntimeError("ps unavailable")

    netsh_out = (
        "Admin State    State          Type             Interface Name\n"
        "-------------------------------------------------------------------------\n"
        "Enabled        Connected      Dedicated        vEthernet (WSL)\n"
        "Enabled        Connected      Dedicated        Ethernet 2\n"
    )
    monkeypatch.setattr(subprocess, "check_output", _fail_ps)
    monkeypatch.setattr(nc, "_run_netsh", lambda _args: netsh_out)

    assert nc.get_active_interface_name() == "Ethernet 2"


def test_crash_recovery_preserves_original_dns_and_never_overwrites_with_localhost(
    isolated_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    def _fake_netsh(args: list[str]) -> str:
        calls.append(args)
        if args[:3] == ["interface", "ip", "show"]:
            return "DNS servers configured through DHCP:  8.8.8.8\n  1.1.1.1\n"
        return ""

    monkeypatch.setattr(nc, "_run_netsh", _fake_netsh)

    originals = nc.set_dns_to_localhost("Wi-Fi")
    assert originals == ["8.8.8.8", "1.1.1.1"]

    # After crash OS DNS reads 127.0.0.1 -> backup MUST retain 8.8.8.8/1.1.1.1
    monkeypatch.setattr(nc, "get_current_dns_servers", lambda _iface: ["127.0.0.1"])
    nc.save_original_dns_backup("Wi-Fi", ["127.0.0.1"])
    assert nc.load_saved_dns_backup() == {"interface": "Wi-Fi", "servers": ["8.8.8.8", "1.1.1.1"]}

    calls.clear()
    recovered = nc.recover_dns_from_backup_if_needed()
    assert recovered is True
    assert ["interface", "ip", "set", "dns", "Wi-Fi", "static", "8.8.8.8"] in calls
    assert ["interface", "ip", "add", "dns", "Wi-Fi", "1.1.1.1", "index=2"] in calls
    assert nc.load_saved_dns_backup() is None


def test_assert_dns_port_available_fails_loudly_when_in_use() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as blocker:
        blocker.bind(("127.0.0.1", 0))
        port = blocker.getsockname()[1]
        with pytest.raises(RuntimeError, match="đang bị chiếm"):
            nc.assert_dns_port_available("127.0.0.1", port)
