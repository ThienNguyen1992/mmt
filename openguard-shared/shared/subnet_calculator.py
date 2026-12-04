"""IPv4 subnetting (FLSM & VLSM) calculator with strict address-space bounds checks (OGK-109)."""

from __future__ import annotations

import ipaddress
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class SubnetInfo:
    """Computed IPv4 subnet parameters."""

    network_address: str
    broadcast_address: str
    first_usable: str
    last_usable: str
    usable_host_count: int
    subnet_mask: str
    cidr_prefix: int


def analyze_subnet(cidr_str: str) -> SubnetInfo:
    """Analyze CIDR notation into network, broadcast, usable range, and netmask."""
    net = ipaddress.ip_network(cidr_str, strict=False)
    if net.version != 4:
        raise ValueError("Subnet calculator supports IPv4 CIDR ranges only")
    hosts = list(net.hosts())
    return SubnetInfo(
        network_address=str(net.network_address),
        broadcast_address=str(net.broadcast_address),
        first_usable=str(hosts[0]) if hosts else "N/A",
        last_usable=str(hosts[-1]) if hosts else "N/A",
        usable_host_count=len(hosts),
        subnet_mask=str(net.netmask),
        cidr_prefix=net.prefixlen,
    )


def split_into_subnets(base_cidr: str, num_subnets: int) -> list[SubnetInfo]:
    """Split ``base_cidr`` into ``num_subnets`` equal-sized subnets (FLSM)."""
    if int(num_subnets) < 1:
        raise ValueError("num_subnets phai >= 1")
    base_net = ipaddress.ip_network(base_cidr, strict=False)
    if base_net.version != 4:
        raise ValueError("Subnet calculator supports IPv4 CIDR ranges only")

    bits_needed = math.ceil(math.log2(num_subnets)) if num_subnets > 1 else 0
    new_prefix = base_net.prefixlen + bits_needed
    if new_prefix > 32:
        raise ValueError("Khong du bit de chia thanh so subnet yeu cau")
    return [
        analyze_subnet(str(sub))
        for sub in list(base_net.subnets(new_prefix=new_prefix))[:num_subnets]
    ]


def vlsm_allocate(base_cidr: str, host_requirements: list[int]) -> list[SubnetInfo]:
    """Allocate non-overlapping subnets using VLSM, raising ValueError on pool overflow."""
    base_net = ipaddress.ip_network(base_cidr, strict=False)
    if base_net.version != 4:
        raise ValueError("Subnet calculator supports IPv4 CIDR ranges only")

    sorted_reqs = sorted(host_requirements, reverse=True)
    result: list[SubnetInfo] = []
    cursor = int(base_net.network_address)
    end_addr = int(base_net.broadcast_address)

    for num_hosts in sorted_reqs:
        if int(num_hosts) < 1:
            raise ValueError("So host yeu cau phai >= 1")
        host_bits = max(2, math.ceil(math.log2(num_hosts + 2)))
        prefix = 32 - host_bits
        block_size = 1 << host_bits

        if cursor % block_size != 0:
            cursor = ((cursor // block_size) + 1) * block_size
        if cursor + block_size - 1 > end_addr:
            raise ValueError(f"Khong du khong gian dia chi trong {base_cidr} cho {num_hosts} host")

        candidate = ipaddress.ip_network((cursor, prefix))
        result.append(analyze_subnet(str(candidate)))
        cursor += block_size

    return result
