"""Nhiệm vụ thưởng giờ trên máy trẻ: thông báo nhiệm vụ mới, nút theo trạng thái, gửi thao tác."""

from __future__ import annotations

import agent.core.reward_tasks as rt
from agent.core.command_listener import CommandListener
from agent.core.reward_tasks import RewardTaskWorker, diff_task_notifications
from agent.tray.kid_text import nt4_text, reward_status_label, reward_task_buttons
from agent.tray.tray_app import get_tray_menu_labels


class _Resp:
    def __init__(self, code, data):
        self.status_code = code
        self._data = data

    def json(self):
        return self._data


def _worker(monkeypatch, responses, notes):
    store: dict[str, str] = {}
    monkeypatch.setattr(rt, "_load_seen", lambda: dict(store))
    monkeypatch.setattr(rt, "_save_seen", lambda s: (store.clear(), store.update(s)))
    calls: list[tuple] = []

    def request_fn(method, path, **kw):
        calls.append((method, path, kw))
        return responses(method, path, kw)

    w = RewardTaskWorker("https://srv", notify=lambda t, p: notes.append((t, p)), request_fn=request_fn)
    return w, calls


def test_diff_notifies_new_cancelled_and_rejected_once() -> None:
    items = [{"id": "t1", "status": "assigned", "title": "Dọn phòng", "reward_minutes": 15}]
    notes, seen = diff_task_notifications({}, items)
    assert [n[0] for n in notes] == ["reward_task_new"] and seen == {"t1": "assigned"}
    assert diff_task_notifications(seen, items)[0] == []  # không lặp lại
    notes, _ = diff_task_notifications(seen, [{"id": "t1", "status": "cancelled", "title": "x"}])
    assert notes[0][0] == "reward_task_cancelled"
    notes, _ = diff_task_notifications({"t1": "completed_pending"}, [{"id": "t1", "status": "rejected"}])
    assert notes[0][0] == "reward_task_rejected"
    # Nhiệm vụ cũ đã hủy lần đầu thấy thì không báo
    assert diff_task_notifications({}, [{"id": "t2", "status": "cancelled", "deleted": True}])[0] == []


def test_worker_fetch_notifies_and_snapshot(monkeypatch) -> None:
    notes: list = []
    items = [{"id": "t1", "status": "assigned", "title": "Dọn phòng", "reward_minutes": 15}]
    w, _calls = _worker(monkeypatch, lambda m, p, kw: _Resp(200, {"items": items}), notes)
    assert w.get_snapshot() == {"items": [], "online": False}
    w.fetch_once()
    w.fetch_once()
    assert [n[0] for n in notes] == ["reward_task_new"]
    assert w.get_snapshot()["online"] is True and w.get_snapshot()["items"][0]["id"] == "t1"


def test_worker_act_posts_action_and_reports_server_error(monkeypatch) -> None:
    notes: list = []

    def responses(method, path, kw):
        if method == "post" and kw["json"]["action"] == "complete":
            return _Resp(409, {"detail": "Nhiệm vụ không ở trạng thái cho phép thao tác này"})
        if method == "post":
            return _Resp(200, {"id": "t1", "status": "in_progress"})
        return _Resp(200, {"items": []})

    w, calls = _worker(monkeypatch, responses, notes)
    code, data = w.act("t1", "accept")
    assert code == 200 and data["status"] == "in_progress"
    assert ("post", "/rewards/device/t1/action") == calls[0][:2]
    code, data = w.act("t1", "complete")
    assert code == 409 and "trạng thái" in data["error"]
    assert w.act("t1", "hack")[0] == 400


def test_worker_offline_does_not_crash(monkeypatch) -> None:
    def boom(*_a, **_k):
        raise OSError("down")

    w, _ = _worker(monkeypatch, boom, [])
    assert w.fetch_once() is None
    assert w.act("t1", "accept")[0] == 503


def test_ws_command_triggers_refresh() -> None:
    hits: list = []
    cl = CommandListener(
        ws_url="wss://x/commands/ws/d",
        token_provider=lambda: "t",
        on_reward_tasks_changed=lambda cmd: hits.append(cmd["type"]),
    )
    assert cl.dispatch_command('{"type": "reward_task_new", "task_id": "t1"}') is True
    assert cl.dispatch_command('{"type": "reward_task_cancelled", "task_id": "t1"}') is True
    assert hits == ["reward_task_new", "reward_task_cancelled"]


def test_buttons_and_labels_follow_status() -> None:
    assert [a for _l, a in reward_task_buttons({"status": "assigned"})] == ["accept", "decline"]
    assert [a for _l, a in reward_task_buttons({"status": "in_progress"})] == ["complete", "skip"]
    for st in ("completed_pending", "approved", "rejected", "declined", "cancelled"):
        assert reward_task_buttons({"status": st}) == []
    assert reward_status_label({"status": "approved", "reward_minutes": 40})[0].endswith("+40 phút")
    assert "hủy" in reward_status_label({"status": "cancelled"})[0]
    assert "từ chối" in reward_status_label({"status": "declined"})[0]


def test_kid_notification_texts_and_menu_item() -> None:
    title, body = nt4_text({"type": "reward_task_new", "title": "Dọn phòng", "reward_minutes": 15})
    assert "nhiệm vụ mới" in title and "Dọn phòng" in body and "15 phút" in body
    assert "hủy" in nt4_text({"type": "reward_task_cancelled", "title": "x"})[0]
    assert "chưa duyệt" in nt4_text({"type": "reward_task_rejected", "title": "x"})[0]
    assert "Nhiệm vụ của em" in get_tray_menu_labels()
