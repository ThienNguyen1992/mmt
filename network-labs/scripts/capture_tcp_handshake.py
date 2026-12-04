"""Capture TCP 3-way handshake packets on Server HTTPS port (8443) via Scapy/Npcap."""

from __future__ import annotations

import argparse

from shared.network_constants import HTTPS_API_PORT
from shared.tcp_handshake_analyzer import TcpPacketSummary, analyze_handshake


def capture_and_analyze(port: int = HTTPS_API_PORT, count: int = 10, timeout: int = 15) -> dict:
    try:
        from scapy.all import IP, TCP, sniff  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "Scapy/Npcap chưa được cài đặt trong môi trường này (chỉ dùng cho demo live)."
        ) from exc

    pkts = sniff(filter=f"tcp port {port}", count=count, timeout=timeout)
    summaries: list[TcpPacketSummary] = []
    for pkt in pkts:
        if IP in pkt and TCP in pkt:
            ip_l, tcp_l = pkt[IP], pkt[TCP]
            summaries.append(
                TcpPacketSummary(
                    src_ip=str(ip_l.src),
                    dst_ip=str(ip_l.dst),
                    src_port=int(tcp_l.sport),
                    dst_port=int(tcp_l.dport),
                    seq=int(tcp_l.seq),
                    ack=int(tcp_l.ack),
                    flags=int(tcp_l.flags),
                    ts_ms=float(pkt.time) * 1000.0,
                )
            )
    report = analyze_handshake(summaries)
    return {
        "captured": len(summaries),
        "complete": report.complete,
        "reason": report.reason,
        "rtt_ms": report.rtt_ms,
        "steps_seen": report.steps_seen,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Capture TCP handshake on OpenGuard HTTPS port")
    parser.add_argument("--port", type=int, default=HTTPS_API_PORT)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--timeout", type=int, default=15)
    args = parser.parse_args()
    print(capture_and_analyze(port=args.port, count=args.count, timeout=args.timeout))


if __name__ == "__main__":
    main()
