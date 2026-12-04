"""Manual RFC 1035 DNS packet parser & builder using Python's ``struct`` module."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

QTYPE_A = 1
QTYPE_CNAME = 5
QTYPE_AAAA = 28
QTYPE_HTTPS = 65
QCLASS_IN = 1

FLAG_QR_RESPONSE = 0x8000
FLAG_TC = 0x0200
FLAG_RD = 0x0100
FLAG_RA = 0x0080
RCODE_NOERROR = 0
RCODE_SERVFAIL = 2
RCODE_NXDOMAIN = 3
MAX_COMPRESSION_JUMPS = 16


class DNSParseError(Exception):
    """Raised on malformed, truncated, or pointer-loop DNS wire packets."""


@dataclass
class DNSQuestion:
    qname: str
    qtype: int
    qclass: int


@dataclass
class ResourceRecord:
    name: str
    rtype: int
    rclass: int
    ttl: int
    rdata: bytes


@dataclass
class DNSMessage:
    txn_id: int
    flags: int
    qname: str
    qtype: int
    qclass: int
    raw_question: bytes = b""
    questions: list[DNSQuestion] = field(default_factory=list)
    answers: list[ResourceRecord] = field(default_factory=list)

    @property
    def transaction_id(self) -> int:
        return self.txn_id

    @property
    def is_response(self) -> bool:
        return bool(self.flags & FLAG_QR_RESPONSE)

    @property
    def opcode(self) -> int:
        return (self.flags >> 11) & 0x0F

    @property
    def recursion_desired(self) -> bool:
        return bool(self.flags & FLAG_RD)

    @property
    def rcode(self) -> int:
        return self.flags & 0x0F

    @property
    def is_truncated(self) -> bool:
        return bool(self.flags & FLAG_TC)

    def min_ttl(self, default: int = 60) -> int:
        ttls = [a.ttl for a in self.answers if a.ttl > 0]
        return min(ttls) if ttls else default


def encode_domain_name(name: str) -> bytes:
    """Encode a domain name into length-prefixed DNS wire labels terminated by 0x00."""
    cleaned = name.rstrip(".")
    if not cleaned:
        return b"\x00"
    out = bytearray()
    for label in cleaned.split("."):
        enc = label.encode("ascii")
        if not enc or len(enc) > 63:
            raise DNSParseError(f"Nhãn tên miền không hợp lệ: {label!r}")
        out.append(len(enc))
        out.extend(enc)
    out.append(0)
    return bytes(out)


def decode_domain_name(data: bytes, offset: int) -> tuple[str, int]:
    """Decode an RFC 1035 §4.1.4 name with compression pointer loop protection."""
    labels: list[str] = []
    original_offset: int | None = None
    jumped = False
    visited: set[int] = set()
    jumps = 0

    while True:
        if offset < 0 or offset >= len(data):
            raise DNSParseError("Vượt quá biên gói tin khi đọc nhãn DNS")
        length = data[offset]
        if length == 0:
            offset += 1
            break
        if (length & 0xC0) == 0xC0:
            if offset + 1 >= len(data):
                raise DNSParseError("Con trỏ nén bị cắt cụt")
            pointer = ((length & 0x3F) << 8) | data[offset + 1]
            if pointer in visited or jumps >= MAX_COMPRESSION_JUMPS:
                raise DNSParseError("Phát hiện vòng lặp con trỏ nén DNS")
            if pointer >= len(data):
                raise DNSParseError("Con trỏ nén trỏ ra ngoài gói tin")
            visited.add(pointer)
            jumps += 1
            if not jumped:
                original_offset = offset + 2
            offset = pointer
            jumped = True
            continue
        if (length & 0xC0) != 0:
            raise DNSParseError("Label header bit không hợp lệ")
        offset += 1
        if offset + length > len(data):
            raise DNSParseError("Độ dài nhãn vượt quá kích thước gói tin")
        labels.append(data[offset : offset + length].decode("ascii", errors="replace"))
        offset += length

    return ".".join(labels), (original_offset if jumped and original_offset is not None else offset)


def parse_query(data: bytes) -> DNSMessage:
    if len(data) < 12:
        raise DNSParseError("Gói tin DNS ngắn hơn 12 byte")
    txn_id, flags, qdcount, *_ = struct.unpack("!HHHHHH", data[:12])
    if qdcount < 1:
        raise DNSParseError("Không có Question section")
    qname, offset = decode_domain_name(data, 12)
    if offset + 4 > len(data):
        raise DNSParseError("Question section bị cắt cụt")
    qtype, qclass = struct.unpack("!HH", data[offset : offset + 4])
    return DNSMessage(
        txn_id=txn_id,
        flags=flags,
        qname=qname,
        qtype=qtype,
        qclass=qclass,
        raw_question=data[12 : offset + 4],
        questions=[DNSQuestion(qname=qname, qtype=qtype, qclass=qclass)],
    )


def parse_full_message(data: bytes) -> DNSMessage:
    msg = parse_query(data)
    _, _, qdcount, ancount, _, _ = struct.unpack("!HHHHHH", data[:12])
    offset = 12 + len(msg.raw_question)
    # Skip additional questions if any
    for _ in range(max(0, qdcount - 1)):
        _, offset = decode_domain_name(data, offset)
        if offset + 4 > len(data):
            raise DNSParseError("Extra Question section bị cắt cụt")
        offset += 4

    answers: list[ResourceRecord] = []
    for _ in range(ancount):
        name, offset = decode_domain_name(data, offset)
        if offset + 10 > len(data):
            raise DNSParseError("Answer RR header bị cắt cụt")
        rtype, rclass, ttl, rdlength = struct.unpack("!HHIH", data[offset : offset + 10])
        offset += 10
        if offset + rdlength > len(data):
            raise DNSParseError("Answer RDATA vượt quá độ dài gói tin")
        rdata = data[offset : offset + rdlength]
        offset += rdlength
        answers.append(ResourceRecord(name, rtype, rclass, ttl, rdata))
    msg.answers = answers
    return msg


def _build_header(txn_id: int, flags: int, qdcount: int, ancount: int) -> bytes:
    return struct.pack("!HHHHHH", txn_id, flags, qdcount, ancount, 0, 0)


def build_query(qname: str, qtype: int = QTYPE_A, txn_id: int = 0x1234, rd: bool = True) -> bytes:
    flags = FLAG_RD if rd else 0
    question = encode_domain_name(qname) + struct.pack("!HH", qtype, QCLASS_IN)
    return _build_header(txn_id, flags, 1, 0) + question


def build_nxdomain_response(query: DNSMessage) -> bytes:
    flags = FLAG_QR_RESPONSE | FLAG_RA | (query.flags & FLAG_RD) | RCODE_NXDOMAIN
    return _build_header(query.txn_id, flags, 1, 0) + query.raw_question


def build_servfail_response(query: DNSMessage) -> bytes:
    flags = FLAG_QR_RESPONSE | FLAG_RA | (query.flags & FLAG_RD) | RCODE_SERVFAIL
    return _build_header(query.txn_id, flags, 1, 0) + query.raw_question


def build_nodata_response(query: DNSMessage) -> bytes:
    """Return NOERROR with 0 Answers (blocks IPv6 AAAA / HTTP3 HTTPS bypass)."""
    flags = FLAG_QR_RESPONSE | FLAG_RA | (query.flags & FLAG_RD) | RCODE_NOERROR
    return _build_header(query.txn_id, flags, 1, 0) + query.raw_question


def _pack_ipv4(ip: str) -> bytes:
    parts = [int(x) for x in ip.split(".")]
    if len(parts) != 4 or any(p < 0 or p > 255 for p in parts):
        raise DNSParseError(f"Địa chỉ IPv4 không hợp lệ: {ip!r}")
    return struct.pack("!BBBB", *parts)


def build_a_response(query: DNSMessage, ip_list: list[str], ttl: int = 300) -> bytes:
    flags = FLAG_QR_RESPONSE | FLAG_RA | (query.flags & FLAG_RD) | RCODE_NOERROR
    header = _build_header(query.txn_id, flags, 1, len(ip_list))
    name_ptr = struct.pack("!H", 0xC00C)
    body = bytearray(query.raw_question)
    for ip in ip_list:
        rdata = _pack_ipv4(ip)
        body.extend(name_ptr + struct.pack("!HHIH", QTYPE_A, QCLASS_IN, ttl, len(rdata)) + rdata)
    return header + bytes(body)


def build_cname_a_response(
    query: DNSMessage, cname_target: str, ip_list: list[str], ttl: int = 300
) -> bytes:
    flags = FLAG_QR_RESPONSE | FLAG_RA | (query.flags & FLAG_RD) | RCODE_NOERROR
    header = _build_header(query.txn_id, flags, 1, 1 + len(ip_list))
    name_ptr = struct.pack("!H", 0xC00C)
    cname_rdata = encode_domain_name(cname_target)
    body = bytearray(query.raw_question)
    body.extend(
        name_ptr + struct.pack("!HHIH", QTYPE_CNAME, QCLASS_IN, ttl, len(cname_rdata)) + cname_rdata
    )
    for ip in ip_list:
        rdata = _pack_ipv4(ip)
        body.extend(cname_rdata + struct.pack("!HHIH", QTYPE_A, QCLASS_IN, ttl, len(rdata)) + rdata)
    return header + bytes(body)


def set_transaction_id(raw_response: bytes, new_txn_id: int) -> bytes:
    return struct.pack("!H", new_txn_id) + raw_response[2:]
