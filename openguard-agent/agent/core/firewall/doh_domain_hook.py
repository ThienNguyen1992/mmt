"""Hook chặn các tên miền khởi tạo DNS-over-HTTPS (DoH) ngay ở tầng tên miền DNS Proxy."""

from __future__ import annotations

from agent.core.dns_proxy.blocklist_loader import DOH_BOOTSTRAP_DOMAINS
from agent.core.dns_proxy.domain_matcher import normalize_domain


# Các bước:
# 1. Chuẩn hóa tên miền `qname` qua `normalize_domain`; trả về False nếu rỗng.
# 2. Kiểm tra xem tên miền có trùng hoặc là tên miền con của bất kỳ mục nào trong `DOH_BOOTSTRAP_DOMAINS` không.
def is_doh_bootstrap_domain(qname: str) -> bool:
    """Trả về True nếu ``qname`` trùng hoặc là tên miền con của máy chủ DoH công cộng đã biết.

    Ví dụ Input: qname="dns.google"
    Ví dụ Output: True
    """
    normalized = normalize_domain(qname)
    if not normalized:
        return False
    return any(normalized == dom or normalized.endswith(f".{dom}") for dom in DOH_BOOTSTRAP_DOMAINS)


# Các bước:
# 1. Sao chép `domain_rules` và bổ sung nhóm `"doh"` vào `blocked_categories` nếu chưa tồn tại.
# 2. Chuẩn hóa tập `custom_blocked_domains` hiện có và chèn thêm các tên miền từ `DOH_BOOTSTRAP_DOMAINS` còn thiếu.
def inject_doh_domain_blocks(domain_rules: dict | None) -> dict:
    """Trả về bản sao của ``domain_rules`` đã bổ sung nhóm ``doh`` và các tên miền bootstrap DoH.

    Ví dụ Input: domain_rules={"blocked_categories": ["inappropriate"]}
    Ví dụ Output: {"blocked_categories": ["inappropriate", "doh"], "custom_blocked_domains": [...]}
    """
    rules = dict(domain_rules or {})
    cats = list(rules.get("blocked_categories") or [])
    if "doh" not in {str(c).strip().lower() for c in cats}:
        cats.append("doh")
    rules["blocked_categories"] = cats

    blocked = list(rules.get("custom_blocked_domains") or [])
    existing = {normalize_domain(d) for d in blocked}
    for dom in DOH_BOOTSTRAP_DOMAINS:
        if dom not in existing:
            blocked.append(dom)
            existing.add(dom)
    rules["custom_blocked_domains"] = blocked
    return rules
