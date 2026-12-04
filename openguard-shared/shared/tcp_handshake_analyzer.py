"""RFC 793 TCP Three-Way Handshake (SYN -> SYN-ACK -> ACK) analyzer & RTT estimator."""

from __future__ import annotations

from dataclasses import dataclass, field

TCP_FIN = 0x01
TCP_SYN = 0x02
TCP_RST = 0x04
TCP_PSH = 0x08
TCP_ACK = 0x10


def normalize_tcp_flags(flags: int | str) -> set[str]:
    """Normalize integer TCP flag bitmask or textual flags ('SYN-ACK', 'SA') to flag names."""
    if isinstance(flags, int):
        out: set[str] = set()
        if flags & TCP_SYN:
            out.add("SYN")
        if flags & TCP_ACK:
            out.add("ACK")
        if flags & TCP_RST:
            out.add("RST")
        if flags & TCP_FIN:
            out.add("FIN")
        return out

    upper = str(flags).strip().upper()
    if upper == "S":
        return {"SYN"}
    if upper in ("SA", "SYN-ACK", "SYN,ACK"):
        return {"SYN", "ACK"}
    if upper == "A":
        return {"ACK"}
    out = set()
    for name in ("SYN", "ACK", "RST", "FIN", "PSH"):
        if name in upper:
            out.add(name)
    return out


@dataclass
class TcpPacketSummary:
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    seq: int
    ack: int
    flags: int | str
    ts_ms: float


@dataclass
class HandshakeReport:
    complete: bool
    reason: str
    rtt_ms: float | None = None
    client_isn: int | None = None
    server_isn: int | None = None
    steps_seen: list[str] = field(default_factory=list)


def analyze_handshake(packets: list[TcpPacketSummary]) -> HandshakeReport:
    """Analyze TCP packet sequence verifying SYN -> SYN-ACK -> ACK per RFC 793 seq/ack rules."""
    steps: list[str] = []
    client_isn: int | None = None
    server_isn: int | None = None
    syn_ts: float | None = None
    rtt_ms: float | None = None
    client_key: tuple[str, int, str, int] | None = None

    for pkt in sorted(packets, key=lambda p: p.ts_ms):
        fset = normalize_tcp_flags(pkt.flags)
        if "RST" in fset:
            return HandshakeReport(
                complete=False,
                reason="Kết nối bị reset (RST) trong lúc bắt tay TCP",
                rtt_ms=rtt_ms,
                client_isn=client_isn,
                server_isn=server_isn,
                steps_seen=steps,
            )

        if client_isn is None:
            if "SYN" in fset and "ACK" not in fset:
                client_isn = pkt.seq
                syn_ts = pkt.ts_ms
                client_key = (pkt.src_ip, pkt.src_port, pkt.dst_ip, pkt.dst_port)
                steps.append("SYN")
            continue

        if server_isn is None:
            is_reverse = client_key == (pkt.dst_ip, pkt.dst_port, pkt.src_ip, pkt.src_port)
            if is_reverse and "SYN" in fset and "ACK" in fset:
                expected_ack = (client_isn + 1) & 0xFFFFFFFF
                if pkt.ack != expected_ack:
                    return HandshakeReport(
                        complete=False,
                        reason=f"SYN-ACK sai số ack: kỳ vọng {expected_ack}, thực tế {pkt.ack}",
                        client_isn=client_isn,
                        steps_seen=steps,
                    )
                server_isn = pkt.seq
                rtt_ms = max(0.0, float(pkt.ts_ms) - float(syn_ts or pkt.ts_ms))
                steps.append("SYN-ACK")
            continue

        is_client = client_key == (pkt.src_ip, pkt.src_port, pkt.dst_ip, pkt.dst_port)
        if is_client and "ACK" in fset and "SYN" not in fset:
            exp_seq = (client_isn + 1) & 0xFFFFFFFF
            exp_ack = (server_isn + 1) & 0xFFFFFFFF
            if pkt.seq != exp_seq or pkt.ack != exp_ack:
                return HandshakeReport(
                    complete=False,
                    reason=(
                        f"ACK bước 3 sai seq/ack: kỳ vọng ({exp_seq}, {exp_ack}), "
                        f"thực tế ({pkt.seq}, {pkt.ack})"
                    ),
                    rtt_ms=rtt_ms,
                    client_isn=client_isn,
                    server_isn=server_isn,
                    steps_seen=steps,
                )
            steps.append("ACK")
            return HandshakeReport(
                complete=True,
                reason="Bắt tay 3 bước TCP thành công (RFC 793)",
                rtt_ms=round(rtt_ms or 0.0, 3),
                client_isn=client_isn,
                server_isn=server_isn,
                steps_seen=steps,
            )

    if client_isn is None:
        return HandshakeReport(complete=False, reason="Thiếu gói SYN mở đầu", steps_seen=steps)
    if server_isn is None:
        return HandshakeReport(
            complete=False,
            reason="Thiếu gói SYN-ACK phản hồi từ Server",
            client_isn=client_isn,
            steps_seen=steps,
        )
    return HandshakeReport(
        complete=False,
        reason="Thiếu gói ACK bước 3 từ Client",
        rtt_ms=rtt_ms,
        client_isn=client_isn,
        server_isn=server_isn,
        steps_seen=steps,
    )
