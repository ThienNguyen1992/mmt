"""Kiểm thử hồi quy cho các tối ưu hóa và sửa lỗi tầng Agent."""

from __future__ import annotations

from unittest.mock import MagicMock

from agent.core import config as agent_config
from agent.core import local_store, notifier
from agent.core.dns_proxy.domain_matcher import DomainMatcher
from agent.core.dns_proxy.server import DNSProxyServer
from agent.core.ipc_server import IPCServer
from agent.core.ipc_token import rotate_ipc_token
from agent.service.agent_runtime import AgentRuntime
from agent.tray import tray_app


def test_tray_submit_extra_time_429_uses_popup_without_name_error(monkeypatch) -> None:
    popups: list[tuple[str, str]] = []
    monkeypatch.setattr(
        tray_app,
        "show_popup_async",
        lambda title, msg, **_kw: popups.append((title, msg)),
    )
    monkeypatch.setattr(tray_app, "read_ipc_token", lambda: "tok")

    resp = MagicMock(status_code=429)
    resp.json.return_value = {"error": "Hết lượt hôm nay"}
    app = tray_app.OpenGuardTrayApp.__new__(tray_app.OpenGuardTrayApp)
    app.ipc_base_url = "http://127.0.0.1:47200"
    app.session = MagicMock()
    app.session.post.return_value = resp

    assert app._submit_extra_time(15) is False
    assert popups == [("⏱ Hết lượt xin thêm giờ", "Hết lượt hôm nay")]


def test_ipc_server_rejects_invalid_or_oversized_content_length(tmp_path, monkeypatch) -> None:
    import http.client

    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))
    local_store.init_schema()
    token = rotate_ipc_token()
    srv = IPCServer(runtime=AgentRuntime(start_network=False), port=0)
    srv.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=3)
        conn.request(
            "POST",
            "/report-wrong-block",
            body=b"",
            headers={"X-IPC-Token": token, "Content-Length": "999999"},
        )
        assert conn.getresponse().status == 413
        conn.close()

        conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=3)
        conn.request(
            "POST",
            "/report-wrong-block",
            body=b"",
            headers={"X-IPC-Token": token, "Content-Length": "not-a-number"},
        )
        assert conn.getresponse().status == 400
        conn.close()
    finally:
        srv.stop()


def test_domain_matcher_indexed_longest_match_and_keywords() -> None:
    cat_map = {
        "youtube.com": "entertainment",
        "music.youtube.com": "education",
        "dotabuff": "gaming",
    }
    matcher = DomainMatcher(
        category_map=cat_map,
        blocked_categories={"gaming"},
    )
    assert matcher.classify("sub.music.youtube.com") == "education"
    assert matcher.classify("www.dotabuff.com") == "gaming"
    assert matcher.decide("dotabuff.net")[0] == "block"

    # Đảm bảo cập nhật category_map sau khi khởi tạo vẫn tự đồng bộ chỉ mục
    cat_map["khanacademy.org"] = "education"
    assert matcher.classify("vi.khanacademy.org") == "education"


def test_dns_server_caches_matcher_until_domain_rules_change() -> None:
    srv = DNSProxyServer(category_map={"example.com": "education"})
    rules_a = {"age_preset": "6-11", "custom_blocked_domains": ["a.com"]}
    m1 = srv._build_matcher(rules_a)
    m2 = srv._build_matcher({"age_preset": "6-11", "custom_blocked_domains": ["a.com"]})
    assert m1 is m2

    m3 = srv._build_matcher({"age_preset": "6-11", "custom_blocked_domains": ["b.com"]})
    assert m3 is not m1


def test_local_store_batch_states_and_corrupt_notification(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))
    local_store.init_schema()

    local_store.set_states({"k1": "v1", "k2": "42"})
    assert local_store.get_states(["k1", "k2", "missing"]) == {"k1": "v1", "k2": "42"}

    with local_store.get_connection() as conn:
        conn.execute(
            "INSERT INTO notifications (notif_type, payload, created_at) VALUES (?, ?, ?)",
            ("broken", "{not-json", "2026-12-18T00:00:00+00:00"),
        )
        conn.commit()
    notifier.push_notification("quota_warning", {"minutes_left": 5})

    items = notifier.pop_pending_notifications()
    assert len(items) == 2
    assert items[0]["type"] == "broken"
    assert items[1]["minutes_left"] == 5
