"""Tests for MTU fragmentation helpers and UDP port 53 conflict checker (OGK-094)."""

from unittest.mock import MagicMock, patch

from shared.mtu_utils import (
    DNS_UDP_MAX_BYTES,
    ETH_MTU,
    max_udp_payload_no_frag,
    recommend_dns_transport,
    should_truncate_dns_udp,
    will_fragment_ipv4,
)

from scripts.check_port_53_conflict import check_port_conflict, parse_netstat_udp_pids


def test_mtu_and_dns_udp_limits():
    assert ETH_MTU == 1500
    assert DNS_UDP_MAX_BYTES == 512
    assert max_udp_payload_no_frag() == 1472
    assert will_fragment_ipv4(1472) is False
    assert will_fragment_ipv4(1473) is True

    assert should_truncate_dns_udp(512) is False
    assert should_truncate_dns_udp(513) is True
    assert recommend_dns_transport(300) == "UDP"
    assert recommend_dns_transport(600, edns0=False) == "TCP"
    assert recommend_dns_transport(600, edns0=True) == "UDP"


def test_parse_netstat_udp_pids_filters_exact_port():
    sample = """
Active Connections

  Proto  Local Address          Foreign Address        State           PID
  UDP    0.0.0.0:53             *:*                                    1840
  UDP    127.0.0.1:53           *:*                                    1840
  UDP    0.0.0.0:5353           *:*                                    4212
  UDP    [::]:53                *:*                                    2200
"""
    assert parse_netstat_udp_pids(sample, port=53) == [1840, 2200]
    assert parse_netstat_udp_pids(sample, port=5353) == [4212]


def test_check_port_conflict_mocked_subprocess():
    netstat_res = MagicMock(
        stdout="  UDP    127.0.0.1:53           *:*                                    1840\n"
    )
    tasklist_res = MagicMock(stdout='"svchost.exe","1840","Services","0","12,340 K"\n')
    with patch(
        "scripts.check_port_53_conflict.subprocess.run", side_effect=[netstat_res, tasklist_res]
    ):
        report = check_port_conflict(53)
    assert report["has_conflict"] is True
    assert report["pids"] == [1840]
    assert report["processes"][1840] == "svchost.exe"
