"""UDP echo server with configurable simulated drop rate (OGK-092)."""

from __future__ import annotations

import os
import random
import socket
import threading


class UdpEchoServer:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 0,
        drop_rate: float | None = None,
        seed: int = 42,
    ) -> None:
        self.host = host
        self.port = int(port)
        env_drop = float(os.environ.get("SIMULATED_DROP_RATE", "0.1"))
        self.drop_rate = env_drop if drop_rate is None else float(drop_rate)
        self._rng = random.Random(seed)
        self.bound_port: int | None = None
        self._sock: socket.socket | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind((self.host, self.port))
        sock.settimeout(0.2)
        self._sock = sock
        self.bound_port = sock.getsockname()[1]
        self._stop.clear()
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)
        self._thread.start()

    def _serve_loop(self) -> None:
        assert self._sock is not None
        while not self._stop.is_set():
            try:
                data, addr = self._sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if self._rng.random() < self.drop_rate:
                continue  # Simulate unreliable UDP datagram drop
            self._sock.sendto(data, addr)

    def stop(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)


if __name__ == "__main__":
    srv = UdpEchoServer("127.0.0.1", 19002)
    srv.start()
    print(f"UDP Echo listening on 127.0.0.1:{srv.bound_port} (drop_rate={srv.drop_rate})")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        srv.stop()
