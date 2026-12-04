"""NXDOMAIN DNS sinkhole and NT4 transparent notification with 15s debounce."""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from agent.core.dns_proxy.dns_packet import DNSMessage, build_nxdomain_response
from agent.core.dns_proxy.domain_matcher import extract_registrable_domain
from agent.core.notifier import push_notification

NOTIFY_DEBOUNCE_SEC = 15.0


def _humanize_block_reason(category: Optional[str], reason: str) -> str:
    if reason == "device_locked":
        return "Thiết bị đang bị khóa (hết thời gian hoặc ngoài khung giờ học tập)."
    if reason == "custom_blocked":
        return "Tên miền nằm trong danh sách chặn riêng của Phụ huynh."
    cat_labels = {
        "social_media": "Mạng xã hội",
        "gaming": "Trò chơi trực tuyến",
        "inappropriate": "Nội dung không phù hợp lứa tuổi",
        "entertainment": "Giải trí",
        "uncategorized": "Trang web chưa được phân loại",
    }
    label = cat_labels.get(category or "", category or "Hạn chế")
    return f"Thuộc nhóm '{label}' đang bị chặn."


class DomainSinkhole:
    """Produces RFC 1035 NXDOMAIN responses and debounced NT4 notifications."""

    def __init__(
        self,
        debounce_sec: float = NOTIFY_DEBOUNCE_SEC,
        mono_fn: Callable[[], float] | None = None,
    ) -> None:
        self.debounce_sec = float(debounce_sec)
        self._mono_fn = mono_fn or time.monotonic
        self._last_notified: dict[str, float] = {}
        self._lock = threading.Lock()

    def build_response_and_notify(
        self,
        query: DNSMessage,
        category: Optional[str],
        reason: str,
    ) -> bytes:
        """Return NXDOMAIN DNS wire packet and push debounced NT4 alert."""
        domain_key = extract_registrable_domain(query.qname)
        now = float(self._mono_fn())
        should_notify = False
        with self._lock:
            prev = self._last_notified.get(domain_key)
            if prev is None or (now - prev) >= self.debounce_sec:
                self._last_notified[domain_key] = now
                should_notify = True

        if should_notify:
            human_reason = _humanize_block_reason(category, reason)
            push_notification(
                "domain_blocked",
                {
                    "domain": domain_key,
                    "qname": query.qname,
                    "category": category or "uncategorized",
                    "reason": human_reason,
                    "rule_owner": "Phụ huynh",
                    "report_mistake_allowed": True,
                    "message": (
                        f"Trang '{domain_key}' đã bị chặn.\n"
                        f"Lý do: {human_reason}\n"
                        "Luật do Phụ huynh cài đặt."
                    ),
                },
            )

        return build_nxdomain_response(query)
