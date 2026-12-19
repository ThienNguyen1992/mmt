"""Quản lý các kết nối WebSocket thời gian thực và hàng đợi lệnh khi thiết bị ngoại tuyến."""

import asyncio
import json
import threading
from collections import defaultdict

from fastapi import WebSocket

# Giới hạn số lệnh xếp hàng tối đa cho mỗi thiết bị ngoại tuyến để tránh phình bộ nhớ
MAX_PENDING_PER_DEVICE = 100


class ConnectionManager:
    """Quản lý kết nối WebSocket theo device_id để đẩy lệnh khẩn cấp (< 5s)."""

    def __init__(self) -> None:
        """Khởi tạo bảng kết nối WebSocket đang hoạt động và hàng đợi lệnh chờ.

        Ví dụ Input: ConnectionManager()
        Ví dụ Output: Đối tượng quản lý với active_connections={}, pending_offline={}
        """
        self.active_connections: dict[str, WebSocket] = {}
        self.pending_offline: dict[str, list[dict]] = defaultdict(list)
        self._lock = asyncio.Lock()
        # Bảo vệ pending_offline giữa event loop (async) và worker threadpool (heartbeat sync)
        self._queue_lock = threading.Lock()

    async def connect(self, device_id: str, websocket: WebSocket) -> None:
        """Chấp nhận kết nối WebSocket mới và lưu theo mã thiết bị.

        Ví dụ Input: device_id="dev-1", websocket=<WebSocket>
        Ví dụ Output: None (kết nối được chấp nhận và lưu vào active_connections)
        """
        await websocket.accept()
        async with self._lock:
            self.active_connections[device_id] = websocket

    async def disconnect(self, device_id: str, websocket: WebSocket | None = None) -> None:
        """Xóa kết nối WebSocket của thiết bị, chỉ khi đó đúng là kết nối đang được lưu.

        Khi Agent kết nối lại trước khi server phát hiện kết nối cũ đã chết, kết nối cũ
        ngắt sau sẽ không được phép gỡ nhầm kết nối mới.

        Ví dụ Input: device_id="dev-1", websocket=<WebSocket cũ>
        Ví dụ Output: None (giữ nguyên nếu active_connections["dev-1"] là kết nối mới)
        """
        async with self._lock:
            current = self.active_connections.get(device_id)
            if current is None:
                return
            if websocket is None or current is websocket:
                self.active_connections.pop(device_id, None)

    async def send_command(self, device_id: str, command: dict) -> bool:
        """Gửi trực tiếp lệnh JSON qua WebSocket tới thiết bị nếu đang trực tuyến.

        Ví dụ Input: device_id="dev-1", command={"type": "lock_now"}
        Ví dụ Output: True nếu gửi thành công, False nếu offline hoặc lỗi gửi
        """
        async with self._lock:
            ws = self.active_connections.get(device_id)
        if not ws:
            return False
        try:
            await ws.send_text(json.dumps(command))
            return True
        except Exception:
            await self.disconnect(device_id, ws)
            return False

    async def enqueue_or_send_command(self, device_id: str, command: dict) -> bool:
        """Gửi ngay qua WebSocket; nếu thiết bị offline thì xếp vào hàng đợi cho Heartbeat.

        Ví dụ Input: device_id="dev-1", command={"type": "unlock", "extra_min": 5}
        Ví dụ Output: True nếu đã gửi tức thời, False nếu đã đưa vào pending_offline
        """
        sent = await self.send_command(device_id, command)
        if not sent:
            with self._queue_lock:
                queue = self.pending_offline[device_id]
                queue.append(dict(command))
                if len(queue) > MAX_PENDING_PER_DEVICE:
                    del queue[: len(queue) - MAX_PENDING_PER_DEVICE]
        return sent

    async def flush_pending(self, device_id: str) -> int:
        """Đẩy ngay các lệnh đang chờ khi thiết bị vừa kết nối lại WebSocket.

        Ví dụ Input: device_id="dev-1" (đang có 1 lệnh lock_now chờ)
        Ví dụ Output: 1 (lệnh gửi lỗi được trả lại hàng đợi cho Heartbeat)
        """
        with self._queue_lock:
            pending = self.pending_offline.pop(device_id, [])
        sent = 0
        for idx, cmd in enumerate(pending):
            if not await self.send_command(device_id, cmd):
                with self._queue_lock:
                    queue = self.pending_offline[device_id]
                    queue[:0] = pending[idx:]
                    if len(queue) > MAX_PENDING_PER_DEVICE:
                        del queue[: len(queue) - MAX_PENDING_PER_DEVICE]
                break
            sent += 1
        return sent

    def pop_pending_commands(self, device_id: str) -> list[dict]:
        """Lấy và xóa toàn bộ lệnh đang chờ của thiết bị khi thiết bị gửi Heartbeat.

        Ví dụ Input: device_id="dev-1"
        Ví dụ Output: [{"type": "unlock", "extra_min": 5}]
        """
        with self._queue_lock:
            return self.pending_offline.pop(device_id, [])


# Thể hiện singleton dùng chung để đẩy lệnh từ API đến Agent
manager = ConnectionManager()
