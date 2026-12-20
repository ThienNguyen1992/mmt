"""Kiểm tra chia subnet và MAC gateway trong chẩn đoán mạng (liên hệ bài IP/subnet và ARP)."""

from __future__ import annotations

from agent.core.network_diag import (
    analyze_subnet,
    find_gateway_mac,
    is_same_subnet,
    run_full_diagnostics,
)
from agent.tray.popup_ui import format_diagnostics_summary

IFACES = [
    {"interface": "Loopback", "ip": "127.0.0.1", "netmask": "255.0.0.0"},
    {"interface": "Ethernet", "ip": "172.20.160.5", "netmask": "255.255.240.0"},
]


def test_is_same_subnet_uses_netid_and_mask() -> None:
    # /20: 172.20.160.0 – 172.20.175.255
    assert is_same_subnet("172.20.160.5", "172.20.175.254", "255.255.240.0")
    assert not is_same_subnet("172.20.160.5", "172.20.176.1", "255.255.240.0")
    # Cùng hai IP nhưng mask /24 thì khác subnet
    assert not is_same_subnet("172.20.160.5", "172.20.161.1", "255.255.255.0")
    assert not is_same_subnet("not-an-ip", "172.20.160.1", "255.255.255.0")


def test_analyze_subnet_reports_network_and_server_position() -> None:
    same = analyze_subnet("172.20.160.1", "172.20.165.9", interfaces_fn=lambda: IFACES)
    assert same == {
        "interface": "Ethernet",
        "local_ip": "172.20.160.5",
        "netmask": "255.255.240.0",
        "network": "172.20.160.0/20",
        "server_same_subnet": True,
    }
    other = analyze_subnet("172.20.160.1", "172.28.0.1", interfaces_fn=lambda: IFACES)
    assert other is not None and other["server_same_subnet"] is False
    # Server là loopback hoặc tên máy → không so sánh
    assert (
        analyze_subnet("172.20.160.1", "127.0.0.1", interfaces_fn=lambda: IFACES)[
            "server_same_subnet"
        ]
        is None
    )
    assert (
        analyze_subnet("172.20.160.1", "server.local", interfaces_fn=lambda: IFACES)[
            "server_same_subnet"
        ]
        is None
    )
    assert analyze_subnet(None, "172.20.160.1", interfaces_fn=lambda: IFACES) is None
    assert analyze_subnet("10.9.9.1", "172.20.160.1", interfaces_fn=lambda: IFACES) is None


def test_find_gateway_mac_from_arp_entries() -> None:
    arp = [{"ip": "172.20.160.1", "mac": "aa-bb-cc-dd-ee-ff", "type": "dynamic"}]
    assert find_gateway_mac("172.20.160.1", arp) == "aa-bb-cc-dd-ee-ff"
    assert find_gateway_mac("172.20.160.2", arp) is None
    assert find_gateway_mac(None, arp) is None


def test_full_diagnostics_includes_subnet_and_gateway_mac_without_changing_status() -> None:
    result = run_full_diagnostics(
        server_host="172.28.0.1",
        server_port=8443,
        gateway_fn=lambda: "172.20.160.1",
        ping_fn=lambda host: {"host": host, "reachable": True, "loss_pct": 0.0, "avg_ms": 2.0},
        tcp_fn=lambda host, port: {"host": host, "port": port, "reachable": False},
        arp_fn=lambda: [{"ip": "172.20.160.1", "mac": "aa-bb-cc-dd-ee-ff", "type": "dynamic"}],
        subnet_fn=lambda gw, host: analyze_subnet(gw, host, interfaces_fn=lambda: IFACES),
    )
    assert result["status"] == "server_down"  # cách phân loại cũ không đổi
    assert result["gateway_mac"] == "aa-bb-cc-dd-ee-ff"
    assert result["subnet"]["network"] == "172.20.160.0/20"
    assert result["subnet"]["server_same_subnet"] is False


def test_tray_summary_hints_when_server_is_on_another_subnet() -> None:
    base = {
        "status": "server_down",
        "gateway_ip": "172.20.160.1",
        "gateway_probe": {"reachable": True, "avg_ms": 2},
        "internet_probe": {"reachable": True, "avg_ms": 14},
        "server_probe": {"reachable": False, "host": "172.28.0.1", "port": 8443},
    }
    _, rows = format_diagnostics_summary(
        {**base, "subnet": {"network": "172.20.160.0/20", "server_same_subnet": False}}
    )
    assert len(rows) == 3
    assert "172.20.160.0/20" in rows[2][2] and "khác mạng" in rows[2][2]
    # Cùng subnet hoặc không rõ → không thêm gợi ý
    for subnet in ({"server_same_subnet": True}, {"server_same_subnet": None}, None):
        _, rows_ok = format_diagnostics_summary({**base, "subnet": subnet})
        assert "khác mạng" not in rows_ok[2][2]
