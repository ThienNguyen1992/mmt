"""Tests for OGK-058: AppSessionTracker emits accurate app_start / app_stop pairs."""

from __future__ import annotations

from agent.core.foreground_app import AppSessionTracker, get_foreground_app_group


class _FakeEnforcer:
    def __init__(self, content: dict, policy_id: str = "pol-58") -> None:
        self._content = content
        self._policy_id = policy_id

    def get_content(self) -> dict:
        return self._content

    def get_current_policy_id(self) -> str:
        return self._policy_id


def test_app_session_tracker_emits_start_stop_with_exact_duration() -> None:
    fake_now = 1000.0
    recorded: list[dict] = []

    tracker = AppSessionTracker(
        device_id="dev-1",
        child_id="child-1",
        enforcer=_FakeEnforcer({}),
        enqueue_fn=lambda **kw: recorded.append(kw),
        mono_fn=lambda: fake_now,
    )

    tracker.update("WINWORD.EXE")
    assert len(recorded) == 1
    assert recorded[0]["event_type"] == "app_start"
    assert recorded[0]["subject"] == "winword.exe"
    assert recorded[0]["duration_sec"] == 0

    # Stay on Word for 45 seconds -> same process produces no extra event
    fake_now += 20.0
    tracker.update("winword.exe")
    assert len(recorded) == 1

    # Switch to chrome.exe after 45s total -> stops word with 45s, starts chrome
    fake_now += 25.0
    tracker.update("chrome.exe")
    assert len(recorded) == 3
    assert recorded[1]["event_type"] == "app_stop"
    assert recorded[1]["subject"] == "winword.exe"
    assert recorded[1]["duration_sec"] == 45
    assert recorded[1]["policy_id"] == "pol-58"

    assert recorded[2]["event_type"] == "app_start"
    assert recorded[2]["subject"] == "chrome.exe"
    assert recorded[2]["duration_sec"] == 0

    # Flush closes active chrome session cleanly
    fake_now += 12.0
    tracker.flush()
    assert len(recorded) == 4
    assert recorded[3]["event_type"] == "app_stop"
    assert recorded[3]["subject"] == "chrome.exe"
    assert recorded[3]["duration_sec"] == 12

    # Second flush is a no-op
    tracker.flush()
    assert len(recorded) == 4


def test_get_foreground_app_group_uses_ipc_telemetry_override() -> None:
    enforcer = _FakeEnforcer(
        {
            "app_rules": {
                "rules": [
                    {"match_type": "name", "value": "word.exe", "action": "allow", "group": "study"}
                ]
            }
        }
    )
    assert get_foreground_app_group(enforcer, override_process_name="word.exe") == (
        "word.exe",
        "study",
    )
