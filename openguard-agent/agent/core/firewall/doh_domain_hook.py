"""DNS Proxy domain-level DoH bootstrap blocker hook (OGK-104)."""

from __future__ import annotations

from agent.core.dns_proxy.blocklist_loader import DOH_BOOTSTRAP_DOMAINS
from agent.core.dns_proxy.domain_matcher import normalize_domain


def is_doh_bootstrap_domain(qname: str) -> bool:
    """Return True if ``qname`` matches or is a subdomain of a known DoH endpoint."""
    normalized = normalize_domain(qname)
    if not normalized:
        return False
    return any(normalized == dom or normalized.endswith(f".{dom}") for dom in DOH_BOOTSTRAP_DOMAINS)


def inject_doh_domain_blocks(domain_rules: dict | None) -> dict:
    """Return a copy of ``domain_rules`` with DoH category and bootstrap domains blocked."""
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
