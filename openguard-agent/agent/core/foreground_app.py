"""Foreground process inspection and mapping to policy app groups."""

from __future__ import annotations

import os
import sys
import time
from typing import Any, Callable


def get_foreground_process_name() -> str | None:
    """Return lowercase executable name of the foreground window (e.g. 'chrome.exe')."""
    if sys.platform != "win32":
        return None
    try:
        import psutil
        import win32gui
        import win32process

        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return None
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if not pid or pid <= 0:
            return None
        proc = psutil.Process(pid)
        return proc.name().lower()
    except Exception:
        return None


def _extract_content(policy_or_enforcer: dict[str, Any] | Any) -> dict[str, Any]:
    if isinstance(policy_or_enforcer, dict):
        if isinstance(policy_or_enforcer.get("policy"), dict):
            return policy_or_enforcer["policy"]
        return policy_or_enforcer
    get_content_fn = getattr(policy_or_enforcer, "get_content", None)
    if callable(get_content_fn):
        return get_content_fn() or {}
    return {}


def get_foreground_app_group(
    policy_or_enforcer: dict[str, Any] | Any,
    override_process_name: str | None = None,
) -> tuple[str | None, str | None]:
    """Return ``(process_name, group)`` for the current foreground app."""
    proc_name = override_process_name or get_foreground_process_name()
    if not proc_name:
        return None, None

    proc_lower = proc_name.strip().lower()
    proc_base = os.path.basename(proc_lower)
    proc_stem = proc_base[:-4] if proc_base.endswith(".exe") else proc_base

    content = _extract_content(policy_or_enforcer)
    app_rules = content.get("app_rules") or {}
    rules = app_rules.get("rules") or []

    for rule in rules:
        if not isinstance(rule, dict):
            continue
        match_type = str(rule.get("match_type", "name")).lower()
        val = str(rule.get("value", "")).strip().lower()
        if not val:
            continue
        val_stem = val[:-4] if val.endswith(".exe") else val

        matched = False
        if match_type == "name":
            matched = proc_base == val or proc_stem == val_stem
        elif match_type == "path":
            matched = val in proc_lower
        elif match_type == "hash":
            matched = proc_lower == val

        if matched:
            return proc_base, str(rule.get("group") or "other")

    return proc_base, "other"


class AppSessionTracker:
    """Emits paired ``app_start`` and ``app_stop`` events with exact foreground duration."""

    def __init__(
        self,
        device_id: str | None,
        child_id: str | None,
        enforcer: Any,
        enqueue_fn: Callable[..., Any] | None = None,
        mono_fn: Callable[[], float] | None = None,
    ) -> None:
        self.device_id = device_id
        self.child_id = child_id
        self.enforcer = enforcer
        if enqueue_fn is None:
            from agent.core.event_queue import enqueue_event

            self.enqueue_fn = enqueue_event
        else:
            self.enqueue_fn = enqueue_fn
        self._mono_fn = mono_fn or time.monotonic
        self._current_app: str | None = None
        self._started_mono: float = 0.0

    def _policy_id(self) -> str | None:
        fn = getattr(self.enforcer, "get_current_policy_id", None)
        if callable(fn):
            val = fn()
            return str(val) if val else None
        return None

    def update(self, current_process: str | None) -> None:
        proc = os.path.basename(current_process.strip().lower()) if current_process else None
        if proc == self._current_app:
            return
        now = float(self._mono_fn())
        policy_id = self._policy_id()

        if self._current_app is not None:
            dur = max(1, int(round(now - self._started_mono)))
            self.enqueue_fn(
                event_type="app_stop",
                subject=self._current_app,
                duration_sec=dur,
                policy_id=policy_id,
                device_id=self.device_id,
                child_id=self.child_id,
            )

        self._current_app = proc
        if proc is not None:
            self._started_mono = now
            self.enqueue_fn(
                event_type="app_start",
                subject=proc,
                duration_sec=0,
                policy_id=policy_id,
                device_id=self.device_id,
                child_id=self.child_id,
            )

    def update_from_foreground(self, override_process_name: str | None = None) -> None:
        proc = override_process_name or get_foreground_process_name()
        self.update(proc)

    def flush(self) -> None:
        self.update(None)
