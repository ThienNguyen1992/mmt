"""Tests for OGK-064: domain_categories.csv validation and age_preset=6-11 loading."""

from __future__ import annotations

from pathlib import Path

from agent.core.dns_proxy.blocklist_loader import (
    get_blocked_categories_for_policy,
    load_category_map,
    resolve_default_categories_csv,
)
from agent.core.dns_proxy.domain_matcher import DomainMatcher


def test_default_domain_categories_csv_has_at_least_200_valid_entries() -> None:
    csv_path = resolve_default_categories_csv()
    assert csv_path.is_file()
    cat_map = load_category_map(csv_path)
    assert len(cat_map) >= 200
    assert set(cat_map.values()) == {
        "education",
        "entertainment",
        "social_media",
        "gaming",
        "inappropriate",
        "uncategorized",
    }


def test_age_6_11_default_preset_blocks_social_media_gaming_and_inappropriate() -> None:
    cat_map = load_category_map()
    blocked_cats = get_blocked_categories_for_policy({"age_preset": "6-11"})
    matcher = DomainMatcher(category_map=cat_map, blocked_categories=blocked_cats)

    assert matcher.decide("khanacademy.org")[0] == "allow"
    assert matcher.decide("www.facebook.com") == ("block", "social_media", "category_blocked")
    assert matcher.decide("roblox.com") == ("block", "gaming", "category_blocked")
    assert matcher.decide("sim-adult-01.example") == ("block", "inappropriate", "category_blocked")
    assert matcher.decide("sample-site-01.example")[0] == "allow"


def test_server_validation_script_runs_cleanly() -> None:
    import importlib.util

    script_path = (
        Path(__file__).resolve().parents[2]
        / "openguard-server"
        / "scripts"
        / "validate_domain_categories.py"
    )
    spec = importlib.util.spec_from_file_location("validate_domain_categories", script_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    summary = mod.validate_csv()
    assert summary["total"] >= 200
