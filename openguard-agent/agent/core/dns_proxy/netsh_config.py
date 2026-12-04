"""Windows DNS configuration, virtual-adapter filtering, and crash-safe DNS recovery."""

from __future__ import annotations

import json
import re
import socket
import subprocess

from agent.core.local_store import get_state, init_schema, set_state
from agent.core.logger import get_logger

logger = get_logger("dns.netsh_config")
LOCALHOST_DNS = "127.0.0.1"
LOCALHOST_DNS_V6 = "::1"
DNS_BACKUP_STATE_KEY = "dns_original_backup"
VIRTUAL_ADAPTER_KEYWORDS = (
    "loopback",
    "vethernet",
    "vmware",
    "virtualbox",
    "hyper-v",
    "wsl",
    "npcap",
    "tailscale",
    "wireguard",
)


def _is_virtual_adapter(name: str) -> bool:
    lowered = name.strip().lower()
    return any(kw in lowered for kw in VIRTUAL_ADAPTER_KEYWORDS)


def _run_netsh(args: list[str]) -> str:
    res = subprocess.run(
        ["netsh", *args],
        capture_output=True,
        text=True,
        timeout=10,
        encoding="utf-8",
        errors="ignore",
    )
    if res.returncode != 0:
        raise RuntimeError(f"netsh lỗi: {' '.join(args)} -> {res.stderr.strip() or res.stdout}")
    return res.stdout


def get_active_interface_name() -> str | None:
    """Select active Internet-facing NIC with a Default Gateway, ignoring virtual adapters."""
    try:
        ps = (
            "Get-NetIPConfiguration | "
            "Where-Object {$_.IPv4DefaultGateway -ne $null -and $_.NetAdapter.Status -eq 'Up'} | "
            "Select-Object -ExpandProperty InterfaceAlias"
        )
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            timeout=5,
            encoding="utf-8",
            errors="ignore",
        )
        for line in out.splitlines():
            alias = line.strip()
            if alias and not _is_virtual_adapter(alias):
                return alias
    except Exception:
        pass

    try:
        output = _run_netsh(["interface", "show", "interface"])
    except RuntimeError:
        return None
    for line in output.splitlines():
        if "Connected" in line and not _is_virtual_adapter(line):
            parts = line.split()
            if len(parts) >= 4:
                return " ".join(parts[3:])
    return None


def get_current_dns_servers(interface_name: str) -> list[str]:
    output = _run_netsh(["interface", "ip", "show", "dns", interface_name])
    return re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", output)


def save_original_dns_backup(interface_name: str, original_servers: list[str]) -> None:
    """Persist pre-proxy DNS servers once so a crash recovery never saves 127.0.0.1."""
    init_schema()
    existing = load_saved_dns_backup()
    if existing and existing.get("interface") == interface_name:
        return
    clean_servers = [ip for ip in original_servers if ip != LOCALHOST_DNS]
    payload = json.dumps({"interface": interface_name, "servers": clean_servers})
    set_state(DNS_BACKUP_STATE_KEY, payload)


def load_saved_dns_backup() -> dict | None:
    init_schema()
    raw = get_state(DNS_BACKUP_STATE_KEY, "")
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and data.get("interface"):
            return data
    except (ValueError, TypeError):
        return None
    return None


def clear_saved_dns_backup() -> None:
    init_schema()
    set_state(DNS_BACKUP_STATE_KEY, "")


def set_dns_to_localhost(interface_name: str) -> list[str]:
    """Back up original DNS, then point IPv4 DNS -> 127.0.0.1 and IPv6 DNS -> ::1."""
    current = get_current_dns_servers(interface_name)
    save_original_dns_backup(interface_name, current)

    _run_netsh(["interface", "ip", "set", "dns", interface_name, "static", LOCALHOST_DNS])
    try:
        _run_netsh(["interface", "ipv6", "set", "dnsservers", interface_name, "static", "::1"])
    except Exception:
        pass
    logger.info("Đã trỏ DNS interface '%s' về %s", interface_name, LOCALHOST_DNS)
    backup = load_saved_dns_backup()
    return (
        list(backup.get("servers", [])) if backup else [ip for ip in current if ip != LOCALHOST_DNS]
    )


def restore_dns(interface_name: str, original_servers: list[str]) -> None:
    """Restore interface IPv4 & IPv6 DNS settings and clear persisted backup."""
    try:
        _run_netsh(["interface", "ipv6", "set", "dnsservers", interface_name, "dhcp"])
    except Exception:
        pass

    clean = [ip for ip in original_servers if ip != LOCALHOST_DNS]
    if not clean:
        _run_netsh(["interface", "ip", "set", "dns", interface_name, "dhcp"])
    else:
        _run_netsh(["interface", "ip", "set", "dns", interface_name, "static", clean[0]])
        for idx, extra in enumerate(clean[1:], start=2):
            _run_netsh(["interface", "ip", "add", "dns", interface_name, extra, f"index={idx}"])
    clear_saved_dns_backup()
    logger.info("Đã khôi phục DNS gốc cho interface '%s': %s", interface_name, clean or ["dhcp"])


def recover_dns_from_backup_if_needed() -> bool:
    """Restore DNS if a previous crashed session left a saved backup in local_store."""
    backup = load_saved_dns_backup()
    if not backup:
        return False
    iface = str(backup["interface"])
    servers = [str(s) for s in backup.get("servers", [])]
    restore_dns(iface, servers)
    return True


def assert_dns_port_available(host: str = LOCALHOST_DNS, port: int = 53) -> None:
    """Verify UDP port binding succeeds or fail loudly with actionable context."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.bind((host, port))
        except OSError as exc:
            raise RuntimeError(
                f"Không thể bind DNS Proxy tại {host}:{port} — "
                f"cổng đang bị chiếm (kiểm tra dịch vụ Dnscache hoặc thiếu quyền Admin): {exc}"
            ) from exc
