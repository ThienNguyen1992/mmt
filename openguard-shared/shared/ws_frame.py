"""RFC 6455 WebSocket binary frame encoder and bounds-checked parser (OGK-097)."""

from __future__ import annotations

import os
import struct
from dataclasses import dataclass

OPCODE_CONT = 0x0
OPCODE_TEXT = 0x1
OPCODE_BINARY = 0x2
OPCODE_CLOSE = 0x8
OPCODE_PING = 0x9
OPCODE_PONG = 0xA


class WSFrameError(ValueError):
    """Raised when a WebSocket frame is truncated or malformed."""


@dataclass(frozen=True)
class WSFrame:
    fin: bool
    opcode: int
    masked: bool
    masking_key: bytes | None
    payload: bytes
    total_bytes: int


def _apply_mask(data: bytes, masking_key: bytes) -> bytes:
    if len(masking_key) != 4:
        raise WSFrameError("Masking key must be exactly 4 bytes")
    return bytes(b ^ masking_key[i % 4] for i, b in enumerate(data))


def encode_ws_frame(
    payload: bytes | str,
    opcode: int = OPCODE_TEXT,
    fin: bool = True,
    mask: bool = True,
    masking_key: bytes | None = None,
) -> bytes:
    """Encode an RFC 6455 WebSocket frame supporting short, 126, and 127 length tiers."""
    raw_payload = payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
    first_byte = (0x80 if fin else 0x00) | (opcode & 0x0F)
    mask_bit = 0x80 if mask else 0x00
    length = len(raw_payload)

    out = bytearray([first_byte])
    if length < 126:
        out.append(mask_bit | length)
    elif length <= 0xFFFF:
        out.append(mask_bit | 126)
        out.extend(struct.pack("!H", length))
    else:
        out.append(mask_bit | 127)
        out.extend(struct.pack("!Q", length))

    if mask:
        key = masking_key if masking_key is not None else os.urandom(4)
        if len(key) != 4:
            raise WSFrameError("Masking key must be 4 bytes")
        out.extend(key)
        out.extend(_apply_mask(raw_payload, key))
    else:
        out.extend(raw_payload)

    return bytes(out)


def decode_ws_frame(raw: bytes) -> WSFrame:
    """Decode one RFC 6455 WebSocket frame with strict explicit bounds checking."""
    buf_len = len(raw)
    if buf_len < 2:
        raise WSFrameError(f"Frame too short ({buf_len} bytes); need >= 2 bytes")

    b0 = raw[0]
    b1 = raw[1]
    fin = bool(b0 & 0x80)
    opcode = b0 & 0x0F
    masked = bool(b1 & 0x80)
    length_code = b1 & 0x7F
    offset = 2

    if length_code == 126:
        if buf_len < offset + 2:
            raise WSFrameError("Truncated 16-bit extended payload length")
        (payload_len,) = struct.unpack("!H", raw[offset : offset + 2])
        offset += 2
    elif length_code == 127:
        if buf_len < offset + 8:
            raise WSFrameError("Truncated 64-bit extended payload length")
        (payload_len,) = struct.unpack("!Q", raw[offset : offset + 8])
        offset += 8
    else:
        payload_len = length_code

    masking_key: bytes | None = None
    if masked:
        if buf_len < offset + 4:
            raise WSFrameError("Truncated 4-byte masking key")
        masking_key = raw[offset : offset + 4]
        offset += 4

    if buf_len < offset + payload_len:
        raise WSFrameError(
            f"Truncated payload: expected {payload_len} bytes, got {buf_len - offset}"
        )

    payload_raw = raw[offset : offset + payload_len]
    payload = _apply_mask(payload_raw, masking_key) if masking_key is not None else payload_raw
    return WSFrame(
        fin=fin,
        opcode=opcode,
        masked=masked,
        masking_key=masking_key,
        payload=payload,
        total_bytes=offset + payload_len,
    )
