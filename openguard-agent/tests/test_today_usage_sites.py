"""Hồi quy: màn hình "Hôm nay em đã dùng gì?" không được mất trang web khi bé dùng nhiều app.

Lỗi cũ: ``/today-usage`` dùng một truy vấn chung ``LIMIT 10`` xếp theo số giây, nên khi có từ
10 ứng dụng trở lên thì tên miền (0 giây) và lượt chặn bị đẩy ra ngoài -> "chưa vào trang web nào".
"""

from __future__ import annotations

from agent.core import config as agent_config
from agent.core.event_queue import enqueue_event
from agent.core.ipc_server import IPCHandler
from agent.tray.kid_text import summarize_today


def test_sites_and_blocked_survive_when_many_apps_used(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    for i in range(14):  # 14 ứng dụng đều có thời lượng > 0
        enqueue_event("app_stop", subject=f"app{i}.exe", duration_sec=60 + i)
    for _ in range(25):  # tên miền nền của Windows: nhiều lượt
        enqueue_event("domain_query", subject="microsoft.com")
    enqueue_event("domain_query", subject="bongdaplus.vn")  # trang bé thật sự vào: chỉ 1 lượt
    enqueue_event("blocked_domain", subject="dotabuff.com")

    items = IPCHandler._query_today_usage(IPCHandler.__new__(IPCHandler))["items"]
    summary = summarize_today(items)

    assert "bongdaplus.vn" in {s["name"] for s in summary["sites"]}
    assert summary["blocked_count"] == 1
    assert len(summary["apps"]) >= 10
