"""Unit tests for custom category & duplicate domain/app validation in PolicyContent."""

import pytest
from pydantic import ValidationError

from app.schemas.policy import PolicyContent


def test_custom_categories_valid() -> None:
    pol = PolicyContent(
        domain_rules={
            "custom_categories": [
                {
                    "id": "custom_study",
                    "label": "Study Distractions",
                    "enabled": True,
                    "domains": ["twitch.tv"],
                    "apps": ["discord.exe"],
                }
            ]
        }
    )
    assert len(pol.domain_rules.custom_categories) == 1
    assert pol.domain_rules.custom_categories[0].label == "Study Distractions"


def test_duplicate_category_name_rejected() -> None:
    with pytest.raises(ValidationError, match="already exists"):
        PolicyContent(
            domain_rules={
                "custom_categories": [{"id": "c1", "label": "Gaming", "domains": [], "apps": []}]
            }
        )

    with pytest.raises(ValidationError, match="already exists"):
        PolicyContent(
            domain_rules={
                "custom_categories": [
                    {"id": "c1", "label": "My Group", "domains": [], "apps": []},
                    {"id": "c2", "label": "my group", "domains": [], "apps": []},
                ]
            }
        )


def test_duplicate_domain_and_app_across_categories_rejected() -> None:
    with pytest.raises(ValidationError, match="already exists"):
        PolicyContent(
            domain_rules={
                "custom_categories": [
                    {"id": "c1", "label": "Group A", "domains": ["tiktok.com"], "apps": []},
                    {"id": "c2", "label": "Group B", "domains": ["TIKTOK.COM"], "apps": []},
                ]
            }
        )

    with pytest.raises(ValidationError, match="already exists"):
        PolicyContent(
            domain_rules={
                "custom_categories": [
                    {"id": "c1", "label": "Group A", "domains": [], "apps": ["dota.exe"]},
                    {"id": "c2", "label": "Group B", "domains": [], "apps": ["DOTA.EXE"]},
                ]
            }
        )
