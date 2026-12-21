"""Kiểm tra nhanh SafeSearch đang được ép trên máy trẻ (Google, YouTube, Bing, DuckDuckGo).

Hỏi DNS của chính máy (qua DNS proxy 127.0.0.1) và so địa chỉ IP nhận được với IP SafeSearch
mà Agent trỏ tới; người không rành kỹ thuật chỉ cần bấm nút trên Tray để xem ĐẠT/KHÔNG ĐẠT.
"""

from __future__ import annotations

import socket
from typing import Any, Callable

from agent.core.dns_proxy.safesearch import SAFESEARCH_TARGETS

# (tên hiển thị, tên miền thử, tên SafeSearch mong đợi) — tên miền phải có trong SAFESEARCH_TARGETS
SAFESEARCH_CHECKS: tuple[tuple[str, str], ...] = (
    ("Google (google.com.vn)", "www.google.com.vn"),
    ("YouTube", "www.youtube.com"),
    ("Bing", "www.bing.com"),
    ("DuckDuckGo", "duckduckgo.com"),
)


def _system_resolve_ipv4(host: str) -> list[str]:
    """Phân giải IPv4 bằng bộ phân giải của hệ điều hành (đi qua DNS proxy của Agent)."""
    infos = socket.getaddrinfo(host, None, socket.AF_INET)
    return sorted({str(info[4][0]) for info in infos})


def run_safesearch_check(
    enforced: bool = True,
    resolver: Callable[[str], list[str]] = _system_resolve_ipv4,
) -> dict[str, Any]:
    """Kiểm tra từng dịch vụ và trả về kết quả dạng dữ liệu để Tray hiển thị.

    ``enforced`` là cài đặt SafeSearch của bố mẹ; nếu tắt thì không đánh giá ĐẠT/KHÔNG ĐẠT.

    Ví dụ Output: {"status": "pass", "enforced": True, "rows": [{"label": "YouTube",
        "host": "www.youtube.com", "ok": True, "ips": ["216.239.38.119"],
        "expected_ips": ["216.239.38.119"]}, ...]}
    """
    rows: list[dict[str, Any]] = []
    for label, host in SAFESEARCH_CHECKS:
        cname, expected = SAFESEARCH_TARGETS[host]
        try:
            ips = resolver(host)
            error = ""
        except OSError as exc:
            ips, error = [], str(exc)
        rows.append(
            {
                "label": label,
                "host": host,
                "safe_name": cname,
                "ips": ips,
                "expected_ips": list(expected),
                "error": error,
                "ok": bool(set(ips) & set(expected)),
            }
        )
    if not enforced:
        status = "disabled"
    elif all(r["ok"] for r in rows):
        status = "pass"
    else:
        status = "fail"
    return {"status": status, "enforced": enforced, "rows": rows}
