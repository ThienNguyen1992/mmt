"""Giám sát thay đổi và phát hiện ghi đè tên miền trong tệp Windows hosts (OGK-104)."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass

# Đường dẫn mặc định tới tệp hosts của hệ điều hành Windows.
DEFAULT_HOSTS_PATH = os.path.join(
    os.environ.get("SystemRoot", r"C:\Windows"),
    "System32",
    "drivers",
    "etc",
    "hosts",
)
# Tập tên máy nội bộ hợp lệ được phép xuất hiện trong tệp hosts mà không bị coi là ghi đè.
_ALLOWED_LOCAL_NAMES = frozenset({"localhost", "localhost.localdomain"})


@dataclass(frozen=True)
class HostsSuspiciousEntry:
    """Đại diện cho một bản ghi ánh xạ tên miền tĩnh ngoài localhost trong tệp hosts."""

    ip: str
    domain: str
    line_no: int


# Các bước:
# 1. Kiểm tra nếu tệp `path` không tồn tại thì trả về None.
# 2. Mở tệp ở chế độ nhị phân, đọc nội dung và trả về chuỗi hex SHA-256.
def compute_hosts_hash(path: str = DEFAULT_HOSTS_PATH) -> str | None:
    """Tính mã băm SHA-256 dạng hex của tệp ``hosts``, trả về None nếu không tồn tại.

    Ví dụ Input: path="C:\\Windows\\System32\\drivers\\etc\\hosts"
    Ví dụ Output: "e3b0c44298fc1c149afbf4c8996fb924..." (hoặc None)
    """
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


# Các bước:
# 1. Kiểm tra tệp `path` tồn tại; đọc từng dòng, bỏ phần chú thích `#` và tách IP cùng các tên miền.
# 2. Thu thập các tên miền không nằm trong `_ALLOWED_LOCAL_NAMES` thành danh sách `HostsSuspiciousEntry`.
def scan_hosts_overrides(path: str = DEFAULT_HOSTS_PATH) -> list[HostsSuspiciousEntry]:
    """Quét tệp ``hosts`` để phát hiện các dòng ánh xạ tên miền tĩnh khác ``localhost``.

    Ví dụ Input: path="C:\\Windows\\System32\\drivers\\etc\\hosts"
    Ví dụ Output: [HostsSuspiciousEntry(ip="1.2.3.4", domain="dns.google", line_no=22)]
    """
    if not os.path.exists(path):
        return []
    findings: list[HostsSuspiciousEntry] = []
    with open(path, encoding="utf-8", errors="ignore") as f:
        for idx, raw in enumerate(f, start=1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            ip = parts[0]
            for dom in parts[1:]:
                norm_dom = dom.strip().lower()
                if norm_dom and norm_dom not in _ALLOWED_LOCAL_NAMES:
                    findings.append(HostsSuspiciousEntry(ip=ip, domain=norm_dom, line_no=idx))
    return findings


class HostsGuard:
    """Theo dõi mã băm SHA-256 gốc của tệp hosts và phát hiện các bản ghi ghi đè."""

    # Các bước:
    # 1. Lưu đường dẫn tệp `hosts` và tính mã băm SHA-256 gốc (`baseline_hash`).
    def __init__(self, path: str = DEFAULT_HOSTS_PATH) -> None:
        """Khởi tạo bộ giám sát tệp hosts và lưu mã băm gốc (baseline) ban đầu.

        Ví dụ Input: path="C:\\Windows\\System32\\drivers\\etc\\hosts"
        Ví dụ Output: HostsGuard(path="...", baseline_hash="...")
        """
        self.path = path
        self.baseline_hash: str | None = compute_hosts_hash(path)

    # Các bước:
    # 1. Tính `current_hash` và quét `overrides` hiện tại từ `self.path`.
    # 2. So sánh `current_hash` với `baseline_hash` và trả về dict tổng hợp trạng thái `tampered`.
    def check_integrity(self) -> dict:
        """Kiểm tra tính toàn vẹn tệp hosts dựa trên thay đổi hash và các mục ghi đè tĩnh.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: {"tampered": False, "hash_changed": False, "current_hash": "...",
                       "overrides": []}
        """
        current_hash = compute_hosts_hash(self.path)
        overrides = scan_hosts_overrides(self.path)
        hash_changed = (
            self.baseline_hash is not None
            and current_hash is not None
            and current_hash != self.baseline_hash
        )
        return {
            "tampered": bool(hash_changed or overrides),
            "hash_changed": hash_changed,
            "current_hash": current_hash,
            "overrides": overrides,
        }
