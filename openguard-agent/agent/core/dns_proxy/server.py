"""Máy chủ UDP DNS Proxy thực thi thứ tự: NT6 > khóa máy > SafeSearch > DomainMatcher > Cache."""

from __future__ import annotations

import copy
import ipaddress
import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from agent.core.dns_proxy.blocklist_loader import (
    get_blocked_categories_for_policy,
    load_category_map,
)
from agent.core.dns_proxy.dns_packet import (
    DNSMessage,
    DNSParseError,
    build_nxdomain_response,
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
from agent.shared_utils.tracking_domains import (
    is_ad_tracker_domain,
    is_hidden_from_reports,
)

logger = get_logger("dns.server")


# Các bước thực hiện:
# 1. Kiểm tra raw là list/tuple/set; nếu không trả về tập rỗng.
# 2. Chuẩn hóa từng phần tử bằng normalize_rule_domain và loại bỏ các chuỗi rỗng.
def _clean_rules(raw: object) -> set[str]:
    """Chuẩn hóa danh sách luật tên miền của phụ huynh và bỏ các mục rỗng.

    Ví dụ Input: raw=["https://www.Dotabuff.com/", "dotabuff", " "]
    Ví dụ Output: {"dotabuff.com", "dotabuff"}
    """
    if not isinstance(raw, (list, tuple, set)):
        return set()
    return {r for r in (normalize_rule_domain(str(d)) for d in raw) if r}


def _normalize_server_domain(host: str | None) -> str | None:
    """Chuẩn hóa tên miền Server; trả None nếu rỗng hoặc là địa chỉ IP (không cần DNS)."""
    cleaned = (host or "").strip().lower().rstrip(".")
    if not cleaned:
        return None
    try:
        ipaddress.ip_address(cleaned)
        return None
    except ValueError:
        return cleaned


class DNSProxyServer:
    """Máy chủ UDP DNS Proxy đa luồng (ThreadPool) lắng nghe trên loopback (127.0.0.1:53)."""

    # Các bước thực hiện:
    # 1. Lưu cấu hình host, port, resolver, sinkhole, policy_bridge, block_doh và nạp bảng phân loại tên miền.
    # 2. Khởi tạo các biến trạng thái nội bộ (_sock, bound_port, _stop_event, _thread, _executor).
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 53,
        resolver: UpstreamResolver | None = None,
        sinkhole: DomainSinkhole | None = None,
        policy_bridge: Any = None,
        category_map: dict[str, str] | None = None,
        block_doh: bool = True,
        server_domain: str | None = None,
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
        self.server_domain = _normalize_server_domain(server_domain)
        self._category_map = (
            category_map if category_map is not None else load_category_map(include_doh=True)
        )

        self._sock: socket.socket | None = None
        self.bound_port: int | None = None
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._executor: ThreadPoolExecutor | None = None
        self._matcher_lock = threading.Lock()
        self._cached_domain_rules: dict | None = None
        self._cached_matcher: DomainMatcher | None = None

    # Các bước thực hiện:
    # 1. Gọi policy_bridge.is_locked() nếu có policy_bridge, ngược lại trả về False.
    def _is_server_domain(self, qname: str) -> bool:
        """True nếu ``qname`` là tên miền Server (hoặc tên miền con của nó)."""
        if not self.server_domain:
            return False
        cleaned = (qname or "").strip().lower().rstrip(".")
        return cleaned == self.server_domain or cleaned.endswith(f".{self.server_domain}")

    def _is_locked(self) -> bool:
        """Kiểm tra trạng thái khóa thiết bị thông qua ``policy_bridge``.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: False
        """
        if self.policy_bridge is not None:
            return bool(self.policy_bridge.is_locked())
        return False

    # Các bước thực hiện:
    # 1. Nếu có policy_bridge, lấy chính sách hiệu lực, trích xuất domain_rules và cờ fail_mode_active.
    # 2. Nếu không có policy_bridge thì trả về ({}, False).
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

    # Các bước thực hiện:
    # 1. Kiểm tra cache matcher theo bản chụp domain_rules hiện tại dưới _matcher_lock.
    # 2. Nếu rules thay đổi hoặc chưa cache, khởi tạo DomainMatcher mới và cập nhật cache.
    def _build_matcher(self, domain_rules: dict) -> DomainMatcher:
        """Dựng hoặc tái sử dụng đối tượng ``DomainMatcher`` từ ``domain_rules`` hiện tại.

        Ví dụ Input: domain_rules={"age_preset": "6-11", "custom_blocked_domains": ["bad.com"]}
        Ví dụ Output: DomainMatcher(blocked_categories={"social_media", "inappropriate"}, ...)
        """
        with self._matcher_lock:
            if self._cached_matcher is not None and domain_rules == self._cached_domain_rules:
                return self._cached_matcher
            matcher = DomainMatcher(
                category_map=self._category_map,
                blocked_categories=get_blocked_categories_for_policy(domain_rules),
                custom_blocked=_clean_rules(domain_rules.get("custom_blocked_domains")),
                custom_allowed=_clean_rules(domain_rules.get("custom_allowed_domains")),
            )
            self._cached_domain_rules = copy.deepcopy(domain_rules)
            self._cached_matcher = matcher
            return matcher

    # Các bước thực hiện:
    # 1. Lấy từ điển custom_block_reasons từ domain_rules và chuẩn hóa các cặp khóa-giá trị khác rỗng.
    # 2. Kiểm tra lần lượt qname và các tên miền cha theo từng nhãn trong từ điển đã chuẩn hóa.
    # 3. Nếu chưa khớp, thử tra cứu theo mức eTLD+1 của host và trả về kết quả (hoặc None).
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

    # Các bước thực hiện:
    # 1. Nếu policy_bridge hỗ trợ record_domain_query, rút gọn qname về eTLD+1 và ghi nhận truy vấn hợp lệ.
    def _record_allow(self, qname: str) -> None:
        """Ghi nhận sự kiện truy vấn tên miền hợp lệ mức eTLD+1 qua ``policy_bridge``.

        Ví dụ Input: qname="docs.google.com"
        Ví dụ Output: None
        """
        if is_hidden_from_reports(qname):
            return  # quảng cáo/CDN do trang tự gọi, không phải trang trẻ mở
        if self.policy_bridge is not None and hasattr(self.policy_bridge, "record_domain_query"):
            self.policy_bridge.record_domain_query(extract_registrable_domain(qname))

    # Các bước thực hiện:
    # 1. Nếu policy_bridge hỗ trợ record_blocked_domain, rút gọn qname về eTLD+1 và ghi nhận tên miền bị chặn.
    def _record_block(self, qname: str) -> None:
        """Ghi nhận sự kiện tên miền bị chặn mức eTLD+1 qua ``policy_bridge``.

        Ví dụ Input: qname="www.facebook.com"
        Ví dụ Output: None
        """
        if is_hidden_from_reports(qname):
            return
        if self.policy_bridge is not None and hasattr(self.policy_bridge, "record_blocked_domain"):
            self.policy_bridge.record_blocked_domain(extract_registrable_domain(qname))

    # Các bước thực hiện:
    # 1. Kiểm tra cache qua resolver.get_cached; nếu có thì trả về ngay.
    # 2. Gọi resolver.forward chuyển tiếp tới upstream; nếu None thì trả về gói SERVFAIL.
    # 3. Lưu phản hồi vào cache qua resolver.store_cache và trả về kết quả.
    def _forward_and_cache(self, raw_query: bytes, query: DNSMessage) -> bytes:
        """Tra cứu cache DNS trước, nếu hụt thì chuyển tiếp upstream và lưu cache.

        Ví dụ Input: raw_query=b"...", query=DNSMessage(...)
        Ví dụ Output: b"..." (gói phản hồi DNS từ cache, upstream, hoặc SERVFAIL)
        """
        cached = self.resolver.get_cached(query.qname, query.qtype, query.txn_id)
        if cached is not None:
            return cached
        upstream_resp = self.resolver.forward(raw_query)
        if upstream_resp is None:
            return build_servfail_response(query)
        self.resolver.store_cache(query.qname, query.qtype, upstream_resp)
        return upstream_resp

    # Các bước thực hiện:
    # 1. Phân tích raw_query bằng parse_query; nếu lỗi định dạng thì ghi warning và trả về b"".
    # 2. Cho qua ngay các tên miền thuộc danh sách miễn chặn/khẩn cấp (always_allowed / emergency).
    # 3. Chặn các tên miền khởi tạo DoH nếu block_doh=True, hoặc chặn toàn bộ nếu thiết bị đang khóa.
    # 4. Đánh giá bằng DomainMatcher; ưu tiên custom_blocked/fail_mode_active trước, sau đó kiểm tra SafeSearch nếu bật, rồi mới áp dụng quyết định block còn lại.
    # 5. Nếu được phép thì ghi nhận allow và chuyển tiếp qua _forward_and_cache.
    def resolve(self, raw_query: bytes) -> bytes:
        """Đánh giá truy vấn DNS: NT6 > DoH > Quảng cáo > khóa > SafeSearch > Rule > Upstream.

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
            return self._forward_and_cache(raw_query, query)

        # 1a. Tên miền Server của chính Agent (vd *.onrender.com) không bao giờ bị chặn,
        #     nếu không Agent sẽ mất kết nối khi máy bị khóa hoặc tên miền rơi vào danh mục chặn.
        #     Không ghi vào báo cáo của trẻ vì đây là lưu lượng của Agent.
        if self._is_server_domain(query.qname):
            return self._forward_and_cache(raw_query, query)

        # 1b. Chặn các tên miền khởi tạo DoH công cộng ngay ở tầng DNS (OGK-104)
        if self.block_doh and is_doh_bootstrap_domain(query.qname):
            self._record_block(query.qname)
            return self.sinkhole.build_response_and_notify(query, "doh", "doh_bootstrap_blocked")

        domain_rules, fail_mode_active = self._get_domain_rules()
        matcher = self._build_matcher(domain_rules)
        action, category, reason = matcher.decide(query.qname)

        # 1c. Quảng cáo/theo dõi do trang tự gọi: chặn im lặng (không popup, không ghi sự kiện),
        #     trừ khi phụ huynh đã cho phép riêng tên miền đó.
        if is_ad_tracker_domain(query.qname) and reason != "custom_allowed_override":
            return build_nxdomain_response(query)

        # 2. Khi thiết bị đang khóa -> chặn toàn bộ tên miền ngoài danh sách khẩn cấp
        if self._is_locked():
            if is_hidden_from_reports(query.qname):
                return build_nxdomain_response(query)  # CDN/quảng cáo: chặn nhưng không popup
            self._record_block(query.qname)
            return self.sinkhole.build_response_and_notify(query, None, "device_locked")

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
        return self._forward_and_cache(raw_query, query)

    # Các bước thực hiện:
    # 1. Kiểm tra nếu luồng lắng nghe đang chạy thì bỏ qua; tạo socket UDP (IPv4 hoặc IPv6) và tắt SIO_UDP_CONNRESET nếu có.
    # 2. Bind socket vào (host, port) (ném RuntimeError nếu lỗi), đặt timeout 0.5s và lưu bound_port.
    # 3. Khởi tạo ThreadPoolExecutor (32 worker) và luồng nền _serve_loop rồi khởi chạy.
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

    # Các bước thực hiện:
    # 1. Lặp cho đến khi _stop_event được bật: nhận gói UDP tối đa 4096 byte từ _sock.recvfrom.
    # 2. Bỏ qua timeout/ConnectionResetError/WinError 10054; thoát vòng lặp nếu có OSError khác.
    # 3. Đẩy từng gói tin nhận được vào _executor để _handle_packet xử lý.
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
            try:
                self._executor.submit(self._handle_packet, data, client_addr)
            except RuntimeError:
                break

    # Các bước thực hiện:
    # 1. Gọi self.resolve(data) để tạo gói phản hồi (bắt mọi ngoại lệ và ghi log lỗi).
    # 2. Nếu có phản hồi và socket còn mở, gửi trả về client_addr qua _sock.sendto.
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

    # Các bước thực hiện:
    # 1. Bật _stop_event và đóng socket UDP nếu đang mở.
    # 2. Chờ luồng _serve_loop kết thúc (tối đa 2 giây) và tắt ThreadPoolExecutor.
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
