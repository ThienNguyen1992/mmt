"""Tests for IPv4 FLSM & VLSM subnetting calculator and overflow protection (OGK-109)."""

import ipaddress

import pytest

from shared.subnet_calculator import analyze_subnet, split_into_subnets, vlsm_allocate


def test_analyze_subnet_slash24():
    info = analyze_subnet("192.168.1.0/24")
    assert info.network_address == "192.168.1.0"
    assert info.broadcast_address == "192.168.1.255"
    assert info.first_usable == "192.168.1.1"
    assert info.last_usable == "192.168.1.254"
    assert info.usable_host_count == 254
    assert info.subnet_mask == "255.255.255.0"
    assert info.cidr_prefix == 24


def test_flsm_splits_home_lan_into_parent_and_kid_slash25_zones():
    subnets = split_into_subnets("192.168.1.0/24", 2)
    assert len(subnets) == 2

    parent_zone, kid_zone = subnets
    assert parent_zone.network_address == "192.168.1.0"
    assert parent_zone.broadcast_address == "192.168.1.127"
    assert parent_zone.usable_host_count == 126
    assert parent_zone.subnet_mask == "255.255.255.128"

    assert kid_zone.network_address == "192.168.1.128"
    assert kid_zone.broadcast_address == "192.168.1.255"
    assert kid_zone.usable_host_count == 126
    assert kid_zone.cidr_prefix == 25


def test_flsm_rejects_invalid_subnet_count():
    with pytest.raises(ValueError):
        split_into_subnets("192.168.1.0/24", 0)
    with pytest.raises(ValueError):
        split_into_subnets("192.168.1.0/30", 16)


def test_vlsm_allocates_non_overlapping_blocks_and_raises_on_overflow():
    allocated = vlsm_allocate("192.168.1.0/24", [10, 60, 25])
    assert [s.cidr_prefix for s in allocated] == [26, 27, 28]
    assert allocated[0].network_address == "192.168.1.0"
    assert allocated[1].network_address == "192.168.1.64"
    assert allocated[2].network_address == "192.168.1.96"

    base = ipaddress.ip_network("192.168.1.0/24")
    nets = [ipaddress.ip_network(f"{s.network_address}/{s.cidr_prefix}") for s in allocated]
    for net in nets:
        assert net.subnet_of(base)

    # 200 + 100 hosts exceeds /24 pool (254 usable) -> must raise ValueError, NOT overflow to .2.0
    with pytest.raises(ValueError):
        vlsm_allocate("192.168.1.0/24", [200, 100])
