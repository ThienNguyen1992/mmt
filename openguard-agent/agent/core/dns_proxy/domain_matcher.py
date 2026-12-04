"""Domain matching engine, wildcard subdomain matching, and eTLD+1 normalization."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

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
    return name.strip().rstrip(".").lower()


def extract_registrable_domain(qname: str) -> str:
    """Reduce domain to registrable second-level name (eTLD+1) for NT2/F3 logging."""
    qname = normalize_domain(qname)
    parts = [p for p in qname.split(".") if p]
    if len(parts) <= 2:
        return qname
    last_two = ".".join(parts[-2:])
    if last_two in MULTI_PART_TLDS and len(parts) >= 3:
        return ".".join(parts[-3:])
    return last_two


def domain_matches(qname: str, rule_domain: str) -> bool:
    q = normalize_domain(qname)
    r = normalize_domain(rule_domain)
    if not q or not r:
        return False
    return q == r or q.endswith("." + r)


@dataclass
class DomainMatcher:
    category_map: dict[str, str]
    blocked_categories: set[str] = field(default_factory=set)
    custom_blocked: set[str] = field(default_factory=set)
    custom_allowed: set[str] = field(default_factory=set)

    def classify(self, qname: str) -> Optional[str]:
        q = normalize_domain(qname)
        best_match: Optional[str] = None
        best_len = -1
        for domain, category in self.category_map.items():
            if domain_matches(q, domain) and len(domain) > best_len:
                best_match, best_len = category, len(domain)
        return best_match

    def decide(self, qname: str) -> tuple[str, Optional[str], str]:
        """Decide ``(action, category, reason)``: allow > block > category."""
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
