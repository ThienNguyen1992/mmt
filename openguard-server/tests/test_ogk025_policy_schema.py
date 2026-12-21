import pytest
from pydantic import ValidationError

from app.schemas.policy import AppRule, AppRulesConfig, PolicyContent, ScheduleUiConfig


def test_policy_content_defaults_valid():
    policy = PolicyContent()
    assert policy.quota_weekday_min == 90
    assert policy.quota_weekend_min == 120
    assert len(policy.weekly_schedule) == 336
    assert policy.weekly_schedule == ("B" * 12 + "A" * 32 + "B" * 4) * 7
    assert policy.schedule_ui is None
    assert policy.app_rules.mode == "blacklist"
    assert policy.domain_rules.age_preset == "6-11"
    assert policy.domain_rules.safesearch_enforce is True


def test_policy_content_accepts_and_validates_schedule_ui():
    ui = ScheduleUiConfig(
        mode="slots",
        range_schedule="A" * 336,
        slots_schedule="B" * 336,
    )
    policy = PolicyContent(schedule_ui=ui)
    dumped = policy.model_dump()
    assert dumped["schedule_ui"]["mode"] == "slots"
    assert dumped["schedule_ui"]["range_config"] == {
        "start": 44,
        "end": 12,
        "action": "B",
        "days": "all",
    }

    with pytest.raises(ValidationError, match="A.*B"):
        ScheduleUiConfig(mode="slots", slots_schedule="X" * 336)


def test_policy_content_rejects_invalid_schedule_length_or_chars():
    with pytest.raises(ValidationError):
        PolicyContent(weekly_schedule="A" * 335)

    with pytest.raises(ValidationError, match="A.*B"):
        PolicyContent(weekly_schedule="C" * 336)


def test_app_rules_rejects_duplicate_rules_case_insensitive():
    with pytest.raises(ValidationError, match="trùng lặp"):
        AppRulesConfig(
            mode="blacklist",
            rules=[
                AppRule(match_type="name", value="Game.exe", action="block", group="game"),
                AppRule(match_type="name", value="game.exe", action="block", group="game"),
            ],
        )
