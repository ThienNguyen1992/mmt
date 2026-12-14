"""Hố đen DNS trả về NXDOMAIN và đẩy thông báo minh bạch NT4 có debounce 15 giây."""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from agent.core.dns_proxy.dns_packet import DNSMessage, build_nxdomain_response
from agent.core.dns_proxy.domain_matcher import extract_registrable_domain
from agent.core.notifier import push_notification

# Thời gian tối thiểu (giây) giữa 2 thông báo pop-up NT4 cho cùng một tên miền bị chặn.
NOTIFY_DEBOUNCE_SEC = 15.0


def _humanize_block_reason(category: Optional[str], reason: str) -> str:
    """Chuyển đổi mã nhóm và mã lý do chặn thành câu giải thích tiếng Việt dễ hiểu.

    Ví dụ Input: category="social_media", reason="category_blocked"
    Ví dụ Output: "Thuộc nhóm 'Mạng xã hội' đang bị chặn."
    """
    if reason == "device_locked":
        return "Device is locked (time limit reached or outside allowed schedule)."
    if reason == "custom_blocked":
        return "Domain is on the Parent's custom blocklist."
    cat_labels = {
        "social_media": "Social Media",
        "gaming": "Online Gaming",
        "inappropriate": "Inappropriate Content",
        "entertainment": "Entertainment",
        "uncategorized": "Uncategorized Website",
    }
    label = cat_labels.get(category or "", category or "Restricted")
    return f"Category '{label}' is blocked."


class DomainSinkhole:
    """Tạo gói tin phản hồi DNS NXDOMAIN theo RFC 1035 và gửi thông báo NT4 có debounce."""

    def __init__(
        self,
        debounce_sec: float = NOTIFY_DEBOUNCE_SEC,
        mono_fn: Callable[[], float] | None = None,
    ) -> None:
        """Khởi tạo bộ sinkhole DNS với cửa sổ debounce thông báo và đồng hồ monotonic.

        Ví dụ Input: debounce_sec=15.0
        Ví dụ Output: DomainSinkhole(debounce_sec=15.0, ...)
        """
        self.debounce_sec = float(debounce_sec)
        self._mono_fn = mono_fn or time.monotonic
        self._last_notified: dict[str, float] = {}
        self._lock = threading.Lock()

    def build_response_and_notify(
        self,
        query: DNSMessage,
        category: Optional[str],
        reason: str,
        custom_reason: Optional[str] = None,
    ) -> bytes:
        """Tạo gói tin DNS NXDOMAIN và đẩy cảnh báo NT4 (nếu qua ngưỡng debounce).

        Ví dụ Input: query=DNSMessage(..., qname="www.facebook.com"), category="social_media",
                     reason="category_blocked", custom_reason="Không vào giờ học"
        Ví dụ Output: b"\\x124\\x81\\x83..." (gói NXDOMAIN chuẩn RFC 1035)
        """
        domain_key = extract_registrable_domain(query.qname)
        now = float(self._mono_fn())
        should_notify = False
        with self._lock:
            prev = self._last_notified.get(domain_key)
            if prev is None or (now - prev) >= self.debounce_sec:
                self._last_notified[domain_key] = now
                should_notify = True

        if should_notify:
            cleaned_custom = (custom_reason or "").strip() or None
            human_reason = cleaned_custom or _humanize_block_reason(category, reason)
            push_notification(
                "domain_blocked",
                {
                    "domain": domain_key,
                    "qname": query.qname,
                    "category": category or "uncategorized",
                    "reason": human_reason,
                    "custom_reason": cleaned_custom,
                    "rule_owner": "Parent",
                    "report_mistake_allowed": True,
                    "message": (
                        f"Website '{domain_key}' is blocked.\n"
                        f"Reason: {human_reason}\n"
                        "Rule set by Parent."
                    ),
                },
            )

        return build_nxdomain_response(query)
