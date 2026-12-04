"""JSON vs compact binary payload codec and bandwidth comparison helpers (OGK-099)."""

from __future__ import annotations

import json
import struct
from typing import Any

BINARY_MAGIC = b"OGKE"
BINARY_VERSION = 1

_EVENT_TYPE_TO_CODE = {
    "app_usage": 0,
    "dns_blocked": 1,
    "heartbeat": 2,
    "policy_violation": 3,
}
_CODE_TO_EVENT_TYPE = {v: k for k, v in _EVENT_TYPE_TO_CODE.items()}


def encode_events_json(events: list[dict[str, Any]]) -> bytes:
    """Serialize event batch as compact UTF-8 JSON."""
    return json.dumps(events, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def encode_events_binary(events: list[dict[str, Any]]) -> bytes:
    """Serialize event batch using compact length-prefixed struct framing."""
    out = bytearray(BINARY_MAGIC)
    out.extend(struct.pack("!BH", BINARY_VERSION, len(events)))
    for ev in events:
        ev_type = str(ev.get("type", ""))
        type_code = _EVENT_TYPE_TO_CODE.get(ev_type, 255)
        subject_bytes = str(ev.get("subject", "")).encode("utf-8")
        ts_sec = int(ev.get("ts_sec", 0))
        duration_sec = int(ev.get("duration_sec", 0))
        out.extend(struct.pack("!BQIH", type_code, ts_sec, duration_sec, len(subject_bytes)))
        out.extend(subject_bytes)
        if type_code == 255:
            raw_type = ev_type.encode("utf-8")
            out.append(len(raw_type))
            out.extend(raw_type)
    return bytes(out)


def decode_events_binary(raw: bytes) -> list[dict[str, Any]]:
    """Decode compact binary event framing produced by ``encode_events_binary``."""
    if len(raw) < 7 or raw[:4] != BINARY_MAGIC:
        raise ValueError("Invalid OGKE binary magic header")
    version, count = struct.unpack("!BH", raw[4:7])
    if version != BINARY_VERSION:
        raise ValueError(f"Unsupported binary version: {version}")

    offset = 7
    events: list[dict[str, Any]] = []
    record_fmt = "!BQIH"
    record_size = struct.calcsize(record_fmt)

    for _ in range(count):
        if offset + record_size > len(raw):
            raise ValueError("Truncated binary event record header")
        type_code, ts_sec, duration_sec, subj_len = struct.unpack(
            record_fmt, raw[offset : offset + record_size]
        )
        offset += record_size
        if offset + subj_len > len(raw):
            raise ValueError("Truncated binary event subject")
        subject = raw[offset : offset + subj_len].decode("utf-8")
        offset += subj_len

        if type_code == 255:
            if offset >= len(raw):
                raise ValueError("Truncated custom event type length")
            type_len = raw[offset]
            offset += 1
            if offset + type_len > len(raw):
                raise ValueError("Truncated custom event type")
            ev_type = raw[offset : offset + type_len].decode("utf-8")
            offset += type_len
        else:
            ev_type = _CODE_TO_EVENT_TYPE.get(type_code, "unknown")

        events.append(
            {
                "type": ev_type,
                "ts_sec": ts_sec,
                "duration_sec": duration_sec,
                "subject": subject,
            }
        )
    return events


def compare_json_vs_binary(
    events: list[dict[str, Any]],
    tcp_ip_header_overhead: int = 40,
) -> dict[str, Any]:
    """Compare wire size of JSON vs binary framing including optional TCP/IP headers."""
    json_bytes = len(encode_events_json(events))
    binary_bytes = len(encode_events_binary(events))
    savings_bytes = json_bytes - binary_bytes
    savings_pct = round((savings_bytes / json_bytes) * 100.0, 2) if json_bytes else 0.0
    return {
        "event_count": len(events),
        "json_bytes": json_bytes,
        "binary_bytes": binary_bytes,
        "savings_bytes": savings_bytes,
        "savings_pct": savings_pct,
        "json_with_headers_bytes": json_bytes + tcp_ip_header_overhead,
        "binary_with_headers_bytes": binary_bytes + tcp_ip_header_overhead,
    }
