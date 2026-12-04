"""RFC 1035 DNS packet inspector and live UDP capture helper (OGK-093)."""

from __future__ import annotations

import ipaddress
import socket
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
AGENT_DIR = ROOT_DIR / "openguard-agent"
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from agent.core.dns_proxy.dns_packet import (  # noqa: E402
    QTYPE_A,
    QTYPE_AAAA,
    QTYPE_CNAME,
    QTYPE_HTTPS,
    RCODE_NOERROR,
    RCODE_NXDOMAIN,
    RCODE_SERVFAIL,
    ResourceRecord,
    parse_full_message,
)
from shared.network_constants import DNS_PROXY_PORT, LOOPBACK_IP  # noqa: E402

_QTYPE_NAMES = {
    QTYPE_A: "A",
    QTYPE_CNAME: "CNAME",
    QTYPE_AAAA: "AAAA",
    QTYPE_HTTPS: "HTTPS",
}

_RCODE_NAMES = {
    RCODE_NOERROR: "NOERROR",
    2: "SERVFAIL",
    RCODE_SERVFAIL: "SERVFAIL",
    RCODE_NXDOMAIN: "NXDOMAIN",
}


def format_rdata(rr: ResourceRecord) -> str:
    """Format DNS ResourceRecord rdata into human-readable string."""
    if rr.rtype == QTYPE_A and len(rr.rdata) == 4:
        return str(ipaddress.IPv4Address(rr.rdata))
    if rr.rtype == QTYPE_AAAA and len(rr.rdata) == 16:
        return str(ipaddress.IPv6Address(rr.rdata))
    return rr.rdata.hex()


def format_dns_packet_text(raw: bytes) -> str:
    """Parse RFC 1035 wire bytes and format header, question, and answers."""
    msg = parse_full_message(raw)
    qr = "Response" if msg.is_response else "Query"
    rcode_str = _RCODE_NAMES.get(msg.rcode, f"RCODE({msg.rcode})")
    qtype_str = _QTYPE_NAMES.get(msg.qtype, f"TYPE{msg.qtype}")

    lines = [
        (
            f"DNS {qr}: txn_id=0x{msg.transaction_id:04x}, "
            f"opcode={msg.opcode}, rd={int(msg.recursion_desired)}, rcode={rcode_str}"
        ),
        f"  Questions ({len(msg.questions)}): {msg.qname} IN {qtype_str}",
        f"  Answers ({len(msg.answers)}):",
    ]
    for ans in msg.answers:
        atype = _QTYPE_NAMES.get(ans.rtype, f"TYPE{ans.rtype}")
        lines.append(f"    - {ans.name} IN {atype} TTL={ans.ttl} -> {format_rdata(ans)}")
    return "\n".join(lines)


def dump_udp_dns_once(
    listen_host: str = LOOPBACK_IP,
    listen_port: int = DNS_PROXY_PORT,
    timeout_sec: float = 5.0,
) -> str:
    """Bind a UDP socket briefly to inspect one incoming DNS packet."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout_sec)
        sock.bind((listen_host, listen_port))
        data, addr = sock.recvfrom(4096)
    return f"From {addr[0]}:{addr[1]}\n{format_dns_packet_text(data)}"


def main() -> int:
    try:
        print(dump_udp_dns_once())
        return 0
    except OSError as exc:
        print(f"Cannot bind UDP {LOOPBACK_IP}:{DNS_PROXY_PORT}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
