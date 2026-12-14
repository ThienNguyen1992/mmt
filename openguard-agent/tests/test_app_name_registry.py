"""Agent đọc tên thật của app từ file .exe, xếp hàng và gửi lên Server đúng một lần."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent.core import app_name_registry as reg
from agent.core import config as cfg
from agent.core import local_store
from agent.core.foreground_app import AppSessionTracker
from agent.core.sync_client import EventSyncWorker


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    local_store.init_schema()
    reg.reset_checked_cache()


def test_records_real_name_once_and_skips_curated_apps() -> None:
    calls: list[str] = []

    def describe(name: str) -> str | None:
        calls.append(name)
        return "Apex Legends"

    assert reg.record_app_name("R5Apex.exe", describe) is True
    assert reg.record_app_name("r5apex.exe", describe) is False  # đã xử lý
    assert reg.record_app_name("dota2.exe", describe) is False  # đã có trong bảng chuẩn
    assert calls == ["r5apex.exe"]
    assert reg.get_pending_names() == [
        {"process_name": "r5apex.exe", "display_name": "Apex Legends"}
    ]


@pytest.mark.parametrize(
    "desc",
    [None, "", "r5apex", "R5APEX.EXE", "<b>x</b>", "go to https://x.test", "A" * 121],
)
def test_ignores_useless_or_unsafe_descriptions(desc: str | None) -> None:
    assert reg.record_app_name("r5apex.exe", lambda n: desc) is False
    assert reg.get_pending_names() == []


def test_missing_exe_is_retried_later() -> None:
    assert reg.record_app_name("late.exe", lambda n: None) is False
    assert reg.record_app_name("late.exe", lambda n: "Late Game") is True


def test_mark_synced_and_clear_all() -> None:
    reg.record_app_name("a.exe", lambda n: "App A")
    reg.record_app_name("b.exe", lambda n: "App B")
    assert reg.mark_names_synced(["a.exe"]) == 1
    assert [x["process_name"] for x in reg.get_pending_names()] == ["b.exe"]
    local_store.clear_all_local_data()
    assert reg.get_pending_names() == []


def test_tracker_records_name_on_new_foreground_app_and_survives_errors() -> None:
    seen: list[str] = []

    def recorder(name: str) -> None:
        seen.append(name)
        if name == "boom.exe":
            raise RuntimeError("psutil lỗi")

    events: list[dict] = []
    t = AppSessionTracker(
        "dev", "kid", None, enqueue_fn=lambda **kw: events.append(kw), name_recorder=recorder
    )
    t.update("R5Apex.exe")
    t.update("r5apex.exe")  # cùng app: không gọi lại
    t.update("boom.exe")  # recorder lỗi không được làm hỏng app_start
    assert seen == ["r5apex.exe", "boom.exe"]
    assert [e["event_type"] for e in events].count("app_start") == 2


class _Resp:
    def __init__(self, code: int) -> None:
        self.status_code = code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


def _worker(monkeypatch: pytest.MonkeyPatch, responder) -> tuple[EventSyncWorker, list]:
    from agent.core import sync_client

    posted: list = []

    def fake_call(method, url, base, **kw):
        posted.append((url, kw.get("json")))
        return responder(url, kw.get("json"))

    monkeypatch.setattr(sync_client, "call_with_auto_refresh", fake_call)
    return EventSyncWorker("https://srv:8443"), posted


def test_sync_sends_names_then_marks_them(monkeypatch: pytest.MonkeyPatch) -> None:
    reg.record_app_name("r5apex.exe", lambda n: "Apex Legends")
    w, posted = _worker(monkeypatch, lambda u, j: _Resp(200))
    w.sync_once()
    assert posted == [
        (
            "https://srv:8443/events/app-names",
            {"names": [{"process_name": "r5apex.exe", "display_name": "Apex Legends"}]},
        )
    ]
    assert reg.get_pending_names() == []
    posted.clear()
    w.sync_once()
    assert posted == []  # không có gì mới thì không gọi Server


def test_network_error_keeps_names_for_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    reg.record_app_name("r5apex.exe", lambda n: "Apex Legends")

    def boom(u, j):
        raise ConnectionError("offline")

    w, _ = _worker(monkeypatch, boom)
    w.sync_once()
    assert len(reg.get_pending_names()) == 1
    assert w.consecutive_failures == 0  # lỗi tên app không làm worker sự kiện bị backoff


def test_rejected_pair_is_dropped_without_blocking_the_good_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reg.record_app_name("good.exe", lambda n: "Good Game")
    reg.record_app_name("bad.exe", lambda n: "Bad Game")

    def responder(url, body):
        names = body["names"]
        bad = any(n["process_name"] == "bad.exe" for n in names)
        return _Resp(422 if bad else 200)

    w, posted = _worker(monkeypatch, responder)
    w.sync_once()
    assert reg.get_pending_names() == []
    assert len(posted) == 3  # 1 lô bị 422, rồi gửi lẻ 2 cặp
