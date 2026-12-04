"""Transparent VPN/Proxy bypass detection monitor and Windows Firewall drop logger (OGK-105)."""

from __future__ import annotations

import csv
import io
import os
import re
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass

from agent.core.firewall.rule_manager import default_netsh_runner
from agent.core.logger import get_logger

logger = get_logger("firewall.vpn_proxy_detect")

DEFAULT_PFIREWALL_LOG_PATH = os.path.join(
    os.environ.get("SystemRoot", r"C:\Windows"),
    "System32",
    "LogFiles",
    "Firewall",
    "pfirewall.log",
)

VPN_ADAPTER_KEYWORDS: tuple[str, ...] = (
    "wintun",
    "wireguard",
    "tap-windows",
    "openvpn",
    "tailscale",
    "nordlynx",
    "cloudflare warp",
    "protonvpn",
)

PROXY_PROCESS_NAMES: tuple[str, ...] = (
    "openvpn.exe",
    "wireguard.exe",
    "tailscaled.exe",
    "warp-svc.exe",
    "tor.exe",
    "proxifier.exe",
    "clash.exe",
    "v2ray.exe",
    "xray.exe",
)


@dataclass(frozen=True)
class BypassFinding:
    """Detected VPN adapter or proxy process finding (transparent alert, no rootkit)."""

    kind: str
    name: str
    details: str = ""


def parse_vpn_adapters_output(output: str) -> list[BypassFinding]:
    """Parse ``netsh interface show interface`` output for active VPN adapters."""
    findings: list[BypassFinding] = []
    seen: set[str] = set()
    for line in output.splitlines():
        lowered = line.lower()
        is_connected = bool(
            re.search(r"\bconnected\b", lowered)
            or ("đã kết nối" in lowered and "ngắt" not in lowered)
        )
        if not is_connected:
            continue
        for kw in VPN_ADAPTER_KEYWORDS:
            if kw in lowered:
                parts = line.split()
                adapter_name = " ".join(parts[3:]) if len(parts) >= 4 else line.strip()
                if adapter_name not in seen:
                    seen.add(adapter_name)
                    findings.append(
                        BypassFinding(
                            kind="vpn_adapter",
                            name=adapter_name,
                            details=f"matched:{kw}",
                        )
                    )
                break
    return findings


def scan_vpn_adapters(
    runner: Callable[[list[str]], tuple[int, str, str]] = default_netsh_runner,
) -> list[BypassFinding]:
    """Inspect active network interfaces for VPN virtual adapters (Wintun/WireGuard/etc)."""
    rc, out, _err = runner(["interface", "show", "interface"])
    if rc != 0:
        return []
    return parse_vpn_adapters_output(out)


def parse_proxy_process_names(process_names: list[str]) -> list[BypassFinding]:
    """Filter running process image names against known VPN/Proxy clients."""
    findings: list[BypassFinding] = []
    seen: set[str] = set()
    known = set(PROXY_PROCESS_NAMES)
    for proc_name in process_names:
        norm = proc_name.strip().lower()
        if norm in known and norm not in seen:
            seen.add(norm)
            findings.append(BypassFinding(kind="proxy_process", name=norm, details="running"))
    return findings


def scan_proxy_processes() -> list[BypassFinding]:
    """Inspect running Windows processes using ``tasklist /FO CSV /NH``."""
    try:
        proc = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except OSError as exc:
        logger.debug("tasklist loi khi quet proxy process: %s", exc)
        return []

    names: list[str] = []
    for row in csv.reader(io.StringIO(proc.stdout or "")):
        if row:
            names.append(row[0])
    return parse_proxy_process_names(names)


def scan_bypass_attempts(
    runner: Callable[[list[str]], tuple[int, str, str]] = default_netsh_runner,
) -> list[BypassFinding]:
    """Scan both VPN network adapters and proxy processes."""
    return scan_vpn_adapters(runner=runner) + scan_proxy_processes()


