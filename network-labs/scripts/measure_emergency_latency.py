"""Benchmark Emergency WebSocket Command Latency using 1 persistent WS + parallel POST (<5s)."""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import ssl
import struct
import time
from typing import Any
from urllib.parse import urlparse

from scripts.measure_policy_propagation import build_opener, http_json


async def _recv_ws_frame(reader: asyncio.StreamReader) -> str:
    """Read a single RFC 6455 text/control frame and return decoded JSON text payload."""
    while True:
        hdr = await reader.readexactly(2)
        opcode = hdr[0] & 0x0F
        masked = bool(hdr[1] & 0x80)
        length = hdr[1] & 0x7F
        if length == 126:
            length = struct.unpack("!H", await reader.readexactly(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", await reader.readexactly(8))[0]
        mask_key = await reader.readexactly(4) if masked else b""
        payload = bytearray(await reader.readexactly(length))
        if masked:
            for idx in range(len(payload)):
                payload[idx] ^= mask_key[idx % 4]
        if opcode == 0x8:  # close frame
            raise EOFError("WebSocket closed by server")
        if opcode in (0x9, 0xA):  # ping/pong
            continue
        return payload.decode("utf-8")


async def measure_emergency_latency_async(
    base_url: str,
    email: str,
    password: str,
    device_id: str,
    device_token: str,
    ca_cert: str | None = None,
    rounds: int = 3,
) -> dict[str, Any]:
    """Open 1 WebSocket connection and concurrently fire POST /commands/send/{device_id}."""
    base = base_url.rstrip("/")
    parsed = urlparse(base)
    host = parsed.hostname or "127.0.0.1"
    use_tls = parsed.scheme == "https"
    port = parsed.port or (443 if use_tls else 80)

    opener, ssl_ctx = build_opener(ca_cert=ca_cert)
    _, login_data = await asyncio.to_thread(
        http_json,
        opener,
        f"{base}/auth/login",
        "POST",
        {"email": email, "password": password},
    )
    csrf_tok = login_data["csrf_token"]

    connect_ssl = ssl_ctx if use_tls else None
    if use_tls and connect_ssl is None:
        connect_ssl = ssl.create_default_context()

    reader, writer = await asyncio.open_connection(host, port, ssl=connect_ssl)
    try:
        ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
        handshake = (
            f"GET /commands/ws/{device_id} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            f"Authorization: Bearer {device_token}\r\n"
            "\r\n"
        )
        writer.write(handshake.encode("ascii"))
        await writer.drain()

        status_line = (await reader.readline()).decode("ascii", errors="replace").strip()
        if "101" not in status_line:
            raise RuntimeError(f"WebSocket handshake thất bại: {status_line}")
        while True:
            hdr_line = await reader.readline()
            if hdr_line in (b"\r\n", b"\n", b""):
                break

        latencies_ms: list[float] = []
        for idx in range(rounds):
            cmd_payload = {"type": "add_minutes", "minutes": 5 + idx}

            def _send_post() -> dict[str, Any]:
                _, data = http_json(
                    opener,
                    f"{base}/commands/send/{device_id}",
                    method="POST",
                    payload=cmd_payload,
                    headers={"X-CSRF-Token": csrf_tok},
                )
                return data

            t0 = time.perf_counter()
            post_task = asyncio.create_task(asyncio.to_thread(_send_post))
            raw_ws_msg = await asyncio.wait_for(_recv_ws_frame(reader), timeout=5.0)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            await post_task

            received = json.loads(raw_ws_msg)
            if received.get("type") != "add_minutes":
                raise AssertionError(f"Unexpected command pushed: {received}")
            latencies_ms.append(elapsed_ms)

        return {
            "rounds": rounds,
            "min_ms": round(min(latencies_ms), 2),
            "avg_ms": round(sum(latencies_ms) / len(latencies_ms), 2),
            "max_ms": round(max(latencies_ms), 2),
            "passed_sla_5s": max(latencies_ms) < 5000.0,
        }
    finally:
        writer.close()
        await writer.wait_closed()


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark OGK-083 Emergency WS Latency (<5s)")
    parser.add_argument("--base-url", default="https://127.0.0.1:8443")
    parser.add_argument("--ca-cert", default=None)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--device-id", required=True)
    parser.add_argument("--device-token", required=True)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()

    result = asyncio.run(
        measure_emergency_latency_async(
            base_url=args.base_url,
            email=args.email,
            password=args.password,
            device_id=args.device_id,
            device_token=args.device_token,
            ca_cert=args.ca_cert,
            rounds=args.rounds,
        )
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
