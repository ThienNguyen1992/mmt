"""Local L2/L3/L4 network diagnostics (ARP, ICMP Ping, Gateway, Server TCP) (OGK-095)."""

from __future__ import annotations

import re
import socket
import subprocess
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from shared.network_constants import HTTPS_API_PORT, LOOPBACK_IP

from agent.core.config import load_config

_ROUTE_ZERO_RE = re.compile(
    r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d{1,3}(?:\.\d{1,3}){3})\s+\S+\s+\d+\s*$",
    re.MULTILINE,
)
_IPCONFIG_GW_RE = re.compile(
    r"(?:Default Gateway|Cổng mặc định)[^:\n]*:\s*(\d{1,3}(?:\.\d{1,3}){3})",
    re.IGNORECASE,
)
_PING_LOSS_RE = re.compile(r"\((\d+)\s*%\s*(?:loss|mất)", re.IGNORECASE)
_PING_AVG_RE = re.compile(r"(?:Average|Trung bình)\s*=\s*(\d+)\s*ms", re.IGNORECASE)
_PING_RCVD_RE = re.compile(r"(?:Received|Đã nhận)\s*=\s*(\d+)", re.IGNORECASE)
_ARP_ENTRY_RE = re.compile(
    r"^\s*(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5})\s+(\S+)\s*$"
)


def parse_default_gateway_from_route(output: str) -> str | None:
    """Extract default gateway IPv4 from ``route print 0.0.0.0`` or ``ipconfig`` output."""
    match = _ROUTE_ZERO_RE.search(output)
    if match:
        return match.group(1)
    ipcfg_match = _IPCONFIG_GW_RE.search(output)
    if ipcfg_match:
        return ipcfg_match.group(1)
    return None


def get_default_gateway_ip() -> str | None:
    """Detect the active default gateway dynamically on Windows."""
    proc = subprocess.run(
        ["route", "print", "0.0.0.0"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        check=False,
    )
    gw = parse_default_gateway_from_route(proc.stdout)
    if gw:
        return gw
    ipcfg = subprocess.run(
        ["ipconfig"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        check=False,
    )
    return parse_default_gateway_from_route(ipcfg.stdout)


def parse_ping_output(text: str) -> dict[str, Any]:
    """Parse English or Vietnamese Windows ``ping`` output into reachable/loss/avg_ms."""
    loss_match = _PING_LOSS_RE.search(text)
    avg_match = _PING_AVG_RE.search(text)
    rcvd_match = _PING_RCVD_RE.search(text)

    loss_pct = float(loss_match.group(1)) if loss_match else None
    avg_ms = float(avg_match.group(1)) if avg_match else None
    received = int(rcvd_match.group(1)) if rcvd_match else None

    if received is not None:
        reachable = received > 0
    elif loss_pct is not None:
        reachable = loss_pct < 100.0
    else:
        reachable = avg_ms is not None

    return {
        "reachable": reachable,
        "loss_pct": loss_pct,
        "avg_ms": avg_ms,
    }


def ping_host(host: str, count: int = 1, timeout_ms: int = 500) -> dict[str, Any]:
    """Run ICMP ping to ``host`` and parse reachability, packet loss, and avg RTT."""
    proc = subprocess.run(
        ["ping", "-n", str(count), "-w", str(timeout_ms), host],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=max(2, int(count) + 1),
        check=False,
    )
    parsed = parse_ping_output(proc.stdout)
    parsed["host"] = host
    return parsed


def check_tcp_port(host: str, port: int, timeout_sec: float = 0.5) -> dict[str, Any]:
    """Verify L4 TCP reachability to ``(host, port)`` and measure connect latency."""
    start = time.perf_counter()
    try:
        with socket.create_connection((host, int(port)), timeout=timeout_sec):
            rtt_ms = (time.perf_counter() - start) * 1000.0
        return {
            "host": host,
            "port": int(port),
            "reachable": True,
            "rtt_ms": round(rtt_ms, 2),
            "error": None,
        }
    except OSError as exc:
        return {
            "host": host,
            "port": int(port),
            "reachable": False,
            "rtt_ms": None,
            "error": str(exc),
        }


def parse_arp_table(output: str) -> list[dict[str, str]]:
    """Parse Windows ``arp -a`` output into IP, MAC, and entry type dicts."""
    entries: list[dict[str, str]] = []
    for line in output.splitlines():
        match = _ARP_ENTRY_RE.match(line)
        if match:
            entries.append(
                {
                    "ip": match.group(1),
                    "mac": match.group(2).lower(),
                    "type": match.group(3).lower(),
                }
            )
    return entries


def get_arp_table() -> list[dict[str, str]]:
    """Read local L2 ARP neighbor cache via ``arp -a``."""
    proc = subprocess.run(
        ["arp", "-a"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        check=False,
    )
    return parse_arp_table(proc.stdout)


def classify_connectivity(gateway_ok: bool, internet_ok: bool, server_ok: bool) -> str:
    """Classify overall fault domain from L3/L4 diagnostic probes."""
    if not gateway_ok:
        return "lan_down"
    if not internet_ok:
        return "wan_down"
    if not server_ok:
        return "server_down"
    return "healthy"


def _resolve_server_target(
    server_host: str | None,
    server_port: int | None,
) -> tuple[str, int]:
    if server_host is not None and server_port is not None:
        return server_host, int(server_port)
    try:
        cfg = load_config()
    except OSError:
        cfg = {}
    host = server_host or str(cfg.get("server_host") or LOOPBACK_IP)
    port = int(server_port if server_port is not None else cfg.get("server_port") or HTTPS_API_PORT)
    return host, port


def run_full_diagnostics(
    server_host: str | None = None,
    server_port: int | None = None,
    gateway_fn: Callable[[], str | None] = get_default_gateway_ip,
    ping_fn: Callable[[str], dict[str, Any]] = ping_host,
    tcp_fn: Callable[[str, int], dict[str, Any]] = check_tcp_port,
    arp_fn: Callable[[], list[dict[str, str]]] = get_arp_table,
) -> dict[str, Any]:
    """Run Gateway ICMP, WAN ICMP, Server TCP, and ARP table diagnostics concurrently."""
    host, port = _resolve_server_target(server_host, server_port)
    gateway_ip = gateway_fn()

    with ThreadPoolExecutor(max_workers=4) as pool:
        gw_fut = pool.submit(ping_fn, gateway_ip) if gateway_ip else None
        wan_fut = pool.submit(ping_fn, "8.8.8.8")
        srv_fut = pool.submit(tcp_fn, host, port)
        arp_fut = pool.submit(arp_fn)

        gateway_probe = (
            gw_fut.result()
            if gw_fut is not None
            else {"host": None, "reachable": False, "loss_pct": 100.0, "avg_ms": None}
        )
        internet_probe = wan_fut.result()
        server_probe = srv_fut.result()
        arp_entries = arp_fut.result()

    status = classify_connectivity(
        gateway_ok=bool(gateway_probe.get("reachable")),
        internet_ok=bool(internet_probe.get("reachable")),
        server_ok=bool(server_probe.get("reachable")),
    )
    return {
        "status": status,
        "gateway_ip": gateway_ip,
        "gateway_probe": gateway_probe,
        "internet_probe": internet_probe,
        "server_probe": server_probe,
        "arp_entries": arp_entries,
    }
