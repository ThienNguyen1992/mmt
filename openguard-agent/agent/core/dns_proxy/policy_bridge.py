"""Cầu nối giữa DNSProxyServer và AgentRuntime (FailMode, lịch 7x48 và chống trùng log eTLD+1)."""

from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Any, Callable

from agent.core.dns_proxy.domain_matcher import extract_registrable_domain
from agent.core.event_queue import enqueue_event
from agent.shared_utils.schedule_utils import is_allowed_now

# Khoảng thời gian tối thiểu (giây) giữa 2 lần ghi log cho cùng một tên miền hợp lệ.
QUERY_DEBOUNCE_SEC = 60.0
# Khoảng thời gian tối thiểu (giây) giữa 2 lần ghi log cho cùng một tên miền bị chặn.
BLOCK_DEBOUNCE_SEC = 15.0


class DNSPolicyBridge:
    """Kết nối chính sách runtime, lịch biểu, FailMode và ghi log chống lặp tới DNSProxyServer."""

    # Các bước thực hiện:
    # 1. Lưu đối tượng runtime, các ngưỡng debounce và hàm lấy thời gian (monotonic, now).
    # 2. Khởi tạo hai bộ đệm thời gian debounce (_last_allowed, _last_blocked) và khóa threading.Lock.
    def __init__(
        self,
        runtime: Any,
        query_debounce_sec: float = QUERY_DEBOUNCE_SEC,
        block_debounce_sec: float = BLOCK_DEBOUNCE_SEC,
        mono_fn: Callable[[], float] | None = None,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        """Khởi tạo cầu nối chính sách với đối tượng runtime và thời gian debounce.

        Ví dụ Input: runtime=agent_runtime, query_debounce_sec=60.0, block_debounce_sec=15.0
        Ví dụ Output: DNSPolicyBridge(runtime=agent_runtime, ...)
        """
        self.runtime = runtime
        self.query_debounce_sec = float(query_debounce_sec)
        self.block_debounce_sec = float(block_debounce_sec)
        self._mono_fn = mono_fn or time.monotonic
        self._now_fn = now_fn or datetime.now
        self._last_allowed: dict[str, float] = {}
        self._last_blocked: dict[str, float] = {}
        self._lock = threading.Lock()

    # Các bước thực hiện:
    # 1. Gọi runtime.get_effective_policy() và trả về từ điển rỗng nếu kết quả là None/falsy.
    def get_effective_policy(self) -> dict[str, Any]:
        """Lấy chính sách hiệu lực hiện tại (đã đánh giá FailMode nếu đang ngoại tuyến).

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"domain_rules": {"age_preset": "6-11"}, "fail_mode_active": False}
        """
        return self.runtime.get_effective_policy() or {}

    # Các bước thực hiện:
    # 1. Kiểm tra trực tiếp runtime.is_locked() nếu có; nếu True thì trả về True ngay.
    # 2. Đọc weekly_schedule từ chính sách hiệu lực; nếu đủ 336 ký tự thì gọi is_allowed_now để kiểm tra khung giờ hiện tại.
    # 3. Trả về True nếu ngoài khung giờ cho phép, ngược lại trả về False.
    def is_locked(self) -> bool:
        """Kiểm tra thiết bị có đang bị khóa theo lệnh trực tiếp hay ngoài khung giờ lịch biểu.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: False
        """
        if callable(getattr(self.runtime, "is_locked", None)) and self.runtime.is_locked():
            return True
        eff = self.get_effective_policy()
        content = eff.get("policy") if isinstance(eff.get("policy"), dict) else eff
        schedule = content.get("weekly_schedule")
        if isinstance(schedule, str) and len(schedule) == 336:
            return not is_allowed_now(schedule, self._now_fn())
        return False

    # Các bước thực hiện:
    # 1. Lấy thuộc tính enforcer từ runtime và gọi get_current_policy_id() nếu khả dụng.
    # 2. Trả về chuỗi policy_id nếu khác rỗng, ngược lại trả về None.
    def _policy_id(self) -> str | None:
        """Truy xuất mã định danh policy hiện hành từ bộ thực thi của runtime.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: "policy-123" (hoặc None nếu chưa có)
        """
        enforcer = getattr(self.runtime, "enforcer", None)
        if enforcer is not None and callable(getattr(enforcer, "get_current_policy_id", None)):
            pid = enforcer.get_current_policy_id()
            return str(pid) if pid else None
        return None

    # Các bước thực hiện:
    # 1. Lấy mốc thời gian hiện tại từ _mono_fn.
    # 2. Trong khóa _lock, kiểm tra key chưa tồn tại hoặc đã quá khoảng window_sec so với lần trước; nếu đạt thì cập nhật cache và trả về True, ngược lại trả về False.
    def _should_log(self, cache: dict[str, float], key: str, window_sec: float) -> bool:
        """Kiểm tra và cập nhật mốc thời gian debounce để quyết định có ghi nhận sự kiện không.

        Ví dụ Input: cache={}, key="google.com", window_sec=60.0
        Ví dụ Output: True
        """
        now = float(self._mono_fn())
        with self._lock:
            prev = cache.get(key)
            if prev is None or (now - prev) >= window_sec:
                cache[key] = now
                return True
            return False

    # Các bước thực hiện:
    # 1. Rút gọn domain về mức eTLD+1 và kiểm tra debounce qua _should_log với query_debounce_sec.
    # 2. Nếu hợp lệ và qua debounce, gọi enqueue_event ghi nhận sự kiện "domain_query" và trả về True; ngược lại trả về False.
    def record_domain_query(self, domain: str) -> bool:
        """Đưa sự kiện truy vấn tên miền hợp lệ (eTLD+1) vào hàng đợi nếu qua bộ lọc debounce.

        Ví dụ Input: domain="docs.google.com"
        Ví dụ Output: True (nếu đã đẩy vào hàng đợi, False nếu đang trong cửa sổ debounce)
        """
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

    # Các bước thực hiện:
    # 1. Rút gọn domain về mức eTLD+1 và kiểm tra debounce qua _should_log với block_debounce_sec.
    # 2. Nếu hợp lệ và qua debounce, gọi enqueue_event ghi nhận sự kiện "blocked_domain" và trả về True; ngược lại trả về False.
    def record_blocked_domain(self, domain: str) -> bool:
        """Đưa sự kiện tên miền bị chặn (eTLD+1) vào hàng đợi nếu qua bộ lọc debounce.

        Ví dụ Input: domain="m.facebook.com"
        Ví dụ Output: True (nếu đã ghi nhận sự kiện mới, False nếu bị debounce)
        """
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
