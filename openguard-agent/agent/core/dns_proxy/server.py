"""Máy chủ UDP DNS Proxy thực thi thứ tự: NT6 > khóa máy > SafeSearch > DomainMatcher > Cache."""

from __future__ import annotations

import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from agent.core.dns_proxy.blocklist_loader import (
    get_blocked_categories_for_policy,
    load_category_map,
)
from agent.core.dns_proxy.dns_packet import (
    DNSParseError,
    build_servfail_response,
    parse_query,
)
from agent.core.dns_proxy.domain_matcher import (
    DomainMatcher,
    extract_registrable_domain,
    normalize_rule_domain,
)
from agent.core.dns_proxy.safesearch import build_safesearch_response
from agent.core.dns_proxy.sinkhole import DomainSinkhole
from agent.core.dns_proxy.upstream_resolver import UpstreamResolver
from agent.core.fail_mode import is_emergency_domain
from agent.core.firewall.doh_domain_hook import is_doh_bootstrap_domain
from agent.core.logger import get_logger
from agent.core.safety_allowlist import is_always_allowed_domain

logger = get_logger("dns.server")


def _clean_rules(raw: object) -> set[str]:
    """Chuẩn hóa danh sách luật tên miền của phụ huynh và bỏ các mục rỗng.

    Ví dụ Input: raw=["https://www.Dotabuff.com/", "dotabuff", " "]
    Ví dụ Output: {"dotabuff.com", "dotabuff"}
    """
    if not isinstance(raw, (list, tuple, set)):
        return set()
    return {r for r in (normalize_rule_domain(str(d)) for d in raw) if r}


