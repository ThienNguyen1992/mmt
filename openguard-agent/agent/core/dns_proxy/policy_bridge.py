"""Bridge between DNSProxyServer and AgentRuntime (FailMode, 7x48 schedule, eTLD+1 debounce)."""

from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Any, Callable

from shared.schedule_utils import is_allowed_now

from agent.core.dns_proxy.domain_matcher import extract_registrable_domain
from agent.core.event_queue import enqueue_event

QUERY_DEBOUNCE_SEC = 60.0
BLOCK_DEBOUNCE_SEC = 15.0


class DNSPolicyBridge:
    """Connects runtime policy/FailMode/schedule and debounced logging to DNSProxyServer."""

    def __init__(
        self,
        runtime: Any,
        query_debounce_sec: float = QUERY_DEBOUNCE_SEC,
        block_debounce_sec: float = BLOCK_DEBOUNCE_SEC,
        mono_fn: Callable[[], float] | None = None,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self.runtime = runtime
        self.query_debounce_sec = float(query_debounce_sec)
        self.block_debounce_sec = float(block_debounce_sec)
        self._mono_fn = mono_fn or time.monotonic
        self._now_fn = now_fn or datetime.now
        self._last_allowed: dict[str, float] = {}
        self._last_blocked: dict[str, float] = {}
        self._lock = threading.Lock()

    def get_effective_policy(self) -> dict[str, Any]:
        return self.runtime.get_effective_policy() or {}

    def is_locked(self) -> bool:
        if callable(getattr(self.runtime, "is_locked", None)) and self.runtime.is_locked():
            return True
        eff = self.get_effective_policy()
        content = eff.get("policy") if isinstance(eff.get("policy"), dict) else eff
        schedule = content.get("weekly_schedule")
        if isinstance(schedule, str) and len(schedule) == 336:
            return not is_allowed_now(schedule, self._now_fn())
        return False

    def _policy_id(self) -> str | None:
        enforcer = getattr(self.runtime, "enforcer", None)
        if enforcer is not None and callable(getattr(enforcer, "get_current_policy_id", None)):
            pid = enforcer.get_current_policy_id()
            return str(pid) if pid else None
        return None

    def _should_log(self, cache: dict[str, float], key: str, window_sec: float) -> bool:
        now = float(self._mono_fn())
        with self._lock:
            prev = cache.get(key)
            if prev is None or (now - prev) >= window_sec:
                cache[key] = now
                return True
            return False

    def record_domain_query(self, domain: str) -> bool:
        etld1 = extract_registrable_domain(domain)
        if not etld1 or not self._should_log(self._last_allowed, etld1, self.query_debounce_sec):
            return False
        enqueue_event(
            event_type="domain_query",
            subject=etld1,
            policy_id=self._policy_id(),
            device_id=getattr(self.runtime, "device_id", None),
            child_id=getattr(self.runtime, "child_id", None),
        )
        return True

    def record_blocked_domain(self, domain: str) -> bool:
        etld1 = extract_registrable_domain(domain)
        if not etld1 or not self._should_log(self._last_blocked, etld1, self.block_debounce_sec):
            return False
        enqueue_event(
            event_type="blocked_domain",
            subject=etld1,
            policy_id=self._policy_id(),
            device_id=getattr(self.runtime, "device_id", None),
            child_id=getattr(self.runtime, "child_id", None),
        )
        return True
