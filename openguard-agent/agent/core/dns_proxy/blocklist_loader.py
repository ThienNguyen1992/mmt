"""Loader for the 6-category domain classification table and age presets."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from agent.core.dns_proxy.domain_matcher import normalize_domain

REQUIRED_CATEGORIES = (
    "education",
    "entertainment",
    "social_media",
    "gaming",
    "inappropriate",
    "uncategorized",
)

DEFAULT_PRESET_BLOCKED: dict[str, set[str]] = {
    "6-11": {"social_media", "inappropriate"},
    "12-15": {"inappropriate"},
}

DOH_BOOTSTRAP_DOMAINS: tuple[str, ...] = (
    "dns.google",
    "cloudflare-dns.com",
    "mozilla.cloudflare-dns.com",
    "dns.quad9.net",
    "dns.adguard-dns.com",
)


def resolve_default_categories_csv() -> Path:
    """Locate ``domain_categories.csv`` in workspace monorepo or packaged data dir."""
    here = Path(__file__).resolve()
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "data" / "domain_categories.csv")
    candidates.extend(
        [
            here.parents[4] / "openguard-server" / "data" / "domain_categories.csv",
            here.parents[3] / "data" / "domain_categories.csv",
            here.parents[2] / "data" / "domain_categories.csv",
        ]
    )
    for path in candidates:
        if path.is_file():
            return path
    return candidates[0]


def load_category_map(
    csv_path: Path | str | None = None, include_doh: bool = False
) -> dict[str, str]:
    path = Path(csv_path) if csv_path is not None else resolve_default_categories_csv()
    category_map: dict[str, str] = {}
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            domain = normalize_domain(row.get("domain") or "")
            category = (row.get("category") or "").strip().lower()
            if not domain or category not in REQUIRED_CATEGORIES:
                continue
            category_map[domain] = category
    if include_doh:
        for doh_domain in DOH_BOOTSTRAP_DOMAINS:
            category_map.setdefault(doh_domain, "doh")
    return category_map


def get_blocked_categories_for_policy(domain_rules: dict | None) -> set[str]:
    rules = domain_rules or {}
    explicit = rules.get("blocked_categories")
    if explicit is not None:
        return {str(c).strip().lower() for c in explicit if str(c).strip()}
    preset = str(rules.get("age_preset", "6-11")).strip()
    return set(DEFAULT_PRESET_BLOCKED.get(preset, DEFAULT_PRESET_BLOCKED["6-11"]))
