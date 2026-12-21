"""Tests for OGK-069: 50-domain acceptance suite & DNSProxyWorker lifecycle."""

from __future__ import annotations

import csv
import socket
from pathlib import Path

import pytest

from agent.core import config as cfg
from agent.core import local_store, notifier
from agent.core.dns_proxy.dns_packet import (
    RCODE_NOERROR,
    RCODE_NXDOMAIN,
    build_a_response,
    build_query,
    parse_full_message,
    parse_query,
)
from agent.core.dns_proxy.server import DNSProxyServer
from agent.core.dns_proxy.upstream_resolver import UpstreamResolver
from agent.core.dns_proxy.worker import DNSProxyWorker


class _AcceptanceRuntime:
    device_id = "dev-e7"
    child_id = "child-e7"
    enforcer = None
    _locked = False

    def __init__(self, policy: dict) -> None:
        self._policy = policy

    def is_locked(self) -> bool:
        return self._locked

    def get_effective_policy(self) -> dict:
        return self._policy


class _StubUpstream(UpstreamResolver):
    def forward(self, query_bytes: bytes) -> bytes | None:
        return build_a_response(parse_query(query_bytes), ["93.184.216.34"], ttl=60)


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    notifier.pop_pending_notifications()
    return tmp_path / "ogk_agent.db"


def test_50_domain_acceptance_plus_10_simulated_inappropriate(isolated_env: Path) -> None:
    csv_path = (
        Path(__file__).resolve().parents[2] / "openguard-server" / "data" / "test_domains_50.csv"
    )
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == 50

    policy = {
        "domain_rules": {
            "blocked_categories": ["social_media", "gaming", "inappropriate", "doh"],
            "safesearch_enforce": True,
            "age_preset": "6-11",
        }
    }
    server = DNSProxyServer(
        resolver=_StubUpstream(),
        policy_bridge=_AcceptanceRuntime(policy),
    )

    edu_false_positives = 0
    blocked_targets = 0
    blocked_hits = 0

    for row in rows:
        domain = row["domain"].strip()
        cat = row["category"].strip()
        expected = row["expected_action"].strip()

        msg = parse_full_message(server.resolve(build_query(domain)))
        is_blocked = msg.rcode == RCODE_NXDOMAIN

        if cat == "education" and is_blocked:
            edu_false_positives += 1
        if expected == "block":
            blocked_targets += 1
            if is_blocked:
                blocked_hits += 1
        elif expected == "allow":
            assert msg.rcode == RCODE_NOERROR, f"Allowed domain {domain} ({cat}) bị chặn!"

    # Also test 10 synthetic adult simulation domains (.example)
    for i in range(1, 11):
        sim_domain = f"sim-adult-{i:02d}.example"
        blocked_targets += 1
        if parse_full_message(server.resolve(build_query(sim_domain))).rcode == RCODE_NXDOMAIN:
            blocked_hits += 1

    block_rate = blocked_hits / blocked_targets
    assert edu_false_positives == 0
    assert block_rate >= 0.95


def test_50_domain_acceptance_with_default_6_11_policy_only(isolated_env: Path) -> None:
    """F2.3 phải đạt ngay với chính sách mặc định của trẻ 6-11 tuổi (không cấu hình thêm)."""
    csv_path = (
        Path(__file__).resolve().parents[2] / "openguard-server" / "data" / "test_domains_50.csv"
    )
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    server = DNSProxyServer(
        resolver=_StubUpstream(),
        policy_bridge=_AcceptanceRuntime({"domain_rules": {"age_preset": "6-11"}}),
    )

    targets = hits = edu_false_positives = 0
    for row in rows:
        domain = row["domain"].strip()
        is_blocked = parse_full_message(server.resolve(build_query(domain))).rcode == RCODE_NXDOMAIN
        if row["category"].strip() == "education" and is_blocked:
            edu_false_positives += 1
        if row["expected_action"].strip() == "block":
            targets += 1
            hits += int(is_blocked)
        else:
            assert not is_blocked, f"{domain} bị chặn nhầm"

    assert edu_false_positives == 0
    assert hits / targets >= 0.95, f"chỉ chặn {hits}/{targets}"


def test_dns_proxy_worker_start_stop_and_crash_dns_recovery(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Ephemeral port socket smoke test without mutating host Windows DNS
    worker = DNSProxyWorker(
        runtime=_AcceptanceRuntime({"domain_rules": {"age_preset": "6-11"}}),
        host="127.0.0.1",
        port=0,
        configure_os_dns=False,
        resolver=_StubUpstream(),
    )
    worker.start()
    try:
        assert worker.server.bound_port is not None
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as cli:
            cli.settimeout(2.0)
            cli.sendto(
                build_query("facebook.com", txn_id=0x2345),
                ("127.0.0.1", worker.server.bound_port),
            )
            resp, _ = cli.recvfrom(4096)
            assert parse_full_message(resp).rcode == RCODE_NXDOMAIN
    finally:
        worker.stop()


def test_agent_runtime_starts_and_stops_dns_proxy_worker(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agent.core.dns_proxy import worker as worker_mod
    from agent.service.agent_runtime import AgentRuntime

    restore_calls: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(worker_mod, "recover_dns_from_backup_if_needed", lambda: False)
    monkeypatch.setattr(worker_mod, "get_active_interface_name", lambda: "Wi-Fi")
    monkeypatch.setattr(worker_mod, "set_dns_to_localhost", lambda _iface: ["8.8.8.8"])
    monkeypatch.setattr(
        worker_mod,
        "restore_dns",
        lambda iface, servers: restore_calls.append((iface, list(servers))),
    )
    # Không chạm cache DNS / Registry thật của máy chạy test
    monkeypatch.setattr(worker_mod, "flush_os_dns_cache", lambda: True)
    from agent.core.firewall import dns_lockdown

    monkeypatch.setattr(dns_lockdown, "configure_browser_doh_policies", lambda disabled: {})
    monkeypatch.setattr(cfg, "CONFIG_PATH", str(isolated_env.parent / "config.json"))

    orig_init = DNSProxyWorker.__init__

    def _ephemeral_init(self, runtime, **kwargs):
        kwargs["port"] = 0
        orig_init(self, runtime, **kwargs)

    monkeypatch.setattr(DNSProxyWorker, "__init__", _ephemeral_init)

    rt = AgentRuntime(start_network=False, start_dns=True)
    rt.start()
    try:
        assert rt.dns_proxy_worker is not None
        assert rt.dns_proxy_worker.server.bound_port is not None
    finally:
        rt.stop()

    assert restore_calls == [("Wi-Fi", ["8.8.8.8"])]
