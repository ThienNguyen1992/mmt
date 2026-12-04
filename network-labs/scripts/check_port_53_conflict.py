"""Inspect local UDP port 53 conflicts on Windows (e.g., Dnscache / ICS) (OGK-094)."""

from __future__ import annotations

import csv
import io
import re
import subprocess
from typing import Any

from shared.network_constants import DNS_PROXY_PORT


def parse_netstat_udp_pids(output: str, port: int = DNS_PROXY_PORT) -> list[int]:
    """Extract unique PIDs bound to UDP :<port> from ``netstat -ano -p UDP`` output."""
    port_pattern = re.compile(rf"^\s*UDP\s+\S+:{int(port)}\s+\S+\s+(\d+)\s*$", re.IGNORECASE)
    pids: list[int] = []
    seen: set[int] = set()
    for line in output.splitlines():
        match = port_pattern.match(line)
        if not match:
            continue
        pid = int(match.group(1))
        if pid not in seen:
            seen.add(pid)
            pids.append(pid)
    return pids


def lookup_process_names(pids: list[int]) -> dict[int, str]:
    """Resolve Windows PIDs to image names using ``tasklist /FO CSV /NH``."""
    names: dict[int, str] = {}
    if not pids:
        return names
    proc = subprocess.run(
        ["tasklist", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    target = set(pids)
    reader = csv.reader(io.StringIO(proc.stdout))
    for row in reader:
        if len(row) < 2:
            continue
        try:
            pid = int(row[1].strip())
        except ValueError:
            continue
        if pid in target:
            names[pid] = row[0].strip()
    return names


def check_port_conflict(port: int = DNS_PROXY_PORT) -> dict[str, Any]:
    """Check whether any local process currently holds UDP ``port`` (default 53)."""
    proc = subprocess.run(
        ["netstat", "-ano", "-p", "UDP"],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    pids = parse_netstat_udp_pids(proc.stdout, port=port)
    processes = lookup_process_names(pids) if pids else {}
    return {
        "port": int(port),
        "protocol": "UDP",
        "has_conflict": bool(pids),
        "pids": pids,
        "processes": processes,
        "dnscache_note": (
            "Windows DNS Client (Dnscache) or Internet Connection Sharing may bind port 53; "
            "bind Agent DNS Proxy specifically to 127.0.0.1:53 or adjust interface binding."
        ),
    }


def main() -> int:
    result = check_port_conflict()
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