class DNSProxyServer:
    """Máy chủ UDP DNS Proxy đa luồng (ThreadPool) lắng nghe trên loopback (127.0.0.1:53)."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 53,
        resolver: UpstreamResolver | None = None,
        sinkhole: DomainSinkhole | None = None,
        policy_bridge: Any = None,
        category_map: dict[str, str] | None = None,
        block_doh: bool = True,
    ) -> None:
        """Khởi tạo máy chủ DNS Proxy với cấu hình cổng, resolver, sinkhole và policy bridge.

        Ví dụ Input: host="127.0.0.1", port=53, block_doh=True
        Ví dụ Output: DNSProxyServer(host="127.0.0.1", port=53, ...)
        """
        self.host = host
        self.port = int(port)
        self.resolver = resolver or UpstreamResolver()
        self.sinkhole = sinkhole or DomainSinkhole()
        self.policy_bridge = policy_bridge
        self.block_doh = block_doh
        self._category_map = (
            category_map if category_map is not None else load_category_map(include_doh=True)
        )

        self._sock: socket.socket | None = None
        self.bound_port: int | None = None
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._executor: ThreadPoolExecutor | None = None

    def _is_locked(self) -> bool:
        """Kiểm tra trạng thái khóa thiết bị thông qua ``policy_bridge``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: False
        """
        if self.policy_bridge is not None:
            return bool(self.policy_bridge.is_locked())
        return False

    def _get_domain_rules(self) -> tuple[dict, bool]:
        """Lấy từ điển ``domain_rules`` hiện hành và cờ ``fail_mode_active``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: ({"age_preset": "6-11", "safesearch_enforce": True}, False)
        """
        if self.policy_bridge is not None:
            eff = self.policy_bridge.get_effective_policy() or {}
            content = eff.get("policy") if isinstance(eff.get("policy"), dict) else eff
            return dict(content.get("domain_rules") or {}), bool(eff.get("fail_mode_active"))
        return {}, False

    def _build_matcher(self, domain_rules: dict) -> DomainMatcher:
        """Dựng đối tượng ``DomainMatcher`` từ cấu hình ``domain_rules`` hiện tại.

        Ví dụ Input: domain_rules={"age_preset": "6-11", "custom_blocked_domains": ["bad.com"]}
        Ví dụ Output: DomainMatcher(blocked_categories={"social_media", "inappropriate"}, ...)
        """
        return DomainMatcher(
            category_map=self._category_map,
            blocked_categories=get_blocked_categories_for_policy(domain_rules),
            custom_blocked=_clean_rules(domain_rules.get("custom_blocked_domains")),
            custom_allowed=_clean_rules(domain_rules.get("custom_allowed_domains")),
        )

    def _lookup_custom_block_reason(self, domain_rules: dict, qname: str) -> str | None:
        """Tìm lý do tùy chỉnh phụ huynh nhập cho ``qname`` trong ``custom_block_reasons``.

        Ví dụ Input: domain_rules={"custom_block_reasons": {"dotabuff.com": "Cần ôn thi"}},
                     qname="www.dotabuff.com"
        Ví dụ Output: "Cần ôn thi"
        """
        reasons_raw = domain_rules.get("custom_block_reasons")
        if not isinstance(reasons_raw, dict) or not reasons_raw:
            return None
        normalized = {
            str(k).strip().lower().rstrip("."): str(v).strip()
            for k, v in reasons_raw.items()
            if str(k).strip() and str(v or "").strip()
        }
        if not normalized:
            return None
        host = (qname or "").strip().lower().rstrip(".")
        parts = [p for p in host.split(".") if p]
        for i in range(len(parts)):
            cand = ".".join(parts[i:])
            if cand in normalized:
                return normalized[cand]
        etld1 = extract_registrable_domain(host)
        return normalized.get(etld1)

    def _record_allow(self, qname: str) -> None:
        """Ghi nhận sự kiện truy vấn tên miền hợp lệ mức eTLD+1 qua ``policy_bridge``.

        Ví dụ Input: qname="docs.google.com"
        Ví dụ Output: None
        """
        if self.policy_bridge is not None and hasattr(self.policy_bridge, "record_domain_query"):
            self.policy_bridge.record_domain_query(extract_registrable_domain(qname))

    def _record_block(self, qname: str) -> None:
        """Ghi nhận sự kiện tên miền bị chặn mức eTLD+1 qua ``policy_bridge``.

        Ví dụ Input: qname="www.facebook.com"
        Ví dụ Output: None
        """
        if self.policy_bridge is not None and hasattr(self.policy_bridge, "record_blocked_domain"):
            self.policy_bridge.record_blocked_domain(extract_registrable_domain(qname))

    def _forward_and_cache(self, raw_query: bytes, qname: str, qtype: int, txn_id: int) -> bytes:
        """Tra cứu cache DNS trước, nếu hụt thì chuyển tiếp upstream và lưu cache.

        Ví dụ Input: raw_query=b"...", qname="example.com", qtype=1, txn_id=0x1234
        Ví dụ Output: b"..." (gói phản hồi DNS từ cache, upstream, hoặc SERVFAIL)
        """
        cached = self.resolver.get_cached(qname, qtype, txn_id)
        if cached is not None:
            return cached
        upstream_resp = self.resolver.forward(raw_query)
        if upstream_resp is None:
            return build_servfail_response(parse_query(raw_query))
        self.resolver.store_cache(qname, qtype, upstream_resp)
        return upstream_resp

    def resolve(self, raw_query: bytes) -> bytes:
        """Đánh giá gói truy vấn DNS theo thứ tự: NT6 > DoH > khóa > SafeSearch > Rule > Upstream.

        Ví dụ Input: raw_query=build_query("facebook.com")
        Ví dụ Output: b"..." (gói NXDOMAIN nếu bị chặn hoặc gói phản hồi A hợp lệ)
        """
        try:
            query = parse_query(raw_query)
        except DNSParseError as exc:
            logger.warning("Gói tin DNS lỗi định dạng: %s", exc)
            return b""

        # 1. Danh sách miễn chặn vĩnh viễn LUÔN đi qua, kể cả khi phụ huynh đã chặn,
        #    đang khóa máy hay Fail-Closed (tổng đài 111, trường học, cứu hộ khẩn cấp).
        if is_always_allowed_domain(query.qname) or is_emergency_domain(query.qname):
            self._record_allow(query.qname)
            return self._forward_and_cache(raw_query, query.qname, query.qtype, query.txn_id)

        # 1b. Chặn các tên miền khởi tạo DoH công cộng ngay ở tầng DNS (OGK-104)
        if self.block_doh and is_doh_bootstrap_domain(query.qname):
            self._record_block(query.qname)
            return self.sinkhole.build_response_and_notify(query, "doh", "doh_bootstrap_blocked")

        # 2. Khi thiết bị đang khóa -> chặn toàn bộ tên miền ngoài danh sách khẩn cấp
        if self._is_locked():
            self._record_block(query.qname)
            return self.sinkhole.build_response_and_notify(query, None, "device_locked")

        domain_rules, fail_mode_active = self._get_domain_rules()
        matcher = self._build_matcher(domain_rules)
        action, category, reason = matcher.decide(query.qname)

        # Luật chặn riêng hoặc chế độ Fail-Closed được ưu tiên cao hơn SafeSearch
        if action == "block" and (reason == "custom_blocked" or fail_mode_active):
            self._record_block(query.qname)
            return self.sinkhole.build_response_and_notify(
                query,
                category,
                reason,
                custom_reason=self._lookup_custom_block_reason(domain_rules, query.qname),
            )

        # 3. Ép buộc SafeSearch (Google/YouTube/Bing/DuckDuckGo + trả NODATA cho AAAA/HTTPS)
        if domain_rules.get("safesearch_enforce", True):
            ss_resp = build_safesearch_response(query)
            if ss_resp is not None:
                self._record_allow(query.qname)
                return ss_resp

        # 4. Áp dụng kết quả phân loại của DomainMatcher theo nhóm/luật
        if action == "block":
            self._record_block(query.qname)
            return self.sinkhole.build_response_and_notify(
                query,
                category,
                reason,
                custom_reason=self._lookup_custom_block_reason(domain_rules, query.qname),
            )

        # 5. Cho phép -> ghi nhận eTLD+1 và phân giải qua Cache -> Upstream
        self._record_allow(query.qname)
        return self._forward_and_cache(raw_query, query.qname, query.qtype, query.txn_id)

    def start(self) -> None:
        """Bind socket UDP và khởi chạy luồng lắng nghe kèm ThreadPool xử lý gói tin DNS.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        if self._thread is not None and self._thread.is_alive():
            return
        family = socket.AF_INET6 if ":" in self.host else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_DGRAM)
        if hasattr(socket, "SIO_UDP_CONNRESET"):
            try:
                # Chống Winsock ném WinError 10054 (ConnectionResetError) khi client UDP đóng sớm
                sock.ioctl(socket.SIO_UDP_CONNRESET, False)
            except OSError:
                pass
        try:
            sock.bind((self.host, self.port))
        except OSError as exc:
            sock.close()
            raise RuntimeError(
                f"Không thể khởi chạy DNSProxyServer tại {self.host}:{self.port}: {exc}"
            ) from exc

        sock.settimeout(0.5)
        self._sock = sock
        self.bound_port = sock.getsockname()[1]
        self._stop_event.clear()
        self._executor = ThreadPoolExecutor(max_workers=32, thread_name_prefix="dns-req")
        self._thread = threading.Thread(target=self._serve_loop, name="dns-proxy-udp", daemon=True)
        self._thread.start()
        logger.info("DNSProxyServer đang lắng nghe tại %s:%s", self.host, self.bound_port)

    def _serve_loop(self) -> None:
        """Vòng lặp nhận gói tin UDP DNS đến và đẩy sang ThreadPool để xử lý bất đồng bộ.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        assert self._sock is not None
        assert self._executor is not None
        while not self._stop_event.is_set():
            try:
                data, client_addr = self._sock.recvfrom(4096)
            except (socket.timeout, ConnectionResetError):
                continue
            except OSError as exc:
                if self._stop_event.is_set():
                    break
                if getattr(exc, "winerror", None) == 10054:
                    continue
                logger.warning("DNSProxyServer recvfrom lỗi, thoát vòng lặp: %s", exc)
                break
            self._executor.submit(self._handle_packet, data, client_addr)

    def _handle_packet(self, data: bytes, client_addr: tuple[str, int]) -> None:
        """Phân giải một gói tin DNS nhận được và gửi phản hồi lại địa chỉ client.

        Ví dụ Input: data=b"...", client_addr=("127.0.0.1", 54321)
        Ví dụ Output: None
        """
        try:
            resp = self.resolve(data)
        except Exception as exc:
            logger.exception("Lỗi xử lý gói tin DNS từ %s: %s", client_addr, exc)
            return
        if resp and self._sock is not None:
            try:
                self._sock.sendto(resp, client_addr)
            except OSError:
                pass

    def stop(self) -> None:
        """Dừng vòng lặp UDP, đóng socket và giải phóng ThreadPoolExecutor của DNS Proxy.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        self._stop_event.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        if self._executor is not None:
            self._executor.shutdown(wait=False)
            self._executor = None
        logger.info("DNSProxyServer đã dừng")
