"""Windows hosts file tamper detection and override scanner (OGK-104)."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass

DEFAULT_HOSTS_PATH = os.path.join(
    os.environ.get("SystemRoot", r"C:\Windows"),
    "System32",
    "drivers",
    "etc",
    "hosts",
)
_ALLOWED_LOCAL_NAMES = frozenset({"localhost", "localhost.localdomain"})


@dataclass(frozen=True)
class HostsSuspiciousEntry:
    """Represents a non-localhost static hostname override in Windows hosts."""

    ip: str
    domain: str
    line_no: int


def compute_hosts_hash(path: str = DEFAULT_HOSTS_PATH) -> str | None:
    """Compute SHA-256 hex digest of ``hosts`` file, or None if missing."""
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def scan_hosts_overrides(path: str = DEFAULT_HOSTS_PATH) -> list[HostsSuspiciousEntry]:
    """Detect static domain overrides outside localhost inside the hosts file."""
    if not os.path.exists(path):
        return []
    findings: list[HostsSuspiciousEntry] = []
    with open(path, encoding="utf-8", errors="ignore") as f:
        for idx, raw in enumerate(f, start=1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            ip = parts[0]
            for dom in parts[1:]:
                norm_dom = dom.strip().lower()
                if norm_dom and norm_dom not in _ALLOWED_LOCAL_NAMES:
                    findings.append(HostsSuspiciousEntry(ip=ip, domain=norm_dom, line_no=idx))
    return findings


class HostsGuard:
    """Tracks hosts file SHA-256 baseline and non-localhost overrides."""

    def __init__(self, path: str = DEFAULT_HOSTS_PATH) -> None:
        self.path = path
        self.baseline_hash: str | None = compute_hosts_hash(path)

    def check_integrity(self) -> dict:
        current_hash = compute_hosts_hash(self.path)
        overrides = scan_hosts_overrides(self.path)
        hash_changed = (
            self.baseline_hash is not None
            and current_hash is not None
            and current_hash != self.baseline_hash
        )
        return {
            "tampered": bool(hash_changed or overrides),
            "hash_changed": hash_changed,
            "current_hash": current_hash,
            "overrides": overrides,
        }
