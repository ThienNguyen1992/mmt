"""Tests for VPN/Proxy bypass monitor and Windows Firewall drop logging (OGK-105)."""

from agent.core.firewall.vpn_proxy_detect import (
    BypassFinding,
    VpnProxyMonitor,
    enable_firewall_drop_logging,
    parse_pfirewall_drop_lines,
    parse_proxy_process_names,
    parse_vpn_adapters_output,
    read_recent_dropped_dns_logs,
)


def test_parse_vpn_adapters_and_proxy_processes():
    netsh_out = """
Admin State    State          Type             Interface Name
-------------------------------------------------------------------------
Enabled        Connected      Dedicated        Wi-Fi
Enabled        Connected      Dedicated        WireGuard Tunnel
Enabled        Disconnected   Dedicated        Wintun Userspace Tunnel
"""
    adapters = parse_vpn_adapters_output(netsh_out)
    assert len(adapters) == 1
    assert adapters[0].kind == "vpn_adapter"
    assert adapters[0].name == "WireGuard Tunnel"

    procs = parse_proxy_process_names(["chrome.exe", "openvpn.exe", "openvpn.exe", "explorer.exe"])
    assert len(procs) == 1
    assert procs[0].kind == "proxy_process"
    assert procs[0].name == "openvpn.exe"


def test_vpn_proxy_monitor_deduplicates_alerts_until_new_finding():
    batches = [
        [BypassFinding("vpn_adapter", "WireGuard Tunnel")],
        [BypassFinding("vpn_adapter", "WireGuard Tunnel")],
        [
            BypassFinding("vpn_adapter", "WireGuard Tunnel"),
            BypassFinding("proxy_process", "openvpn.exe"),
        ],
    ]
    alerts: list[list[BypassFinding]] = []
    idx = {"i": 0}

    def fake_scanner():
        res = batches[idx["i"]]
        idx["i"] += 1
        return res

    mon = VpnProxyMonitor(on_detect=alerts.append, interval_sec=10.0, scanner=fake_scanner)
    assert len(mon.scan_once()) == 1
    assert mon.scan_once() == []  # same state -> no duplicate spam
    second_new = mon.scan_once()
    assert len(second_new) == 1
    assert second_new[0].name == "openvpn.exe"
    assert len(alerts) == 2


def test_enable_firewall_drop_logging_and_parse_pfirewall_log(tmp_path):
    calls: list[list[str]] = []

    def fake_runner(args: list[str]) -> tuple[int, str, str]:
        calls.append(args)
        return 0, "Ok.", ""

    log_file = tmp_path / "pfirewall.log"
    assert enable_firewall_drop_logging(runner=fake_runner, log_path=str(log_file)) is True
    assert ["advfirewall", "set", "allprofiles", "logging", "droppedconnections", "enable"] in calls

    log_file.write_text(
        "#Software: Microsoft Windows Firewall\n"
        "2026-12-04 19:00:01 DROP UDP 192.168.1.50 8.8.8.8 54321 53 60 - - - - - - - SEND\n"
        "2026-12-04 19:00:02 ALLOW TCP 192.168.1.50 10.0.0.5 54322 8443 60 - - - - - - - SEND\n"
        "2026-12-04 19:00:03 DROP TCP 192.168.1.50 1.1.1.1 54323 853 60 - - - - - - - SEND\n",
        encoding="utf-8",
    )
    entries = parse_pfirewall_drop_lines(log_file.read_text(encoding="utf-8"))
    assert len(entries) == 2
    assert entries[0]["dst_ip"] == "8.8.8.8"
    assert entries[0]["dst_port"] == 53
    assert entries[1]["dst_port"] == 853
    assert len(read_recent_dropped_dns_logs(str(log_file))) == 2
