"""Bộ máy đối khớp tên miền, hỗ trợ tên miền con wildcard và chuẩn hóa eTLD+1."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urlsplit

# Tập các hậu tố tên miền cấp cao gồm nhiều phần (eTLD) để rút gọn đúng tên miền gốc.
MULTI_PART_TLDS = frozenset(
    {
        "com.vn",
        "edu.vn",
        "gov.vn",
        "net.vn",
        "org.vn",
        "int.vn",
        "ac.vn",
        "pro.vn",
        "co.uk",
        "org.uk",
        "ac.uk",
        "com.au",
        "co.jp",
        "ne.jp",
    }
)


def normalize_domain(name: str) -> str:
    """Chuẩn hóa tên miền bằng cách cắt khoảng trắng, bỏ dấu chấm cuối và chuyển chữ thường.

    Ví dụ Input: name="  WWW.Google.COM. "
    Ví dụ Output: "www.google.com"
    """
    return name.strip().rstrip(".").lower()


def extract_registrable_domain(qname: str) -> str:
    """Rút gọn tên miền về mức có thể đăng ký (eTLD+1) phục vụ ghi log NT2/F3.

    Ví dụ Input: qname="sub.docs.google.com.vn"
    Ví dụ Output: "google.com.vn"
    """
    qname = normalize_domain(qname)
    parts = [p for p in qname.split(".") if p]
    if len(parts) <= 2:
        return qname
    last_two = ".".join(parts[-2:])
    if last_two in MULTI_PART_TLDS and len(parts) >= 3:
        return ".".join(parts[-3:])
    return last_two


def normalize_rule_domain(rule: str) -> str:
    """Chuẩn hóa luật phụ huynh nhập: bỏ scheme/đường dẫn/cổng, ``*.`` và ``www.`` ở đầu.

    Ví dụ Input: rule=" https://www.Dotabuff.com/heroes "
    Ví dụ Output: "dotabuff.com"
    """
    r = normalize_domain(str(rule or ""))
    if "://" in r:
        r = r.split("://", 1)[1]
    r = r.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    r = r.rsplit("@", 1)[-1].split(":", 1)[0].rstrip(".")
    for prefix in ("*.", "www."):
        if r.startswith(prefix) and "." in r[len(prefix) :]:
            r = r[len(prefix) :]
    return r


def domain_matches(qname: str, rule_domain: str) -> bool:
    """Kiểm tra ``qname`` khớp luật: trùng hẳn, là tên miền con, hoặc khớp từ khóa không đuôi.

    Luật không có dấu chấm (vd ``dotabuff``) được hiểu là từ khóa tên miền: khớp mọi
    tên miền có nhãn đó trước phần đuôi (``dotabuff.com``, ``www.dotabuff.net``...).

    Ví dụ Input: qname="m.facebook.com", rule_domain="facebook.com"
    Ví dụ Output: True
    """
    q = normalize_domain(qname)
    r = normalize_rule_domain(rule_domain)
    if not q or not r:
        return False
    if "." not in r:
        return r in q.split(".")[:-1]
    return q == r or q.endswith("." + r)


@dataclass
class DomainMatcher:
    """Bộ phân loại và ra quyết định cho phép/chặn tên miền theo thứ tự ưu tiên."""

    category_map: dict[str, str]
    blocked_categories: set[str] = field(default_factory=set)
    custom_blocked: set[str] = field(default_factory=set)
    custom_allowed: set[str] = field(default_factory=set)

    def classify(self, qname: str) -> Optional[str]:
        """Tìm nhóm nội dung của tên miền theo quy tắc khớp dài nhất (longest-match).

        Ví dụ Input: qname="video.youtube.com"
        Ví dụ Output: "entertainment"
        """
        q = normalize_domain(qname)
        best_match: Optional[str] = None
        best_len = -1
        for domain, category in self.category_map.items():
            if domain_matches(q, domain) and len(domain) > best_len:
                best_match, best_len = category, len(domain)
        return best_match

    def decide(self, qname: str) -> tuple[str, Optional[str], str]:
        """Ra quyết định ``(action, category, reason)`` theo ưu tiên: allow > block > category.

        Ví dụ Input: qname="m.facebook.com" (khi social_media bị chặn)
        Ví dụ Output: ("block", "social_media", "category_blocked")
        """
        q = normalize_domain(qname)
        for allowed in self.custom_allowed:
            if domain_matches(q, allowed):
                return "allow", self.classify(q), "custom_allowed_override"
        for blocked in self.custom_blocked:
            if domain_matches(q, blocked):
                return "block", self.classify(q), "custom_blocked"
        category = self.classify(q) or "uncategorized"
        if category in self.blocked_categories:
            return "block", category, "category_blocked"
        return "allow", category, "default_allow"


_DOMAIN_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")


def normalize_reported_domain(raw: object) -> str:
    """Rút hostname từ chuỗi trẻ nhập (có thể là URL) để subject không chứa URL đầy đủ (NT2).

    Ví dụ Input: raw=" https://WWW.HocMai.vn/khoa-hoc?id=1 "
    Ví dụ Output: "www.hocmai.vn" (hoặc "" nếu không phải tên miền hợp lệ)
    """
    text = str(raw or "").strip()
    if not text:
        return ""
    if "://" not in text:
        text = "//" + text
    try:
        host = urlsplit(text).hostname or ""
    except ValueError:
        return ""
    host = host.rstrip(".").lower()
    return host if _DOMAIN_RE.match(host) else ""
