"""Textbook raw TCP socket client (socket -> connect -> sendall -> recv) (OGK-100)."""

from __future__ import annotations

import socket

from shared.network_constants import LOOPBACK_IP


def send_tcp_message(
    host: str,
    port: int,
    message: bytes,
    timeout_sec: float = 3.0,
) -> bytes:
    """Connect to TCP server, send payload bytes, and read reply."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout_sec)
        sock.connect((host, int(port)))
        sock.sendall(message)
        return sock.recv(4096)


def main() -> int:
    reply = send_tcp_message(LOOPBACK_IP, 19001, b"hello openguard")
    print(reply.decode("utf-8", errors="replace"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
