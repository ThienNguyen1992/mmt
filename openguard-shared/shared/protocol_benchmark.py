"""Metrics helpers for comparing TCP vs UDP reliability and Polling vs WebSocket push."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class BenchmarkSummary:
    protocol: str
    sent: int
    received: int
    lost: int
    loss_rate: float
    min_rtt_ms: float | None
    avg_rtt_ms: float | None
    max_rtt_ms: float | None


def summarize_samples(protocol: str, sent: int, rtts_ms: list[float]) -> BenchmarkSummary:
    received = len(rtts_ms)
    lost = max(0, sent - received)
    loss_rate = round(lost / sent, 4) if sent > 0 else 0.0
    if not rtts_ms:
        return BenchmarkSummary(
            protocol=protocol,
            sent=sent,
            received=0,
            lost=lost,
            loss_rate=loss_rate,
            min_rtt_ms=None,
            avg_rtt_ms=None,
            max_rtt_ms=None,
        )
    return BenchmarkSummary(
        protocol=protocol,
        sent=sent,
        received=received,
        lost=lost,
        loss_rate=loss_rate,
        min_rtt_ms=round(min(rtts_ms), 3),
        avg_rtt_ms=round(sum(rtts_ms) / len(rtts_ms), 3),
        max_rtt_ms=round(max(rtts_ms), 3),
    )


def compare_polling_vs_push(
    heartbeat_interval_sec: float = 60.0,
    ws_rtt_ms: float = 12.0,
) -> dict[str, float]:
    """Compare worst/avg command delivery latency: 60s Heartbeat polling vs WebSocket push."""
    worst_poll_ms = float(heartbeat_interval_sec) * 1000.0
    avg_poll_ms = worst_poll_ms / 2.0
    speedup = round(avg_poll_ms / max(0.1, float(ws_rtt_ms)), 1)
    return {
        "polling_interval_sec": float(heartbeat_interval_sec),
        "polling_avg_latency_ms": avg_poll_ms,
        "polling_max_latency_ms": worst_poll_ms,
        "websocket_push_rtt_ms": float(ws_rtt_ms),
        "speedup_factor": speedup,
    }
