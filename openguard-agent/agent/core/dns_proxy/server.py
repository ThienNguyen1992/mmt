"""UDP DNS Proxy Server enforcing NT6 > lock > SafeSearch > DomainMatcher > Cache > Upstream."""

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
from agent.core.dns_proxy.domain_matcher import DomainMatcher, extract_registrable_domain
from agent.core.dns_proxy.safesearch import build_safesearch_response
from agent.core.dns_proxy.sinkhole import DomainSinkhole
from agent.core.dns_proxy.upstream_resolver import UpstreamResolver
from agent.core.fail_mode import is_emergency_domain
from agent.core.firewall.doh_domain_hook import is_doh_bootstrap_domain
from agent.core.logger import get_logger

logger = get_logger("dns.server")


class DNSProxyServer:
    """Thread-pooled UDP DNS proxy listening on loopback (default 127.0.0.1:53)."""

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
        if self.policy_bridge is not None:
            return bool(self.policy_bridge.is_locked())
        return False

    def _get_domain_rules(self) -> tuple[dict, bool]:
        if self.policy_bridge is not None:
            eff = self.policy_bridge.get_effective_policy() or {}
            content = eff.get("policy") if isinstance(eff.get("policy"), dict) else eff
            return dict(content.get("domain_rules") or {}), bool(eff.get("fail_mode_active"))
        return {}, False

    def _build_matcher(self, domain_rules: dict) -> DomainMatcher:
        return DomainMatcher(
            category_map=self._category_map,
            blocked_categories=get_blocked_categories_for_policy(domain_rules),
            custom_blocked={d.lower() for d in (domain_rules.get("custom_blocked_domains") or [])},
            custom_allowed={d.lower() for d in (domain_rules.get("custom_allowed_domains") or [])},
        )

    def _record_allow(self, qname: str) -> None:
        if self.policy_bridge is not None and hasattr(self.policy_bridge, "record_domain_query"):
            self.policy_bridge.record_domain_query(extract_registrable_domain(qname))

    def _record_block(self, qname: str) -> None:
        if self.policy_bridge is not None and hasattr(self.policy_bridge, "record_blocked_domain"):
            self.policy_bridge.record_blocked_domain(extract_registrable_domain(qname))

    def _forward_and_cache(self, raw_query: bytes, qname: str, qtype: int, txn_id: int) -> bytes:
        cached = self.resolver.get_cached(qname, qtype, txn_id)
        if cached is not None:
            return cached
        upstream_resp = self.resolver.forward(raw_query)
        if upstream_resp is None:
            return build_servfail_response(parse_query(raw_query))
        self.resolver.store_cache(qname, qtype, upstream_resp)
        return upstream_resp

    def resolve(self, raw_query: bytes) -> bytes:
        """Evaluate DNS query in priority: NT6 > lock > SafeSearch > DomainMatcher > Upstream."""
        try:
            query = parse_query(raw_query)
        except DNSParseError as exc:
            logger.warning("Gói tin DNS lỗi định dạng: %s", exc)
            return b""

        # 1. NT6 Emergency Allowlist ALWAYS bypasses lock & Fail-Closed
        if is_emergency_domain(query.qname):
            self._record_allow(query.qname)
            return self._forward_and_cache(raw_query, query.qname, query.qtype, query.txn_id)

        # 1b. Block public DoH bootstrap domains at DNS layer (OGK-104)
        if self.block_doh and is_doh_bootstrap_domain(query.qname):
            self._record_block(query.qname)
            return self.sinkhole.build_response_and_notify(query, "doh", "doh_bootstrap_blocked")

        # 2. Device Locked -> block non-emergency domains
        if self._is_locked():
            self._record_block(query.qname)
            return self.sinkhole.build_response_and_notify(query, None, "device_locked")

        domain_rules, fail_mode_active = self._get_domain_rules()
        matcher = self._build_matcher(domain_rules)
        action, category, reason = matcher.decide(query.qname)

        # Explicit custom block or Fail-Closed restriction overrides SafeSearch
        if action == "block" and (reason == "custom_blocked" or fail_mode_active):
            self._record_block(query.qname)
            return self.sinkhole.build_response_and_notify(query, category, reason)

        # 3. SafeSearch enforcement (Google/YouTube/Bing/DuckDuckGo + AAAA/HTTPS NODATA)
        if domain_rules.get("safesearch_enforce", True):
            ss_resp = build_safesearch_response(query)
            if ss_resp is not None:
                self._record_allow(query.qname)
                return ss_resp

        # 4. Category/Rule DomainMatcher decision
        if action == "block":
            self._record_block(query.qname)
            return self.sinkhole.build_response_and_notify(query, category, reason)

        # 5. Allowed -> log eTLD+1 & resolve via Cache -> Upstream
        self._record_allow(query.qname)
        return self._forward_and_cache(raw_query, query.qname, query.qtype, query.txn_id)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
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
        assert self._sock is not None
        assert self._executor is not None
        while not self._stop_event.is_set():
            try:
                data, client_addr = self._sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            self._executor.submit(self._handle_packet, data, client_addr)

    def _handle_packet(self, data: bytes, client_addr: tuple[str, int]) -> None:
        resp = self.resolve(data)
        if resp and self._sock is not None:
            try:
                self._sock.sendto(resp, client_addr)
            except OSError:
                pass

    def stop(self) -> None:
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
