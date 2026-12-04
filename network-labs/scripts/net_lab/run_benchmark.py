"""Run experimental TCP vs UDP benchmark and Polling vs Push latency comparison."""

from __future__ import annotations

import json
import socket
import time

from shared.protocol_benchmark import (
    BenchmarkSummary,
    compare_polling_vs_push,
    summarize_samples,
)

from scripts.net_lab.tcp_echo_server import TcpEchoServer
from scripts.net_lab.udp_echo_server import UdpEchoServer


def probe_tcp(host: str, port: int, count: int = 50, timeout: float = 0.5) -> BenchmarkSummary:
    rtts_ms: list[float] = []
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        for idx in range(count):
            payload = f"ping-{idx:04d}".encode("ascii")
            t0 = time.perf_counter()
            sock.sendall(payload)
            echoed = sock.recv(len(payload))
            if echoed == payload:
                rtts_ms.append((time.perf_counter() - t0) * 1000.0)
    return summarize_samples("TCP", count, rtts_ms)


def probe_udp(host: str, port: int, count: int = 50, timeout: float = 0.03) -> BenchmarkSummary:
    rtts_ms: list[float] = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        for idx in range(count):
            payload = f"ping-{idx:04d}".encode("ascii")
            t0 = time.perf_counter()
            sock.sendto(payload, (host, port))
            try:
                echoed, _ = sock.recvfrom(1024)
                if echoed == payload:
                    rtts_ms.append((time.perf_counter() - t0) * 1000.0)
            except socket.timeout:
                continue
    return summarize_samples("UDP", count, rtts_ms)


def run_tcp_vs_udp_experiment(count: int = 50, udp_drop_rate: float = 0.1) -> dict:
    tcp_srv = TcpEchoServer("127.0.0.1", 0)
    udp_srv = UdpEchoServer("127.0.0.1", 0, drop_rate=udp_drop_rate, seed=42)
    tcp_srv.start()
    udp_srv.start()
    try:
        assert tcp_srv.bound_port is not None and udp_srv.bound_port is not None
        tcp_res = probe_tcp("127.0.0.1", tcp_srv.bound_port, count=count)
        udp_res = probe_udp("127.0.0.1", udp_srv.bound_port, count=count)
    finally:
        tcp_srv.stop()
        udp_srv.stop()

    ws_vs_poll = compare_polling_vs_push(
        heartbeat_interval_sec=60.0,
        ws_rtt_ms=tcp_res.avg_rtt_ms or 5.0,
    )
    return {
        "tcp": tcp_res.__dict__,
        "udp": udp_res.__dict__,
        "polling_vs_push": ws_vs_poll,
    }


if __name__ == "__main__":
    print(json.dumps(run_tcp_vs_udp_experiment(), indent=2))
