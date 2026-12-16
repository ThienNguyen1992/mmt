"""Trình phân tích và đóng gói bản tin DNS theo chuẩn RFC 1035 bằng module ``struct``."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

# Mã loại bản ghi DNS cho địa chỉ IPv4 (A).
QTYPE_A = 1
# Mã loại bản ghi DNS cho tên miền bí danh (CNAME).
QTYPE_CNAME = 5
# Mã loại bản ghi DNS cho địa chỉ IPv6 (AAAA).
QTYPE_AAAA = 28
# Mã loại bản ghi DNS cho dịch vụ HTTPS/SVCB (HTTP/3).
QTYPE_HTTPS = 65
# Lớp truy vấn Internet chuẩn (IN).
QCLASS_IN = 1

# Cờ đánh dấu gói tin là phản hồi DNS (QR=1).
FLAG_QR_RESPONSE = 0x8000
# Cờ báo gói tin bị cắt ngắn do vượt kích thước UDP (TC=1).
FLAG_TC = 0x0200
# Cờ yêu cầu phân giải đệ quy từ client (RD=1).
FLAG_RD = 0x0100
# Cờ báo máy chủ hỗ trợ phân giải đệ quy (RA=1).
FLAG_RA = 0x0080
# Mã phản hồi thành công (NOERROR).
RCODE_NOERROR = 0
# Mã lỗi máy chủ DNS phía trên (SERVFAIL).
RCODE_SERVFAIL = 2
# Mã báo tên miền không tồn tại (NXDOMAIN).
RCODE_NXDOMAIN = 3
# Giới hạn số lần nhảy con trỏ nén tên miền để tránh vòng lặp vô hạn (RFC 1035).
MAX_COMPRESSION_JUMPS = 16


class DNSParseError(Exception):
    """Ngoại lệ phát sinh khi gói tin DNS sai định dạng, bị cắt cụt hoặc lặp con trỏ nén."""


@dataclass
class DNSQuestion:
    """Đại diện cho một mục câu hỏi (Question) trong gói tin DNS."""

    qname: str
    qtype: int
    qclass: int


@dataclass
class ResourceRecord:
    """Đại diện cho một bản ghi tài nguyên (Resource Record) trong phần Answer DNS."""

    name: str
    rtype: int
    rclass: int
    ttl: int
    rdata: bytes


@dataclass
class DNSMessage:
    """Cấu trúc dữ liệu đại diện cho một thông điệp DNS đã được phân tích."""

    txn_id: int
    flags: int
    qname: str
    qtype: int
    qclass: int
    raw_question: bytes = b""
    questions: list[DNSQuestion] = field(default_factory=list)
    answers: list[ResourceRecord] = field(default_factory=list)

    # Các bước thực hiện:
    # 1. Trả về giá trị thuộc tính txn_id của bản tin DNS.
    @property
    def transaction_id(self) -> int:
        """Trả về mã giao dịch DNS (Transaction ID) 16-bit của gói tin.

        Ví dụ Input: msg = DNSMessage(txn_id=0x1234, flags=0x0100, qname="a.com", qtype=1, qclass=1)
        Ví dụ Output: 4660
        """
        return self.txn_id

    # Các bước thực hiện:
    # 1. Kiểm tra bit FLAG_QR_RESPONSE trong trường flags để xác định gói phản hồi.
    @property
    def is_response(self) -> bool:
        """Kiểm tra gói tin có phải là phản hồi DNS hay không dựa vào cờ QR.

        Ví dụ Input: msg (flags=0x8180)
        Ví dụ Output: True
        """
        return bool(self.flags & FLAG_QR_RESPONSE)

    # Các bước thực hiện:
    # 1. Dịch phải 11 bit và che 4 bit thấp của trường flags để lấy mã Opcode.
    @property
    def opcode(self) -> int:
        """Trích xuất mã thao tác (Opcode) 4-bit từ trường flags của header DNS.

        Ví dụ Input: msg (flags=0x0100)
        Ví dụ Output: 0
        """
        return (self.flags >> 11) & 0x0F

    # Các bước thực hiện:
    # 1. Kiểm tra bit FLAG_RD trong trường flags để biết client có yêu cầu đệ quy không.
    @property
    def recursion_desired(self) -> bool:
        """Kiểm tra client có bật cờ yêu cầu đệ quy (RD) hay không.

        Ví dụ Input: msg (flags=0x0100)
        Ví dụ Output: True
        """
        return bool(self.flags & FLAG_RD)

    # Các bước thực hiện:
    # 1. Lấy 4 bit thấp nhất của trường flags làm mã phản hồi RCODE.
    @property
    def rcode(self) -> int:
        """Lấy mã trạng thái phản hồi (RCODE) 4-bit từ trường flags.

        Ví dụ Input: msg (flags=0x8183)
        Ví dụ Output: 3
        """
        return self.flags & 0x0F

    # Các bước thực hiện:
    # 1. Kiểm tra bit FLAG_TC trong trường flags để biết gói tin có bị cắt ngắn không.
    @property
    def is_truncated(self) -> bool:
        """Kiểm tra gói tin phản hồi có bị đánh dấu cắt ngắn (TC) hay không.

        Ví dụ Input: msg (flags=0x8380)
        Ví dụ Output: True
        """
        return bool(self.flags & FLAG_TC)

    # Các bước thực hiện:
    # 1. Lọc danh sách TTL dương từ các bản ghi answers.
    # 2. Trả về giá trị TTL nhỏ nhất hoặc default nếu không có bản ghi TTL dương.
    def min_ttl(self, default: int = 60) -> int:
        """Tìm giá trị TTL dương nhỏ nhất trong các bản ghi trả lời để làm hạn cache.

        Ví dụ Input: default=60 (với answers có TTL 120 và 300)
        Ví dụ Output: 120
        """
        ttls = [a.ttl for a in self.answers if a.ttl > 0]
        return min(ttls) if ttls else default


# Các bước thực hiện:
# 1. Bỏ dấu chấm cuối của tên miền; nếu rỗng thì trả về byte gốc b"\x00".
# 2. Tách tên miền theo dấu chấm, mã hóa ASCII từng nhãn, kiểm tra độ dài 1..63 byte.
# 3. Ghi byte độ dài rồi đến nội dung nhãn vào bộ đệm, kết thúc bằng byte 0 và trả về bytes.
def encode_domain_name(name: str) -> bytes:
    """Mã hóa tên miền dạng chuỗi thành chuỗi nhãn DNS kèm độ dài kết thúc bằng ``0x00``.

    Ví dụ Input: name="example.com"
    Ví dụ Output: b"\\x07example\\x03com\\x00"
    """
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


# Các bước thực hiện:
# 1. Duyệt từng byte độ dài tại offset, kiểm tra giới hạn biên gói tin.
# 2. Nếu length == 0 thì tăng offset và kết thúc vòng lặp; nếu là con trỏ nén (0xC0) thì giải mã offset đích, kiểm tra vòng lặp/MAX_COMPRESSION_JUMPS và nhảy tới vị trí đích.
# 3. Nếu là nhãn thường thì kiểm tra bit header hợp lệ, đọc đủ length byte giải mã ASCII vào danh sách nhãn.
# 4. Ghép các nhãn bằng dấu chấm và trả về tên miền cùng offset kế tiếp sau phần tên miền.
def decode_domain_name(data: bytes, offset: int) -> tuple[str, int]:
    """Giải mã tên miền tại vị trí ``offset`` theo RFC 1035 có chống lặp con trỏ nén.

    Ví dụ Input: data=b"...\\x07example\\x03com\\x00...", offset=12
    Ví dụ Output: ("example.com", 25)
    """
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


# Các bước thực hiện:
# 1. Kiểm tra gói tin tối thiểu 12 byte và giải nén 12 byte header bằng struct.unpack("!HHHHHH").
# 2. Kiểm tra qdcount >= 1, giải mã qname từ offset 12 và đọc 4 byte qtype, qclass.
# 3. Khởi tạo và trả về đối tượng DNSMessage kèm raw_question và danh sách questions.
def parse_query(data: bytes) -> DNSMessage:
    """Phân tích phần header và câu hỏi đầu tiên của gói tin truy vấn DNS thô.

    Ví dụ Input: data=build_query("google.com", qtype=1, txn_id=0x1234)
    Ví dụ Output: DNSMessage(txn_id=0x1234, flags=0x0100, qname="google.com", qtype=1, qclass=1)
    """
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


# Các bước thực hiện:
# 1. Gọi parse_query để lấy thông tin câu hỏi đầu tiên và đọc qdcount, ancount từ header.
# 2. Bỏ qua các câu hỏi bổ sung (nếu qdcount > 1) để định vị đúng phần Answer.
# 3. Lặp ancount lần: giải mã name, đọc 10 byte (rtype, rclass, ttl, rdlength) và trích xuất rdata.
# 4. Gán danh sách ResourceRecord vào msg.answers và trả về msg.
def parse_full_message(data: bytes) -> DNSMessage:
    """Phân tích toàn bộ gói tin phản hồi DNS bao gồm cả danh sách bản ghi Answer.

    Ví dụ Input: data=b"...(gói phản hồi DNS A cho example.com)..."
    Ví dụ Output: DNSMessage(..., answers=[ResourceRecord(name="example.com", rtype=1, ...)])
    """
    msg = parse_query(data)
    _, _, qdcount, ancount, _, _ = struct.unpack("!HHHHHH", data[:12])
    offset = 12 + len(msg.raw_question)
    # Bỏ qua các câu hỏi bổ sung nếu có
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


# Các bước thực hiện:
# 1. Đóng gói 6 số nguyên 16-bit (txn_id, flags, qdcount, ancount, 0, 0) theo thứ tự big-endian.
def _build_header(txn_id: int, flags: int, qdcount: int, ancount: int) -> bytes:
    """Đóng gói 12 byte DNS header theo thứ tự byte mạng (big-endian).

    Ví dụ Input: txn_id=0x1234, flags=0x8180, qdcount=1, ancount=1
    Ví dụ Output: b"\\x124\\x81\\x80\\x00\\x01\\x00\\x01\\x00\\x00\\x00\\x00"
    """
    return struct.pack("!HHHHHH", txn_id, flags, qdcount, ancount, 0, 0)


# Các bước thực hiện:
# 1. Thiết lập cờ FLAG_RD nếu rd=True.
# 2. Mã hóa qname và ghép với qtype, QCLASS_IN thành phần question.
# 3. Ghép header 1 câu hỏi với question và trả về gói truy vấn DNS.
def build_query(qname: str, qtype: int = QTYPE_A, txn_id: int = 0x1234, rd: bool = True) -> bytes:
    """Tạo gói tin truy vấn DNS chuẩn RFC 1035 cho tên miền và loại bản ghi chỉ định.

    Ví dụ Input: qname="example.com", qtype=1, txn_id=0x1234, rd=True
    Ví dụ Output: b"\\x124\\x01\\x00\\x00\\x01...\\x07example\\x03com\\x00\\x00\\x01\\x00\\x01"
    """
    flags = FLAG_RD if rd else 0
    question = encode_domain_name(qname) + struct.pack("!HH", qtype, QCLASS_IN)
    return _build_header(txn_id, flags, 1, 0) + question


# Các bước thực hiện:
# 1. Tạo trường flags phản hồi giữ nguyên cờ RD của truy vấn và đặt mã RCODE_NXDOMAIN.
# 2. Ghép header phản hồi (1 câu hỏi, 0 answer) với query.raw_question.
def build_nxdomain_response(query: DNSMessage) -> bytes:
    """Tạo gói phản hồi DNS báo tên miền không tồn tại (NXDOMAIN) để sinkhole chặn trang.

    Ví dụ Input: query=DNSMessage(txn_id=0x1234, flags=0x0100, qname="bad.com", ...)
    Ví dụ Output: b"\\x124\\x81\\x83\\x00\\x01\\x00\\x00..."
    """
    flags = FLAG_QR_RESPONSE | FLAG_RA | (query.flags & FLAG_RD) | RCODE_NXDOMAIN
    return _build_header(query.txn_id, flags, 1, 0) + query.raw_question


# Các bước thực hiện:
# 1. Tạo trường flags phản hồi giữ nguyên cờ RD của truy vấn và đặt mã RCODE_SERVFAIL.
# 2. Ghép header phản hồi (1 câu hỏi, 0 answer) với query.raw_question.
def build_servfail_response(query: DNSMessage) -> bytes:
    """Tạo gói phản hồi DNS báo lỗi máy chủ (SERVFAIL) khi upstream không phản hồi.

    Ví dụ Input: query=DNSMessage(txn_id=0x1234, flags=0x0100, qname="example.com", ...)
    Ví dụ Output: b"\\x124\\x81\\x82\\x00\\x01\\x00\\x00..."
    """
    flags = FLAG_QR_RESPONSE | FLAG_RA | (query.flags & FLAG_RD) | RCODE_SERVFAIL
    return _build_header(query.txn_id, flags, 1, 0) + query.raw_question


# Các bước thực hiện:
# 1. Tạo trường flags phản hồi giữ nguyên cờ RD của truy vấn và đặt mã RCODE_NOERROR.
# 2. Ghép header phản hồi (1 câu hỏi, 0 answer) với query.raw_question.
def build_nodata_response(query: DNSMessage) -> bytes:
    """Trả về NOERROR với 0 bản ghi Answer nhằm chặn đường vòng IPv6 AAAA hoặc HTTP/3 HTTPS.

    Ví dụ Input: query=DNSMessage(txn_id=0x1234, flags=0x0100, qname="www.google.com", qtype=28)
    Ví dụ Output: b"\\x124\\x81\\x80\\x00\\x01\\x00\\x00..."
    """
    flags = FLAG_QR_RESPONSE | FLAG_RA | (query.flags & FLAG_RD) | RCODE_NOERROR
    return _build_header(query.txn_id, flags, 1, 0) + query.raw_question


# Các bước thực hiện:
# 1. Tách chuỗi IP theo dấu chấm thành 4 số nguyên và kiểm tra mỗi octet nằm trong khoảng 0..255.
# 2. Đóng gói 4 octet thành 4 byte big-endian bằng struct.pack("!BBBB").
def _pack_ipv4(ip: str) -> bytes:
    """Chuyển chuỗi địa chỉ IPv4 thành 4 byte nhị phân big-endian.

    Ví dụ Input: ip="216.239.38.120"
    Ví dụ Output: b"\\xd8\\xef&x"
    """
    parts = [int(x) for x in ip.split(".")]
    if len(parts) != 4 or any(p < 0 or p > 255 for p in parts):
        raise DNSParseError(f"Địa chỉ IPv4 không hợp lệ: {ip!r}")
    return struct.pack("!BBBB", *parts)


# Các bước thực hiện:
# 1. Tạo header phản hồi NOERROR với số lượng answer bằng len(ip_list) và con trỏ tên miền 0xC00C.
# 2. Sao chép query.raw_question rồi nối từng bản ghi A (name_ptr, QTYPE_A, QCLASS_IN, ttl, rdata IPv4).
# 3. Ghép header và body rồi trả về gói phản hồi DNS.
def build_a_response(query: DNSMessage, ip_list: list[str], ttl: int = 300) -> bytes:
    """Tạo gói phản hồi DNS bản ghi A (IPv4) cho truy vấn tương ứng.

    Ví dụ Input: query=..., ip_list=["1.2.3.4"], ttl=300
    Ví dụ Output: b"\\x124\\x81\\x80\\x00\\x01\\x00\\x01..."
    """
    flags = FLAG_QR_RESPONSE | FLAG_RA | (query.flags & FLAG_RD) | RCODE_NOERROR
    header = _build_header(query.txn_id, flags, 1, len(ip_list))
    name_ptr = struct.pack("!H", 0xC00C)
    body = bytearray(query.raw_question)
    for ip in ip_list:
        rdata = _pack_ipv4(ip)
        body.extend(name_ptr + struct.pack("!HHIH", QTYPE_A, QCLASS_IN, ttl, len(rdata)) + rdata)
    return header + bytes(body)


# Các bước thực hiện:
# 1. Tạo header phản hồi NOERROR với tổng số answer bằng 1 + len(ip_list) và mã hóa cname_target.
# 2. Nối bản ghi CNAME trỏ từ 0xC00C sang cname_rdata vào sau query.raw_question.
# 3. Nối các bản ghi A ứng với từng IP trong ip_list cho cname_rdata rồi trả về gói tin hoàn chỉnh.
def build_cname_a_response(
    query: DNSMessage, cname_target: str, ip_list: list[str], ttl: int = 300
) -> bytes:
    """Tạo gói phản hồi DNS gồm 1 bản ghi CNAME và các bản ghi A (dùng cho SafeSearch).

    Ví dụ Input: query=..., cname_target="forcesafesearch.google.com", ip_list=["216.239.38.120"]
    Ví dụ Output: b"\\x124\\x81\\x80\\x00\\x01\\x00\\x02..."
    """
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


# Các bước thực hiện:
# 1. Đóng gói new_txn_id thành 2 byte big-endian và ghép với phần còn lại từ byte thứ 2 của raw_response.
def set_transaction_id(raw_response: bytes, new_txn_id: int) -> bytes:
    """Ghi đè 2 byte Transaction ID đầu tiên của gói phản hồi DNS lấy từ cache/DoH.

    Ví dụ Input: raw_response=b"\\x00\\x01\\x81\\x80...", new_txn_id=0xABCD
    Ví dụ Output: b"\\xab\\xcd\\x81\\x80..."
    """
    return struct.pack("!H", new_txn_id) + raw_response[2:]
