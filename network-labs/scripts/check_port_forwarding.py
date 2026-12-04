"""Check TCP reachability / NAT & Port Forwarding status to Server :8443 (OGK-111)."""

from __future__ import annotations

import argparse
import ipaddress
import socket
import time
from typing import Any

from shared.network_constants import HTTPS_API_PORT, LOOPBACK_IP

_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")


def is_private_or_loopback(ip_str: str) -> bool:
    """Return True for RFC 1918 private, loopback, link-local, or CGNAT (100.64/10) IPs."""
    addr = ipaddress.ip_address(ip_str)
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or (addr.version == 4 and addr in _CGNAT_NET)
    )


def check_tcp_reachability(
    host: str,
    port: int = HTTPS_API_PORT,
    timeout_sec: float = 3.0,
) -> dict[str, Any]:
    """Resolve ``host`` and verify TCP connect reachability on ``port`` with RTT."""
    resolved_ip: str | None = None
    try:
        resolved_ip = socket.gethostbyname(host)
    except OSError:
        resolved_ip = None

    scope = (
        "private_or_loopback"
        if resolved_ip and is_private_or_loopback(resolved_ip)
        else ("public" if resolved_ip else "unresolved")
    )

    start = time.perf_counter()
    try:
        with socket.create_connection((host, int(port)), timeout=timeout_sec):
            rtt_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return {
            "host": host,
            "resolved_ip": resolved_ip,
            "address_scope": scope,
            "port": int(port),
            "reachable": True,
            "rtt_ms": rtt_ms,
            "error": None,
        }
    except OSError as exc:
        return {
            "host": host,
            "resolved_ip": resolved_ip,
            "address_scope": scope,
            "port": int(port),
            "reachable": False,
            "rtt_ms": None,
            "error": str(exc),
        }


def format_reachability_report(result: dict[str, Any]) -> str:
    """Format diagnostic summary line for CLI output."""
    status = (
        "OPEN / REACHABLE" if result["reachable"] else f"CLOSED / UNREACHABLE ({result['error']})"
    )
    return (
        f"Target {result['host']}:{result['port']} "
        f"(ip={result['resolved_ip']}, scope={result['address_scope']}) -> {status}, "
        f"rtt_ms={result['rtt_ms']}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check Server :8443 NAT/Port Forwarding reachability"
    )
    parser.add_argument("--host", default=LOOPBACK_IP, help="Target server IP or hostname")
    parser.add_argument("--port", type=int, default=HTTPS_API_PORT, help="Target TCP port")
    parser.add_argument("--timeout", type=float, default=3.0, help="TCP timeout seconds")
    args = parser.parse_args()

    res = check_tcp_reachability(args.host, port=args.port, timeout_sec=args.timeout)
    print(format_reachability_report(res))
    return 0 if res["reachable"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
