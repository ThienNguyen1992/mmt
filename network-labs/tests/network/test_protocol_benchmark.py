"""Tests for OGK-092: TCP vs UDP experimental benchmark (SIMULATED_DROP_RATE=0.1) & RTT."""

from __future__ import annotations

from shared.protocol_benchmark import compare_polling_vs_push

from scripts.net_lab.run_benchmark import run_tcp_vs_udp_experiment


def test_tcp_zero_loss_vs_udp_drop_rate_experiment() -> None:
    report = run_tcp_vs_udp_experiment(count=60, udp_drop_rate=0.15)
    assert report["tcp"]["loss_rate"] == 0.0
    assert report["tcp"]["received"] == 60
    assert report["udp"]["loss_rate"] > 0.0
    assert report["udp"]["lost"] > 0

    cmp = compare_polling_vs_push(heartbeat_interval_sec=60.0, ws_rtt_ms=10.0)
    assert cmp["polling_avg_latency_ms"] == 30000.0
    assert cmp["speedup_factor"] == 3000.0
