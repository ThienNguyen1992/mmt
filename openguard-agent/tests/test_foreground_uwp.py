"""App Store/UWP (vd Microsoft Solitaire) phải được ghi bằng tên app thật, không phải
"applicationframehost.exe" (khung cửa sổ mà GetForegroundWindow trả về)."""

from __future__ import annotations

from agent.core.foreground_app import (
    UWP_FRAME_HOSTS,
    AppSessionTracker,
    get_foreground_app_group,
    resolve_uwp_child_pid,
)

HOST_PID = 900
SOLITAIRE_PID = 4321


def test_resolves_child_window_owned_by_real_app() -> None:
    pids = {11: HOST_PID, 12: SOLITAIRE_PID}
    got = resolve_uwp_child_pid(1, HOST_PID, lambda h: [11, 12], lambda h: pids[h])
    assert got == SOLITAIRE_PID


def test_returns_none_when_only_frame_children() -> None:
    assert resolve_uwp_child_pid(1, HOST_PID, lambda h: [11], lambda h: HOST_PID) is None
    assert resolve_uwp_child_pid(1, HOST_PID, lambda h: [], lambda h: 0) is None


def test_enum_errors_are_tolerated() -> None:
    def boom(_h: int) -> list[int]:
        raise OSError("access denied")

    assert resolve_uwp_child_pid(1, HOST_PID, boom, lambda h: 0) is None

    def bad_pid(h: int) -> int:
        if h == 11:
            raise OSError("gone")
        return SOLITAIRE_PID

    assert resolve_uwp_child_pid(1, HOST_PID, lambda h: [11, 12], bad_pid) == SOLITAIRE_PID


def test_frame_host_name_is_known() -> None:
    assert "applicationframehost.exe" in UWP_FRAME_HOSTS


def test_solitaire_session_and_group_rule() -> None:
    events: list[dict] = []
    t = [0.0]
    tracker = AppSessionTracker(
        "dev",
        "kid",
        enforcer=None,
        enqueue_fn=lambda **kw: events.append(kw),
        mono_fn=lambda: t[0],
    )
    tracker.update("Solitaire.exe")
    t[0] = 300.0
    tracker.update("msedge.exe")

    stop = [e for e in events if e["event_type"] == "app_stop"][0]
    assert stop["subject"] == "solitaire.exe"
    assert stop["duration_sec"] == 300

    policy = {
        "app_rules": {"rules": [{"match_type": "name", "value": "solitaire", "group": "gaming"}]}
    }
    assert get_foreground_app_group(policy, "solitaire.exe") == ("solitaire.exe", "gaming")


def test_fallback_matches_detached_core_window_by_title() -> None:
    from agent.core.foreground_app import match_core_window_by_title

    wins = [("Window", 77), ("Solitaire", HOST_PID), ("Solitaire", SOLITAIRE_PID)]
    assert match_core_window_by_title("Solitaire", HOST_PID, wins) == SOLITAIRE_PID
    assert match_core_window_by_title("Calculator", HOST_PID, wins) is None
    assert match_core_window_by_title("", HOST_PID, wins) is None
