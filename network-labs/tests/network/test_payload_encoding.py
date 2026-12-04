"""Tests for JSON vs compact binary payload encoding and bandwidth overhead (OGK-099)."""

import pytest
from shared.payload_encoding import (
    compare_json_vs_binary,
    decode_events_binary,
    encode_events_binary,
)

from scripts.measure_bandwidth_overhead import generate_sample_events, measure_batch_overhead


def test_binary_event_encoding_roundtrip_and_custom_type():
    events = generate_sample_events(5) + [
        {"type": "custom_alert", "ts_sec": 1780000100, "duration_sec": 12, "subject": "vpn.exe"}
    ]
    wire = encode_events_binary(events)
    decoded = decode_events_binary(wire)
    assert decoded == events


def test_binary_saves_significant_bytes_over_json_on_60_event_batch():
    report = measure_batch_overhead(count=60)
    assert report["event_count"] == 60
    assert report["binary_bytes"] < report["json_bytes"]
    assert report["savings_pct"] >= 40.0
    assert report["batched_json_with_headers_bytes"] < report["unbatched_json_with_headers_bytes"]
    assert report["batch_savings_pct"] > 25.0


def test_invalid_binary_header_raises_value_error():
    with pytest.raises(ValueError):
        decode_events_binary(b"BAD!" + b"\x01\x00\x00")
    assert compare_json_vs_binary([])["json_bytes"] == 2
