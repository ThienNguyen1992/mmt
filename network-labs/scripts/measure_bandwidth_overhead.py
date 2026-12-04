"""Bandwidth & packet overhead benchmark: batched JSON vs compact binary (OGK-099)."""

from __future__ import annotations

from typing import Any

from shared.payload_encoding import compare_json_vs_binary, encode_events_json


def generate_sample_events(count: int = 60) -> list[dict[str, Any]]:
    """Build representative telemetry events for a 60-second sync batch."""
    events: list[dict[str, Any]] = []
    base_ts = 1_780_000_000
    for idx in range(count):
        ev_type = "app_usage" if idx % 3 != 0 else "dns_blocked"
        subject = "chrome.exe" if ev_type == "app_usage" else f"ads{idx % 5}.example.com"
        events.append(
            {
                "type": ev_type,
                "ts_sec": base_ts + idx,
                "duration_sec": 30 if ev_type == "app_usage" else 0,
                "subject": subject,
            }
        )
    return events


def measure_batch_overhead(count: int = 60, per_packet_l3_l4_bytes: int = 40) -> dict[str, Any]:
    """Compare single-batch transfer vs unbatched per-event sends, plus JSON vs binary size."""
    events = generate_sample_events(count=count)
    codec_cmp = compare_json_vs_binary(events, tcp_ip_header_overhead=per_packet_l3_l4_bytes)

    unbatched_json_bytes = sum(
        len(encode_events_json([ev])) + per_packet_l3_l4_bytes for ev in events
    )
    batched_json_bytes = codec_cmp["json_with_headers_bytes"]
    batch_savings_pct = (
        round(((unbatched_json_bytes - batched_json_bytes) / unbatched_json_bytes) * 100.0, 2)
        if unbatched_json_bytes
        else 0.0
    )

    return {
        **codec_cmp,
        "unbatched_json_with_headers_bytes": unbatched_json_bytes,
        "batched_json_with_headers_bytes": batched_json_bytes,
        "batch_savings_pct": batch_savings_pct,
    }


def main() -> int:
    print(measure_batch_overhead(60))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
