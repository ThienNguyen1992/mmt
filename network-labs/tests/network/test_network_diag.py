"""Tests for local L2/L3/L4 network diagnostics module (OGK-095)."""

import socket

from agent.core.network_diag import (
    check_tcp_port,
    classify_connectivity,
    parse_arp_table,
    parse_default_gateway_from_route,
    parse_ping_output,
    run_full_diagnostics,
)


def test_parse_ping_output_english_and_vietnamese():
    en_out = """
Ping statistics for 8.8.8.8:
    Packets: Sent = 4, Received = 4, Lost = 0 (0% loss),
Approximate round trip times in milli-seconds:
    Minimum = 14ms, Maximum = 19ms, Average = 16ms
"""
    vi_out = """
Ping statistics for 192.168.1.1:
    Packets: Sent = 4, Received = 2, Lost = 2 (50% mất),
    Minimum = 1ms, Maximum = 5ms, Trung bình = 3ms
"""
    down_out = """
Ping statistics for 192.168.1.1:
    Packets: Sent = 4, Received = 0, Lost = 4 (100% loss),
"""
    res_en = parse_ping_output(en_out)
    assert res_en == {"reachable": True, "loss_pct": 0.0, "avg_ms": 16.0}

    res_vi = parse_ping_output(vi_out)
    assert res_vi == {"reachable": True, "loss_pct": 50.0, "avg_ms": 3.0}

    res_down = parse_ping_output(down_out)
    assert res_down["reachable"] is False
    assert res_down["loss_pct"] == 100.0


def test_parse_gateway_and_arp_table():
    route_out = """
Active Routes:
Network Destination        Netmask          Gateway       Interface  Metric
          0.0.0.0          0.0.0.0      192.168.1.1    192.168.1.50     25
"""
    assert parse_default_gateway_from_route(route_out) == "192.168.1.1"

    arp_out = """
Interface: 192.168.1.50 --- 0xa
  Internet Address      Physical Address      Type
  192.168.1.1           aa-bb-cc-dd-ee-ff     dynamic
  224.0.0.22            01-00-5e-00-00-16     static
"""
    entries = parse_arp_table(arp_out)
    assert len(entries) == 2
    assert entries[0] == {"ip": "192.168.1.1", "mac": "aa-bb-cc-dd-ee-ff", "type": "dynamic"}


def test_run_full_diagnostics_distinguishes_lan_vs_server_down():
    assert classify_connectivity(False, False, False) == "lan_down"
    assert classify_connectivity(True, False, False) == "wan_down"
    assert classify_connectivity(True, True, False) == "server_down"
    assert classify_connectivity(True, True, True) == "healthy"

    # Simulate LAN healthy + WAN healthy + Server port down
    diag = run_full_diagnostics(
        server_host="127.0.0.1",
        server_port=59999,
        gateway_fn=lambda: "192.168.1.1",
        ping_fn=lambda host: {"host": host, "reachable": True, "loss_pct": 0.0, "avg_ms": 2.0},
        tcp_fn=lambda host, port: check_tcp_port(host, port, timeout_sec=0.2),
        arp_fn=lambda: [{"ip": "192.168.1.1", "mac": "aa-bb-cc-dd-ee-ff", "type": "dynamic"}],
    )
    assert diag["status"] == "server_down"
    assert diag["gateway_ip"] == "192.168.1.1"
    assert diag["server_probe"]["reachable"] is False


def test_check_tcp_port_against_real_loopback_socket():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        probe = check_tcp_port("127.0.0.1", port, timeout_sec=1.0)
    assert probe["reachable"] is True
    assert probe["rtt_ms"] is not None
