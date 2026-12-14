"""Hồi quy: một event bị Server từ chối (422) không được làm mất cả lô event hợp lệ."""

from unittest.mock import MagicMock

import pytest
import requests

from agent.core import config as agent_config
from agent.core import event_queue, local_store, sync_client
from agent.core.dns_proxy.domain_matcher import normalize_reported_domain
from agent.core.ipc_server import IPCServer
from agent.core.ipc_token import rotate_ipc_token
from agent.service.agent_runtime import AgentRuntime


@pytest.fixture
def agent_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))
    agent_config.save_config(
        {"device_id": "dev-rv", "child_id": "child-rv", "access_token": "jwt", "enrolled": True}
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("hocmai.vn", "hocmai.vn"),
        ("  HocMai.VN. ", "hocmai.vn"),
        ("https://www.hocmai.vn/khoa-hoc?id=1#x", "www.hocmai.vn"),
        ("hocmai.vn/bai-giang", "hocmai.vn"),
        ("http://user@vio.edu.vn:8080/", "vio.edu.vn"),
        ("", ""),
        ("khong phai ten mien", ""),
        ("localhost", ""),
        ("<script>", ""),
    ],
)
def test_normalize_reported_domain(raw, expected):
    assert normalize_reported_domain(raw) == expected


def _fake_server(posts):
    """Server giả: từ chối 422 mọi lô có subject chứa URL (giống validator NT2 của Server)."""

    def fake_post(url, json=None, headers=None, timeout=15):
        posts.append([ev["idempotency_key"] for ev in json["events"]])
        bad = any("/" in (ev["subject"] or "") for ev in json["events"])
        resp = MagicMock(status_code=422 if bad else 200)
        if bad:
            resp.raise_for_status.side_effect = requests.HTTPError("422")
        return resp

    return fake_post


def test_rejected_event_is_quarantined_and_rest_of_batch_synced(agent_dirs):
    good = [event_queue.enqueue_event("app_start", subject=f"app{i}.exe") for i in range(3)]
    bad = event_queue.enqueue_event("unlock_request", subject="wrong_block:https://hocmai.vn/")
    good.append(event_queue.enqueue_event("app_stop", subject="word.exe"))

    posts: list[list[str]] = []
    session = MagicMock()
    session.post.side_effect = _fake_server(posts)
    worker = sync_client.EventSyncWorker("https://127.0.0.1:8443", batch_size=50, session=session)

    assert worker.sync_once() == 4
    assert worker.consecutive_failures == 0
    assert event_queue.count_pending() == 0  # event lỗi đã bị cách ly, không chặn hàng đợi

    with local_store.get_connection() as conn:
        rows = {
            r["idempotency_key"]: r["synced"]
            for r in conn.execute("SELECT idempotency_key, synced FROM pending_events")
        }
    assert all(rows[k] == 1 for k in good)
    assert rows[bad] == 0

    # Lượt sau không gửi lại event đã cách ly
    posts.clear()
    assert worker.sync_once() == 0
    assert posts == []


def test_ipc_report_wrong_block_normalizes_url_and_rejects_garbage(agent_dirs):
    local_store.init_schema()
    token = rotate_ipc_token()
    srv = IPCServer(runtime=AgentRuntime(start_network=False), port=0)
    srv.start()
    try:
        base = f"http://127.0.0.1:{srv.port}"
        headers = {"X-IPC-Token": token}
        ok = requests.post(
            f"{base}/report-wrong-block",
            json={"subject": "https://hocmai.vn/khoa-hoc?id=1"},
            headers=headers,
            timeout=3,
        )
        assert ok.status_code == 200
        bad = requests.post(
            f"{base}/report-wrong-block", json={"subject": "a/b c"}, headers=headers, timeout=3
        )
        assert bad.status_code == 400
        bad_minutes = requests.post(
            f"{base}/request-extra-time", json={"minutes": "abc"}, headers=headers, timeout=3
        )
        assert bad_minutes.status_code == 400
    finally:
        srv.stop()

    subjects = [e["subject"] for e in event_queue.get_pending_batch(limit=10)]
    assert subjects == ["wrong_block:hocmai.vn"]
