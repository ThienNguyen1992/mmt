"""MTU, IPv4 fragmentation, and RFC 1035 / EDNS0 DNS UDP payload utilities (OGK-094)."""

from __future__ import annotations

ETH_MTU = 1500
IPV4_HEADER_BYTES = 20
UDP_HEADER_BYTES = 8
TCP_HEADER_BYTES = 20
DNS_UDP_MAX_BYTES = 512
EDNS0_UDP_MAX_BYTES = 4096


def max_udp_payload_no_frag(
    mtu: int = ETH_MTU,
    ip_header_bytes: int = IPV4_HEADER_BYTES,
    udp_header_bytes: int = UDP_HEADER_BYTES,
) -> int:
    """Return max UDP payload bytes fitting inside one Ethernet frame without fragmentation."""
    return max(0, int(mtu) - int(ip_header_bytes) - int(udp_header_bytes))


def will_fragment_ipv4(
    payload_bytes: int,
    mtu: int = ETH_MTU,
    transport_header_bytes: int = UDP_HEADER_BYTES,
    ip_header_bytes: int = IPV4_HEADER_BYTES,
) -> bool:
    """Return True if IPv4 packet (IP header + L4 header + payload) exceeds MTU."""
    total_ip_bytes = int(ip_header_bytes) + int(transport_header_bytes) + int(payload_bytes)
    return total_ip_bytes > int(mtu)


def should_truncate_dns_udp(
    message_bytes: int,
    max_udp_bytes: int = DNS_UDP_MAX_BYTES,
) -> bool:
    """Return True if a DNS wire message exceeds the UDP limit (requiring TC=1 + TCP fallback)."""
    return int(message_bytes) > int(max_udp_bytes)


def recommend_dns_transport(message_bytes: int, edns0: bool = False) -> str:
    """Recommend UDP or TCP fallback for a DNS response size."""
    limit = EDNS0_UDP_MAX_BYTES if edns0 else DNS_UDP_MAX_BYTES
    if should_truncate_dns_udp(message_bytes, max_udp_bytes=limit):
        return "TCP"
    return "UDP"
