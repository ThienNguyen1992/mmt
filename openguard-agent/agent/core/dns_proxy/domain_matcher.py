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


# Các bước thực hiện:
# 1. Cắt khoảng trắng hai đầu, bỏ dấu chấm ở cuối và chuyển toàn bộ chuỗi sang chữ thường.
def normalize_domain(name: str) -> str:
    """Chuẩn hóa tên miền bằng cách cắt khoảng trắng, bỏ dấu chấm cuối và chuyển chữ thường.

    Ví dụ Input: name="  WWW.Google.COM. "
    Ví dụ Output: "www.google.com"
    """
    return name.strip().rstrip(".").lower()


# Các bước thực hiện:
# 1. Chuẩn hóa qname và tách thành danh sách nhãn theo dấu chấm (bỏ nhãn rỗng).
# 2. Nếu có tối đa 2 nhãn thì trả về nguyên qname.
# 3. Kiểm tra 2 nhãn cuối có thuộc MULTI_PART_TLDS không; nếu có và đủ >= 3 nhãn thì trả về 3 nhãn cuối, ngược lại trả về 2 nhãn cuối.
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


# Các bước thực hiện:
# 1. Chuẩn hóa chuỗi đầu vào và tách bỏ phần scheme (nếu có "://").
# 2. Cắt bỏ đường dẫn, query string, fragment, thông tin user@ và cổng :port.
# 3. Lần lượt bỏ tiền tố "*." hoặc "www." ở đầu nếu phần còn lại vẫn chứa dấu chấm.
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


# Các bước thực hiện:
# 1. Chuẩn hóa qname và rule_domain; trả về False nếu một trong hai rỗng.
# 2. Nếu rule_domain không chứa dấu chấm, kiểm tra nó có khớp với nhãn nào trước TLD của qname không.
# 3. Ngược lại kiểm tra qname trùng khớp hoàn toàn hoặc là tên miền con (kết thúc bằng "." + r).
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

    def __post_init__(self) -> None:
        """Lập chỉ mục tên miền theo nhãn để phân loại O(số nhãn) thay vì quét toàn bộ từ điển."""
        self._exact_index: dict[str, tuple[int, str]] = {}
        self._keyword_index: dict[str, tuple[int, str]] = {}
        self._indexed_len: int = -1
        self._rebuild_category_index()

    def _rebuild_category_index(self) -> None:
        exact: dict[str, tuple[int, str]] = {}
        keywords: dict[str, tuple[int, str]] = {}
        for raw_domain, category in self.category_map.items():
            raw_len = len(raw_domain)
            norm = normalize_rule_domain(raw_domain)
            if not norm:
                continue
            target = keywords if "." not in norm else exact
            prev = target.get(norm)
            if prev is None or raw_len > prev[0]:
                target[norm] = (raw_len, category)
        self._exact_index = exact
        self._keyword_index = keywords
        self._indexed_len = len(self.category_map)

    # Các bước thực hiện:
    # 1. Chuẩn hóa qname và kiểm tra chỉ mục O(số nhãn) theo hậu tố tên miền.
    # 2. Nếu có luật từ khóa không dấu chấm, đối chiếu trên các nhãn trước TLD.
    # 3. Trả về category của luật có độ dài khớp lớn nhất (hoặc None).
    def classify(self, qname: str) -> Optional[str]:
        """Tìm nhóm nội dung của tên miền theo quy tắc khớp dài nhất (longest-match).

        Ví dụ Input: qname="video.youtube.com"
        Ví dụ Output: "entertainment"
        """
        if len(self.category_map) != self._indexed_len:
            self._rebuild_category_index()
        q = normalize_domain(qname)
        if not q:
            return None
        best_match: Optional[str] = None
        best_len = -1

        labels = q.split(".")
        for i in range(len(labels)):
            cand = ".".join(labels[i:])
            hit = self._exact_index.get(cand)
            if hit is not None and hit[0] > best_len:
                best_len, best_match = hit

        if self._keyword_index and len(labels) > 1:
            for lbl in labels[:-1]:
                hit = self._keyword_index.get(lbl)
                if hit is not None and hit[0] > best_len:
                    best_len, best_match = hit

        return best_match

    # Các bước thực hiện:
    # 1. Chuẩn hóa qname và kiểm tra danh sách custom_allowed trước; nếu khớp trả về allow.
    # 2. Kiểm tra danh sách custom_blocked; nếu khớp trả về block.
    # 3. Phân loại qname qua classify (mặc định "uncategorized"); nếu thuộc blocked_categories thì trả về block, ngược lại trả về allow.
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


# Các bước thực hiện:
# 1. Chuyển đầu vào thành chuỗi, cắt khoảng trắng; trả về "" nếu rỗng.
# 2. Thêm tiền tố "//" nếu chưa có "://" để urlsplit tách đúng hostname, bắt ValueError nếu URL lỗi.
# 3. Chuẩn hóa hostname (bỏ dấu chấm cuối, chữ thường) và kiểm tra khớp biểu thức _DOMAIN_RE.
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
