"""Application controller: process scanning, system protection, hashing, and enforcement."""

from __future__ import annotations

import hashlib
import os
import threading
from dataclasses import dataclass
from typing import Optional

import psutil

from agent.core.config import load_config
from agent.core.event_queue import enqueue_event
from agent.core.foreground_app import AppSessionTracker
from agent.core.logger import get_logger
from agent.core.notifier import push_notification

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


_hash_cache: dict[str, tuple[int, int, str]] = {}
_hash_lock = threading.Lock()


def clear_hash_cache() -> None:
    """Clear the cached SHA-256 file digests."""
    with _hash_lock:
        _hash_cache.clear()


def compute_file_hash(path: Optional[str]) -> Optional[str]:
    """Compute SHA-256 digest of ``path`` using an ``(st_mtime_ns, st_size)`` cache."""
    if not path:
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None

    with _hash_lock:
        cached = _hash_cache.get(path)
        if cached and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
            return cached[2]

    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
    except OSError:
        return None

    digest = h.hexdigest().lower()
    with _hash_lock:
        _hash_cache[path] = (st.st_mtime_ns, st.st_size, digest)
    return digest


def evaluate_app(app: RunningApp, app_rules: dict) -> tuple[str, Optional[str], str]:
    """Evaluate an app against policy rules with priority ``hash > path > name``."""
    if is_protected_process(app):
        return "allow", "other", "system_protected"

    mode = str(app_rules.get("mode", "blacklist")).lower()
    rules = app_rules.get("rules") or []
    default_action = "block" if mode == "whitelist" else "allow"

    name_lower = (app.name or "").strip().lower()
    path_lower = (app.exe_path or "").strip().lower()
    has_hash_rule = any(r.get("match_type") == "hash" for r in rules)
    file_hash = compute_file_hash(app.exe_path) if has_hash_rule else None

    for match_type in ("hash", "path", "name"):
        for rule in rules:
            if rule.get("match_type") != match_type:
                continue
            value = str(rule.get("value", "")).strip().lower()
            if not value:
                continue
            matched = (
                (match_type == "hash" and file_hash is not None and file_hash == value)
                or (match_type == "path" and path_lower == value)
                or (match_type == "name" and name_lower == value)
            )
            if matched:
                action = str(rule.get("action", "allow")).lower()
                reason = f"rule_{match_type}_{action}"
                return action, str(rule.get("group") or "other"), reason

    reason = "whitelist_not_listed" if default_action == "block" else "default_allow"
    return default_action, "other", reason


def terminate_process(pid: int, grace_timeout: float = 2.0) -> bool:
    """Gracefully terminate ``pid``, escalating to force-kill on timeout."""
    if pid in (0, 4) or pid == os.getpid():
        logger.error("Từ chối kill tiến trình được bảo vệ PID=%s", pid)
        return False
    try:
        p = psutil.Process(pid)
        p.terminate()
        try:
            p.wait(timeout=grace_timeout)
        except psutil.TimeoutExpired:
            p.kill()
            p.wait(timeout=grace_timeout)
        return True
    except psutil.NoSuchProcess:
        return True
    except psutil.AccessDenied as exc:
        logger.warning("Không đủ quyền terminate PID %s: %s", pid, exc)
        return False


