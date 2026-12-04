"""Tests for OGK-053: AppRule & AppRulesConfig policy schema validation."""

import pytest
from pydantic import ValidationError

from app.schemas.policy import AppRule, AppRulesConfig, PolicyContent


def test_app_rules_parses_modes_groups_and_group_quotas() -> None:
    cfg = AppRulesConfig(
        mode="whitelist",
        rules=[
            AppRule(match_type="name", value="winword.exe", action="allow", group="study"),
            AppRule(match_type="hash", value="a" * 64, action="block", group="game"),
            AppRule(
                match_type="path",
                value=r"C:\Games\Roblox.exe",
                action="block",
                group="entertainment",
            ),
        ],
        group_quotas_min={"game": 45, "entertainment": 30},
    )
    assert cfg.mode == "whitelist"
    assert [r.group for r in cfg.rules] == ["study", "game", "entertainment"]
    assert cfg.group_quotas_min == {"game": 45, "entertainment": 30}

    policy = PolicyContent(app_rules=cfg)
    assert policy.app_rules.group_quotas_min["game"] == 45


def test_duplicate_rule_rejected_case_insensitively() -> None:
    with pytest.raises(ValidationError, match="trùng lặp"):
        AppRulesConfig(
            rules=[
                AppRule(match_type="name", value="Roblox.exe", action="block", group="game"),
                AppRule(match_type="name", value="roblox.exe", action="allow", group="game"),
            ]
        )


def test_same_value_with_different_match_type_is_allowed() -> None:
    cfg = AppRulesConfig(
        rules=[
            AppRule(match_type="name", value="game.exe", action="allow", group="game"),
            AppRule(match_type="hash", value="game.exe", action="block", group="game"),
        ]
    )
    assert len(cfg.rules) == 2


def test_invalid_group_or_negative_group_quota_rejected() -> None:
    with pytest.raises(ValidationError, match="không hợp lệ"):
        AppRulesConfig(group_quotas_min={"unknown_group": 10})

    with pytest.raises(ValidationError, match="không được âm"):
        AppRulesConfig(group_quotas_min={"game": -5})
