"""Nhiệm vụ thưởng giờ trên máy trẻ: lấy danh sách từ Server, báo nhiệm vụ mới cho Tray, gửi thao tác.

Server đẩy lệnh ``reward_task_new`` / ``reward_task_cancelled`` qua WebSocket để Agent hỏi lại
ngay; ngoài ra worker tự hỏi lại định kỳ (mặc định 30 giây) để không bỏ sót khi mất kết nối.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable

from agent.core.logger import get_logger

logger = get_logger("reward_tasks")

CHILD_ACTIONS = frozenset({"accept", "decline", "skip", "complete"})
SEEN_STATE_KEY = "reward_task_seen"
DEFAULT_INTERVAL_SEC = 30.0


def _default_notify(notif_type: str, payload: dict) -> None:
    from agent.core.notifier import push_notification

    push_notification(notif_type, payload)


def _load_seen() -> dict[str, str]:
    try:
        from agent.core.local_store import get_state

        raw = get_state(SEEN_STATE_KEY)
        data = json.loads(raw) if raw else {}
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except Exception as exc:  # noqa: BLE001
        logger.debug("Không đọc được trạng thái nhiệm vụ đã thấy: %s", exc)
        return {}


def _save_seen(seen: dict[str, str]) -> None:
    try:
        from agent.core.local_store import set_state

        set_state(SEEN_STATE_KEY, json.dumps(seen, ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        logger.debug("Không lưu được trạng thái nhiệm vụ đã thấy: %s", exc)


def diff_task_notifications(
    seen: dict[str, str], items: list[dict[str, Any]]
) -> tuple[list[tuple[str, dict]], dict[str, str]]:
    """So danh sách mới với trạng thái đã thấy, trả về (các thông báo cần hiện, trạng thái mới).

    - Nhiệm vụ chưa thấy bao giờ và đang "assigned" → ``reward_task_new``.
    - Nhiệm vụ đã thấy, nay thành "cancelled" → ``reward_task_cancelled``.
    - Nhiệm vụ đã thấy, nay thành "rejected" → ``reward_task_rejected``.

    Ví dụ Input: seen={}, items=[{"id": "t1", "status": "assigned", "title": "Dọn phòng"}]
    Ví dụ Output: ([("reward_task_new", {"task_id": "t1", "title": "Dọn phòng", ...})], {"t1": "assigned"})
    """
    notes: list[tuple[str, dict]] = []
    new_seen: dict[str, str] = {}
    for it in items:
        tid = str(it.get("id") or "")
        if not tid:
            continue
        status = str(it.get("status") or "")
        new_seen[tid] = status
        prev = seen.get(tid)
        payload = {
            "task_id": tid,
            "title": str(it.get("title") or ""),
            "reward_minutes": int(it.get("reward_minutes") or 0),
        }
        if prev is None:
            if status == "assigned" and not it.get("deleted"):
                notes.append(("reward_task_new", payload))
        elif prev != status:
            if status == "cancelled":
                notes.append(("reward_task_cancelled", payload))
            elif status == "rejected":
                notes.append(("reward_task_rejected", payload))
    return notes, new_seen


class RewardTaskWorker(threading.Thread):
    """Luồng nền giữ danh sách nhiệm vụ mới nhất của trẻ và hiện thông báo khi có thay đổi."""

    def __init__(
        self,
        server_base_url: str,
        verify_cert_path: str | None = None,
        pinned_cert_path: str | None = None,
        interval_sec: float = DEFAULT_INTERVAL_SEC,
        notify: Callable[[str, dict], None] | None = None,
        request_fn: Callable[..., Any] | None = None,
    ) -> None:
        super().__init__(daemon=True, name="reward-tasks")
        self.server_base_url = server_base_url.rstrip("/")
        self.verify_cert_path = verify_cert_path
        self.pinned_cert_path = pinned_cert_path
        self.interval_sec = interval_sec
        self.notify = notify or _default_notify
        self._request_fn = request_fn
        self._items: list[dict[str, Any]] = []
        self._last_ok_ts: float | None = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop_event = threading.Event()

    def _request(self, method: str, path: str, **kwargs):
        if self._request_fn is not None:
            return self._request_fn(method, path, **kwargs)
        from agent.core.sync_client import call_with_auto_refresh

        return call_with_auto_refresh(
            method,
            f"{self.server_base_url}{path}",
            self.server_base_url,
            verify_cert_path=self.verify_cert_path,
            pinned_cert_path=self.pinned_cert_path,
            timeout=10,
            **kwargs,
        )

    def refresh_now(self) -> None:
        """Đánh thức worker để hỏi Server ngay (khi nhận lệnh WebSocket)."""
        self._wake.set()

    def fetch_once(self) -> list[dict[str, Any]] | None:
        """Lấy danh sách nhiệm vụ, cập nhật bộ nhớ đệm và đẩy thông báo cho phần thay đổi."""
        try:
            resp = self._request("get", "/rewards/device")
            if resp.status_code != 200:
                logger.debug("Lấy nhiệm vụ lỗi HTTP %s", resp.status_code)
                return None
            items = list((resp.json() or {}).get("items") or [])
        except Exception as exc:  # noqa: BLE001 - mất mạng không được làm chết worker
            logger.debug("Lấy nhiệm vụ lỗi: %s", exc)
            return None
        notes, new_seen = diff_task_notifications(_load_seen(), items)
        for ntype, payload in notes:
            try:
                self.notify(ntype, payload)
            except Exception as exc:  # noqa: BLE001
                logger.debug("Không đẩy được thông báo nhiệm vụ: %s", exc)
        _save_seen(new_seen)
        with self._lock:
            self._items = items
            self._last_ok_ts = time.time()
        return items

    def get_snapshot(self) -> dict[str, Any]:
        """Danh sách nhiệm vụ đang lưu cho Tray: {"items": [...], "online": bool}."""
        with self._lock:
            return {"items": list(self._items), "online": self._last_ok_ts is not None}

    def act(self, task_id: str, action: str, child_note: str | None = None) -> tuple[int, dict]:
        """Gửi thao tác của trẻ lên Server; trả về (mã HTTP, dữ liệu hoặc {"error": ...})."""
        if action not in CHILD_ACTIONS:
            return 400, {"error": "Thao tác không hợp lệ"}
        body: dict[str, Any] = {"action": action}
        if child_note:
            body["child_note"] = str(child_note)[:300]
        try:
            resp = self._request("post", f"/rewards/device/{task_id}/action", json=body)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Gửi thao tác nhiệm vụ lỗi: %s", exc)
            return 503, {"error": "Chưa kết nối được máy chủ của bố mẹ, em thử lại sau nhé."}
        try:
            data = resp.json() or {}
        except ValueError:
            data = {}
        if resp.status_code != 200:
            return resp.status_code, {"error": str(data.get("detail") or "Không gửi được")}
        self.fetch_once()
        return 200, data

    def run(self) -> None:
        while not self._stop_event.is_set():
            self.fetch_once()
            self._wake.wait(self.interval_sec)
            self._wake.clear()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake.set()
