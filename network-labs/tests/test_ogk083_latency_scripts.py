"""Tests for OGK-083: policy propagation <= 60s and single-WS emergency latency < 5s."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import socket
import struct
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

LABS_DIR = Path(__file__).resolve().parents[1]
if str(LABS_DIR) not in sys.path:
    sys.path.insert(0, str(LABS_DIR))

from scripts.measure_emergency_latency import measure_emergency_latency_async  # noqa: E402
from scripts.measure_policy_propagation import measure_policy_propagation  # noqa: E402

WS_MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _encode_ws_text(payload: str) -> bytes:
    data = payload.encode("utf-8")
    n = len(data)
    if n < 126:
        return struct.pack("!BB", 0x81, n) + data
    return struct.pack("!BBH", 0x81, 126, n) + data


def test_measure_policy_propagation_loopback() -> None:
    state = {"version": 0}

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            raw = json.dumps({"version": state["version"]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            if length:
                _ = self.rfile.read(length)
            if self.path == "/auth/login":
                body = {"csrf_token": "csrf-ok"}
            else:
                assert self.headers.get("X-CSRF-Token") == "csrf-ok"
                state["version"] += 1
                body = {"version": state["version"]}
            raw = json.dumps(body).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        res = measure_policy_propagation(
            base_url=f"http://127.0.0.1:{port}",
            email="p@example.com",
            password="pass",
            device_id="dev-1",
            device_token="jwt-1",
            rounds=3,
            poll_interval_sec=0.05,
        )
        assert res["rounds"] == 3
        assert res["passed_sla_60s"] is True
        assert res["max_ms"] < 2000.0
    finally:
        srv.shutdown()
        srv.server_close()


def test_measure_emergency_latency_single_ws_concurrent_post() -> None:
    async def _run():
        ws_writer_holder: dict[str, asyncio.StreamWriter] = {}

        async def _handle_conn(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
            req_line = (await reader.readline()).decode("ascii")
            headers: dict[str, str] = {}
            while True:
                line = await reader.readline()
                if line in (b"\r\n", b"\n", b""):
                    break
                if b":" in line:
                    k, v = line.decode("ascii").split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            if "/commands/ws/" in req_line:
                sec_key = headers["sec-websocket-key"]
                accept = base64.b64encode(
                    hashlib.sha1((sec_key + WS_MAGIC).encode("ascii")).digest()
                ).decode("ascii")
                writer.write(
                    (
                        "HTTP/1.1 101 Switching Protocols\r\n"
                        "Upgrade: websocket\r\n"
                        "Connection: Upgrade\r\n"
                        f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                    ).encode("ascii")
                )
                await writer.drain()
                ws_writer_holder["ws"] = writer
                try:
                    await reader.read()
                finally:
                    ws_writer_holder.pop("ws", None)
                return

            content_len = int(headers.get("content-length", "0"))
            body_raw = await reader.readexactly(content_len) if content_len else b"{}"
            if "/auth/login" in req_line:
                resp_json = json.dumps({"csrf_token": "csrf-ws"})
            else:
                assert headers.get("x-csrf-token") == "csrf-ws"
                ws = ws_writer_holder["ws"]
                ws.write(_encode_ws_text(body_raw.decode("utf-8")))
                await ws.drain()
                resp_json = json.dumps({"delivered": True})

            resp = (
                "HTTP/1.1 200 OK\r\n"
                "Content-Type: application/json\r\n"
                f"Content-Length: {len(resp_json)}\r\n"
                "Connection: close\r\n\r\n"
                f"{resp_json}"
            ).encode("utf-8")
            writer.write(resp)
            await writer.drain()
            writer.close()

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()

        server = await asyncio.start_server(_handle_conn, "127.0.0.1", port)
        try:
            stats = await measure_emergency_latency_async(
                base_url=f"http://127.0.0.1:{port}",
                email="p@example.com",
                password="pass",
                device_id="dev-1",
                device_token="jwt-1",
                rounds=3,
            )
            assert stats["rounds"] == 3
            assert stats["passed_sla_5s"] is True
            assert stats["max_ms"] < 2000.0
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(_run())
