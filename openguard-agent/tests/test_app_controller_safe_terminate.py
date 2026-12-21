"""Hết hạn mức nhóm / whitelist chỉ được đóng ứng dụng của trẻ, không đụng tiến trình hệ thống.

Lỗi gốc: mọi tiến trình không khớp luật đều thuộc nhóm mặc định ``other``. Đặt hạn mức cho nhóm đó
(ví dụ Notepad++ 1 phút) rồi hết giờ thì Agent đóng LUÔN các tiến trình nền của Windows/Hyper-V
(SearchHost, vmtoolsd, dịch vụ chạy dưới SYSTEM...) làm máy ảo hỏng hoặc treo.
"""

from __future__ import annotations

from pathlib import Path

import psutil
import pytest

from agent.core import app_controller as ac
from agent.core import config as cfg
from agent.core import event_queue, local_store, notifier
from agent.core.app_controller import CRITICAL_SYSTEM_PROCESSES, AppController, RunningApp

CHILD = "MAY-BE-AN\\be.an"


class _Enforcer:
    def __init__(self, content: dict) -> None:
        self._content = content

    def get_content(self) -> dict:
        return self._content

    def get_current_policy_id(self) -> str:
        return "pol-1"


class _ScreenTime:
    def __init__(self, remaining: dict[str, int]) -> None:
        self._remaining = remaining

    def get_group_remaining_sec(self, group: str) -> int | None:
        return self._remaining.get(group)


class _FakeProc:
    def __init__(self, name: str, user: str) -> None:
        self._name, self._user = name, user

    def name(self) -> str:
        return self._name

    def username(self) -> str:
        return self._user


@pytest.fixture()
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    notifier.pop_pending_notifications()
    event_queue.get_pending_batch(50)

    procs: dict[int, tuple[RunningApp, str, int]] = {}  # pid -> (app, user, session)
    terminated: list[int] = []

    def add(pid: int, name: str, path: str, user: str = CHILD, session: int = 1) -> None:
        procs[pid] = (RunningApp(pid=pid, name=name, exe_path=path), user, session)

    def fake_process(pid: int) -> _FakeProc:
        if pid not in procs:
            raise psutil.NoSuchProcess(pid)
        app, user, _session = procs[pid]
        return _FakeProc(app.name, user)

    monkeypatch.setattr(ac, "scan_running_processes", lambda: [p[0] for p in procs.values()])
    monkeypatch.setattr(psutil, "Process", fake_process)
    monkeypatch.setattr(ac, "_process_session_id", lambda pid: procs[pid][2])
    monkeypatch.setattr(ac, "terminate_process", lambda pid: terminated.append(pid) or True)
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: [])
    return add, terminated


def _controller(policy: dict, remaining: dict[str, int], windows: set[int]) -> AppController:
    controller = AppController(_Enforcer(policy), screen_time_counter=_ScreenTime(remaining))
    controller._visible_window_pids = lambda: windows  # type: ignore[method-assign]
    return controller


def _populate(add) -> None:
    add(100, "notepad++.exe", r"C:\Program Files\Notepad++\notepad++.exe")
    add(101, "someapp.exe", r"C:\Program Files\SomeApp\someapp.exe")  # app của trẻ, có cửa sổ
    add(102, "updater.exe", r"C:\Program Files\SomeApp\updater.exe")  # nền, không cửa sổ
    add(103, "vmtoolsd.exe", r"C:\Windows\System32\vmtoolsd.exe")  # công cụ máy ảo
    add(104, "mysvc.exe", r"C:\Program Files\Svc\mysvc.exe", "NT AUTHORITY\\SYSTEM", 0)
    add(105, "sysapp.exe", r"C:\Windows\System32\sysapp.exe")  # trong thư mục Windows, có cửa sổ
    add(106, "unknownhelper.exe", r"C:\Program Files\X\helper.exe", "NT AUTHORITY\\LOCAL SERVICE")
    add(107, "searchhost.exe", r"C:\Windows\SystemApps\SearchHost.exe")


def test_notepadpp_one_minute_quota_closes_only_child_apps(world) -> None:
    add, terminated = world
    _populate(add)
    policy = {
        "app_rules": {
            "mode": "blacklist",
            "rules": [
                {"match_type": "name", "value": "notepad++.exe", "action": "allow", "group": "other"}
            ],
            "group_quotas_min": {"other": 1},
        }
    }
    controller = _controller(policy, {"other": 0}, windows={100, 101, 105, 106})
    blocked = controller.enforce_once()

    # Notepad++ (phụ huynh liệt kê đích danh) và ứng dụng có cửa sổ của trẻ bị đóng...
    assert sorted(terminated) == [100, 101]
    assert sorted(a.pid for a in blocked) == [100, 101]
    # ...còn nền, dịch vụ SYSTEM/LOCAL SERVICE, thư mục Windows, SearchHost, vmtoolsd thì KHÔNG
    for pid in (102, 103, 104, 105, 106, 107):
        assert pid not in terminated


def test_whitelist_mode_never_closes_system_or_background_processes(world) -> None:
    add, terminated = world
    _populate(add)
    policy = {
        "app_rules": {
            "mode": "whitelist",
            "rules": [{"match_type": "name", "value": "notepad++.exe", "action": "allow"}],
        }
    }
    controller = _controller(policy, {}, windows={101, 105})
    controller.enforce_once()
    assert terminated == [101]  # chỉ ứng dụng của trẻ có cửa sổ và không được liệt kê


def test_explicit_block_rule_never_kills_system_owned_process(world) -> None:
    add, terminated = world
    add(200, "mysvc.exe", r"C:\Program Files\Svc\mysvc.exe", "NT AUTHORITY\\SYSTEM", 0)
    add(201, "game.exe", r"C:\Games\game.exe")
    policy = {
        "app_rules": {
            "mode": "blacklist",
            "rules": [
                {"match_type": "name", "value": "mysvc.exe", "action": "block", "group": "game"},
                {"match_type": "name", "value": "game.exe", "action": "block", "group": "game"},
            ],
        }
    }
    _controller(policy, {}, windows=set()).enforce_once()
    assert terminated == [201]


def test_explicit_block_still_closes_windowless_child_process(world) -> None:
    add, terminated = world
    add(300, "game.exe", r"C:\Games\game.exe")  # không cửa sổ nhưng phụ huynh chặn đích danh
    policy = {
        "app_rules": {
            "mode": "blacklist",
            "rules": [{"match_type": "name", "value": "game.exe", "action": "block"}],
        }
    }
    _controller(policy, {}, windows=set()).enforce_once()
    assert terminated == [300]


def test_vm_and_windows_shell_helpers_are_protected_names() -> None:
    for name in (
        "searchhost.exe",
        "shellexperiencehost.exe",
        "startmenuexperiencehost.exe",
        "textinputhost.exe",
        "rdpclip.exe",
        "vmtoolsd.exe",
        "msmpeng.exe",
        "dllhost.exe",
    ):
        assert name in CRITICAL_SYSTEM_PROCESSES
        assert ac.is_protected_process(RunningApp(pid=999999, name=name, exe_path=None))


def test_unreadable_owner_is_not_terminated(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Denied:
        def name(self) -> str:
            return "x.exe"

        def username(self) -> str:
            raise psutil.AccessDenied(1)

    monkeypatch.setattr(psutil, "Process", lambda pid: _Denied())
    app = RunningApp(pid=1, name="x.exe", exe_path=r"C:\Program Files\x.exe")
    assert ac.is_safe_to_terminate(app, implicit=False) is False