class VpnProxyMonitor:
    """Periodically polls VPN adapters & proxy processes, notifying only on new detections."""

    def __init__(
        self,
        on_detect: Callable[[list[BypassFinding]], None],
        interval_sec: float = 15.0,
        scanner: Callable[[], list[BypassFinding]] = scan_bypass_attempts,
    ) -> None:
        self.on_detect = on_detect
        self.interval_sec = float(interval_sec)
        self._scanner = scanner
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_keys: set[tuple[str, str]] = set()

    def scan_once(self) -> list[BypassFinding]:
        findings = self._scanner()
        current_keys = {(f.kind, f.name) for f in findings}
        new_findings = [f for f in findings if (f.kind, f.name) not in self._last_keys]
        self._last_keys = current_keys
        if new_findings:
            self.on_detect(new_findings)
        return new_findings

    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="VpnProxyMonitor")
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.scan_once()
            except Exception as exc:
                logger.warning("VpnProxyMonitor loi: %s", exc)
            self._stop_event.wait(self.interval_sec)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)


def enable_firewall_drop_logging(
    runner: Callable[[list[str]], tuple[int, str, str]] = default_netsh_runner,
    log_path: str = DEFAULT_PFIREWALL_LOG_PATH,
    max_size_kb: int = 4096,
) -> bool:
    """Enable Windows Firewall droppedconnections logging into ``pfirewall.log``."""
    cmds = [
        ["advfirewall", "set", "allprofiles", "logging", "droppedconnections", "enable"],
        ["advfirewall", "set", "allprofiles", "logging", "filename", log_path],
        ["advfirewall", "set", "allprofiles", "logging", "maxfilesize", str(int(max_size_kb))],
    ]
    for cmd in cmds:
        rc, _out, err = runner(cmd)
        if rc != 0:
            logger.warning("Khong the bat Windows Firewall drop logging: %s", err.strip())
            return False
    return True


def disable_firewall_drop_logging(
    runner: Callable[[list[str]], tuple[int, str, str]] = default_netsh_runner,
) -> bool:
    """Disable Windows Firewall droppedconnections logging."""
    rc, _out, _err = runner(
        ["advfirewall", "set", "allprofiles", "logging", "droppedconnections", "disable"]
    )
    return rc == 0


def parse_pfirewall_drop_lines(
    text: str,
    dst_ports: tuple[int, ...] = (53, 853, 443),
) -> list[dict[str, str | int]]:
    """Parse DROP entries from ``pfirewall.log`` matching DNS/DoT/DoH destination ports."""
    target_ports = {int(p) for p in dst_ports}
    records: list[dict[str, str | int]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        # Standard W3C pfirewall.log fields:
        # date(0) time(1) action(2) protocol(3) src-ip(4) dst-ip(5) src-port(6) dst-port(7) ...
        if len(parts) < 8 or parts[2].upper() != "DROP":
            continue
        try:
            dst_port = int(parts[7])
        except ValueError:
            continue
        if dst_port not in target_ports:
            continue
        records.append(
            {
                "timestamp": f"{parts[0]} {parts[1]}",
                "action": "DROP",
                "protocol": parts[3],
                "src_ip": parts[4],
                "dst_ip": parts[5],
                "dst_port": dst_port,
            }
        )
    return records


def read_recent_dropped_dns_logs(
    log_path: str = DEFAULT_PFIREWALL_LOG_PATH,
    limit: int = 50,
) -> list[dict[str, str | int]]:
    """Read up to ``limit`` most recent DNS/DoT/DoH DROP records from ``pfirewall.log``."""
    if not os.path.exists(log_path):
        return []
    try:
        with open(log_path, encoding="utf-8", errors="ignore") as f:
            records = parse_pfirewall_drop_lines(f.read())
    except OSError:
        return []
    return records[-max(1, int(limit)) :]
