"""Textbook raw TCP socket server (socket -> bind -> listen -> accept) (OGK-100)."""

from __future__ import annotations

import socket
import threading

from shared.network_constants import LOOPBACK_IP


class RawTCPServer:
    """Clean single/multi-client textbook TCP echo/ack server."""

    def __init__(self, host: str = LOOPBACK_IP, port: int = 0) -> None:
        self.host = host
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((host, int(port)))
        self._sock.listen(8)
        self._sock.settimeout(0.5)
        self.port = int(self._sock.getsockname()[1])
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def _handle_client(self, conn: socket.socket) -> None:
        with conn:
            conn.settimeout(2.0)
            while not self._stop_event.is_set():
                try:
                    data = conn.recv(4096)
                except (TimeoutError, OSError):
                    break
                if not data:
                    break
                conn.sendall(b"ACK:" + data)

    def _serve(self) -> None:
        while not self._stop_event.is_set():
            try:
                conn, _addr = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            worker = threading.Thread(target=self._handle_client, args=(conn,), daemon=True)
            worker.start()

    def start(self) -> None:
        """Start accept loop in background daemon thread."""
        self._thread = threading.Thread(target=self._serve, daemon=True, name="RawTCPServer")
        self._thread.start()

    def stop(self) -> None:
        """Stop server loop and close listening socket."""
        self._stop_event.set()
        self._sock.close()
        if self._thread is not None:
            self._thread.join(timeout=2.0)


def main() -> int:
    srv = RawTCPServer(host=LOOPBACK_IP, port=19001)
    srv.start()
    print(f"RawTCPServer listening on {srv.host}:{srv.port}")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        srv.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
