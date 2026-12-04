"""Application controller: process scanning, system protection, hashing, and enforcement."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

import psutil

from agent.core.logger import get_logger

logger = get_logger("app_controller")

# Tiến trình hệ thống Windows và chính OpenGuard Kids — TUYỆT ĐỐI KHÔNG BAO GIỜ KILL
CRITICAL_SYSTEM_PROCESSES = frozenset(
    {
        "system",
        "system idle process",
        "registry",
        "smss.exe",
        "csrss.exe",
        "wininit.exe",
        "services.exe",
        "lsass.exe",
        "lsm.exe",
        "svchost.exe",
        "winlogon.exe",
        "fontdrvhost.exe",
        "dwm.exe",
        "explorer.exe",
        "sihost.exe",
        "taskhostw.exe",
        "runtimebroker.exe",
        "conhost.exe",
        "ctfmon.exe",
        "audiodg.exe",
        "spoolsv.exe",
        "searchindexer.exe",
        "openguardkidsagent.exe",
        "ogkagent.exe",
        "ogkagenttray.exe",
    }
)


@dataclass
class RunningApp:
    pid: int
    name: str
    exe_path: Optional[str]


def is_protected_process(app: RunningApp) -> bool:
    """Return True if process is a protected Windows core process or the Agent itself."""
    if app.pid in (0, 4) or app.pid == os.getpid():
        return True
    return (app.name or "").strip().lower() in CRITICAL_SYSTEM_PROCESSES


def scan_running_processes() -> list[RunningApp]:
    """Enumerate running OS processes safely, skipping AccessDenied/NoSuchProcess."""
    apps: list[RunningApp] = []
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        try:
            info = proc.info
            apps.append(
                RunningApp(
                    pid=int(info["pid"]),
                    name=info.get("name") or "",
                    exe_path=info.get("exe"),
                )
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return apps
