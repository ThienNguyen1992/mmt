"""Trang minh bạch: lịch sử bị chặn theo ngày giờ máy, trang web hôm nay, lịch sử đổi luật."""

from __future__ import annotations

import json
from datetime import datetime, time, timedelta, timezone

from agent.core import config as agent_config
from agent.core.event_queue import enqueue_event
from agent.core.ipc_server import IPCHandler
from agent.core.local_store import ensure_policy_history_table, get_connection
from agent.tray.kid_text import render_today_page


class _FakeRuntime:
    device_id = "dev-history"

    def get_status_snapshot(self) -> dict:
        return {
            "online": True,
            "is_locked": False,
            "quota_used_min": 0,
            "quota_remaining_min": 30,
        }


def _handler() -> IPCHandler:
    handler = IPCHandler.__new__(IPCHandler)
    handler.runtime = _FakeRuntime()
    return handler


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat()


def test_today_uses_local_midnight_not_utc(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    today = datetime.now().astimezone().date()
    local_midnight = datetime.combine(today, time(0, 0)).astimezone()
    yesterday_noon = local_midnight - timedelta(hours=12)
    today_morning = local_midnight + timedelta(hours=9)

    enqueue_event("domain_query", subject="hocmai.vn", ts=_iso(today_morning))
    enqueue_event("domain_query", subject="old-site.vn", ts=_iso(yesterday_noon))
    enqueue_event("blocked_domain", subject="dotabuff.com", ts=_iso(today_morning))
    enqueue_event("blocked_domain", subject="old-block.vn", ts=_iso(yesterday_noon))

    handler = _handler()
    sites = handler._query_today_sites(1)
    blocked = handler._query_today_blocked(1)

    assert [s["name"] for s in sites["items"]] == ["hocmai.vn"]
    assert [b["name"] for b in blocked["items"]] == ["dotabuff.com"]
    assert blocked["items"][0]["label"].startswith("Trang web · ")


def test_pages_have_ten_items_and_clamp(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    stamp = _iso(datetime.now().astimezone())
    for i in range(12):
        enqueue_event("domain_query", subject=f"site{i}.vn", ts=stamp)
        enqueue_event("blocked_app", subject=f"game{i}.exe", ts=stamp)

    handler = _handler()
    first = handler._query_today_sites(1)
    second = handler._query_today_sites(2)
    assert (first["page"], first["pages"], len(first["items"])) == (1, 2, 10)
    assert (second["page"], len(second["items"])) == (2, 2)
    assert handler._query_today_sites(99)["page"] == 2
    assert handler._query_today_blocked(1)["pages"] == 2


def test_policy_history_keeps_full_history_with_diffs(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    with get_connection() as conn:
        ensure_policy_history_table(conn)
        for version in range(1, 13):
            content = {"quota_weekday_min": version}
            conn.execute(
                "INSERT INTO policy_history "
                "(device_id, policy_id, version, content_json, signature, applied_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "dev-history",
                    f"pol-{version}",
                    version,
                    json.dumps(content),
                    "sig",
                    f"2026-12-{version:02d}T10:00:00+00:00",
                ),
            )
        conn.commit()

    handler = _handler()
    first = handler._query_policy_history(1)
    last = handler._query_policy_history(2)

    assert (first["page"], first["pages"], len(first["items"])) == (1, 2, 10)
    newest_text = " ".join(text for _, text in first["items"][0]["changes"])
    assert "đổi từ 11 phút thành 12 phút" in newest_text
    oldest_text = " ".join(text for _, text in last["items"][-1]["changes"])
    assert "lần đầu" in oldest_text


def test_transparency_page_renders_history_sections_and_pager(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    stamp = _iso(datetime.now().astimezone())
    for i in range(11):
        enqueue_event("domain_query", subject=f"site{i}.vn", ts=stamp)
    enqueue_event("blocked_domain", subject="dotabuff.com", ts=stamp)

    handler = _handler()
    history = {
        "token": "tok-123",
        "sites": handler._query_today_sites(1),
        "blocked": handler._query_today_blocked(1),
        "policy": handler._query_policy_history(1),
    }
    page = render_today_page(
        handler._query_today_usage()["items"],
        handler.runtime.get_status_snapshot(),
        history=history,
    )

    assert "Trang web em đã vào hôm nay" in page
    assert "Giữ an toàn cho em" in page
    assert "Bố mẹ đã đổi luật gì?" in page
    assert "Trang 1/2" in page
    assert "sites_page=2" in page and "tok-123" in page
    assert "dotabuff.com" in page