class AppController:
    """Enforces policy app rules and exhausted group budgets against running apps."""

    def __init__(
        self,
        enforcer,
        screen_time_counter=None,
        on_block_event=None,
    ) -> None:
        self.enforcer = enforcer
        self.screen_time_counter = screen_time_counter
        self.on_block_event = on_block_event
        self._already_notified: set[int] = set()

    def _get_policy_content_and_id(self) -> tuple[dict, str | None]:
        get_eff_fn = getattr(self.enforcer, "get_effective_policy", None)
        if callable(get_eff_fn):
            raw = get_eff_fn() or {}
        else:
            raw = self.enforcer.get_content() or {}
        if isinstance(raw.get("policy"), dict):
            content = raw["policy"]
        else:
            content = raw
        policy_id = None
        enforcer_obj = getattr(self.enforcer, "enforcer", self.enforcer)
        get_pid_fn = getattr(enforcer_obj, "get_current_policy_id", None)
        if callable(get_pid_fn):
            pid_val = get_pid_fn()
            policy_id = str(pid_val) if pid_val else None
        elif content.get("policy_id"):
            policy_id = str(content["policy_id"])
        return content, policy_id

    def enforce_once(self) -> list[RunningApp]:
        """Scan processes once, terminate violations, and emit NT4 alerts + events."""
        content, policy_id = self._get_policy_content_and_id()
        app_rules = content.get("app_rules") or {
            "mode": "blacklist",
            "rules": [],
            "group_quotas_min": {},
        }

        blocked: list[RunningApp] = []
        for app in scan_running_processes():
            action, group, reason = evaluate_app(app, app_rules)

            if action == "allow" and group and self.screen_time_counter is not None:
                rem = self.screen_time_counter.get_group_remaining_sec(group)
                if rem is not None and rem <= 0:
                    action = "block"
                    reason = f"group_quota_exhausted:{group}"

            if action == "block":
                if terminate_process(app.pid):
                    blocked.append(app)
                    if app.pid not in self._already_notified:
                        self._already_notified.add(app.pid)
                        self._notify_child(app, reason)
                        cfg = load_config()
                        enqueue_event(
                            event_type="blocked_app",
                            subject=app.name,
                            policy_id=policy_id,
                            device_id=cfg.get("device_id") or None,
                            child_id=cfg.get("child_id") or None,
                        )
                        if self.on_block_event:
                            self.on_block_event(app, group, reason)

        self._cleanup_notified_cache()
        return blocked

    @staticmethod
    def _notify_child(app: RunningApp, reason: str) -> None:
        human_reason = (
            "Đã hết thời gian dành cho nhóm ứng dụng này hôm nay."
            if reason.startswith("group_quota_exhausted")
            else "Ứng dụng nằm trong danh sách hạn chế do Phụ huynh cài đặt."
        )
        push_notification(
            "blocked_app",
            {
                "app_name": app.name,
                "reason": human_reason,
                "rule_owner": "Phụ huynh",
                "message": (
                    f"Ứng dụng '{app.name}' đã được đóng.\n"
                    f"Lý do: {human_reason}\n"
                    "Người đặt luật: Phụ huynh."
                ),
            },
        )

    def _cleanup_notified_cache(self) -> None:
        try:
            alive = {p.pid for p in psutil.process_iter(["pid"])}
            self._already_notified &= alive
        except Exception:
            pass


class AppControllerWorker:
    """Background worker enforcing app rules & tracking foreground sessions every 3s."""

    def __init__(self, runtime, interval_sec: float = 3.0) -> None:
        self.runtime = runtime
        self.interval_sec = float(interval_sec)
        self.controller = AppController(
            enforcer=runtime,
            screen_time_counter=getattr(runtime, "screen_time", None),
        )
        self.session_tracker = AppSessionTracker(
            device_id=getattr(runtime, "device_id", None),
            child_id=getattr(runtime, "child_id", "unknown"),
            enforcer=getattr(runtime, "enforcer", runtime),
        )
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def step(self) -> None:
        self.controller.screen_time_counter = getattr(self.runtime, "screen_time", None)
        self.controller.enforce_once()
        if getattr(self.runtime, "is_locked", lambda: False)():
            self.session_tracker.flush()
        else:
            self.session_tracker.update_from_foreground(
                getattr(self.runtime, "_user_fg_process", None)
            )

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="app-controller-worker", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self.session_tracker.flush()

    def _run_loop(self) -> None:
        while not self._stop_event.wait(self.interval_sec):
            try:
                self.step()
            except Exception as exc:
                logger.warning("AppControllerWorker step lỗi: %s", exc)
