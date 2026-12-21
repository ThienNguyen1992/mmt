"""Theo dõi trạng thái mất kết nối máy chủ liên tiếp và thời lượng offline (phục vụ FailMode)."""

import threading
from datetime import datetime, timezone

from agent.core.local_store import get_state, get_states, set_states
from agent.core.logger import get_logger

logger = get_logger("offline_tracker")

# Khóa lưu trong agent_state đánh dấu thời điểm bắt đầu mất kết nối máy chủ (ISO-8601)
STATE_KEY_OFFLINE_SINCE = "offline_since_iso"
# Khóa lưu trong agent_state đếm số lần lỗi kết nối liên tiếp hiện tại
STATE_KEY_FAIL_COUNT = "offline_failure_count"
# Số giây trẻ thực sự dùng máy (không khóa, không rảnh) trong lúc mất kết nối Server
STATE_KEY_OFFLINE_USED = "offline_used_sec"


class OfflineTracker:
    """Theo dõi mất kết nối liên tiếp & thời điểm offline_since_iso trong ogk_agent.db."""

    def __init__(self, failure_threshold: int = 3):
        """Khởi tạo bộ theo dõi offline với ngưỡng số lần lỗi liên tiếp trước khi kích hoạt.

        Ví dụ Input: failure_threshold=3
        Ví dụ Output: None
        """
        self.failure_threshold = failure_threshold
        self._lock = threading.Lock()

    def record_failure(self, now: datetime | None = None) -> bool:
        """Ghi nhận một lần mất kết nối và chuyển sang offline mode nếu đạt ngưỡng lỗi.

        Ví dụ Input: now=datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
        Ví dụ Output: True (nếu đã vào trạng thái offline) hoặc False
        """
        current = now or datetime.now(timezone.utc)
        with self._lock:
            states = get_states([STATE_KEY_FAIL_COUNT, STATE_KEY_OFFLINE_SINCE])
            try:
                fails = int(states.get(STATE_KEY_FAIL_COUNT) or 0) + 1
            except ValueError:
                fails = 1
            existing_since = states.get(STATE_KEY_OFFLINE_SINCE) or ""
            updates = {STATE_KEY_FAIL_COUNT: str(fails)}
            if fails >= self.failure_threshold and not existing_since:
                since_iso = current.isoformat()
                updates[STATE_KEY_OFFLINE_SINCE] = since_iso
                existing_since = since_iso
                logger.warning(
                    "Agent chuyển sang OFFLINE MODE sau %s lần lỗi liên tiếp (%s)",
                    fails,
                    since_iso,
                )
            set_states(updates)
            return bool(existing_since)

    def record_success(self) -> None:
        """Đặt lại bộ đếm lỗi và xóa mốc offline khi kết nối tới Server được khôi phục."""
        with self._lock:
            was_offline = self.is_offline()
            set_states(
                {STATE_KEY_FAIL_COUNT: "0", STATE_KEY_OFFLINE_SINCE: "", STATE_KEY_OFFLINE_USED: "0"}
            )
            if was_offline:
                logger.info("Kết nối Server khôi phục — thoát OFFLINE MODE")

    def add_offline_use(self, seconds: int) -> None:
        """Cộng số giây trẻ dùng máy khi đang mất kết nối (lưu DB, khởi động lại không mất).

        Ví dụ Input: seconds=5
        """
        if seconds <= 0:
            return
        with self._lock:
            states = get_states([STATE_KEY_OFFLINE_SINCE, STATE_KEY_OFFLINE_USED])
            if not states.get(STATE_KEY_OFFLINE_SINCE):
                return
            try:
                used = int(states.get(STATE_KEY_OFFLINE_USED) or 0)
            except ValueError:
                used = 0
            set_states({STATE_KEY_OFFLINE_USED: str(used + int(seconds))})

    def get_offline_used_sec(self) -> int:
        """Số giây trẻ đã dùng máy trong đợt mất kết nối hiện tại (0 nếu đang online).

        Ví dụ Output: 1500
        """
        try:
            return int(get_state(STATE_KEY_OFFLINE_USED) or 0)
        except ValueError:
            return 0

    def get_offline_since_iso(self) -> str | None:
        """Lấy chuỗi thời điểm bắt đầu mất kết nối dạng ISO-8601 từ `agent_state`.

        Ví dụ Output: "2026-12-12T10:00:00+00:00" (hoặc None nếu đang online)
        """
        raw = get_state(STATE_KEY_OFFLINE_SINCE)
        return raw if raw else None

    def is_offline(self) -> bool:
        """Kiểm tra thiết bị hiện có đang ở trạng thái mất kết nối máy chủ hay không.

        Ví dụ Output: True (đang offline) hoặc False (đang online)
        """
        return self.get_offline_since_iso() is not None

    def get_offline_duration_days(self, now: datetime | None = None) -> float:
        """Tính tổng số ngày thiết bị đã mất kết nối liên tục tính tới thời điểm `now`.

        Ví dụ Input: now=datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
        Ví dụ Output: 3.0
        """
        since_iso = self.get_offline_since_iso()
        if not since_iso:
            return 0.0
        since = datetime.fromisoformat(since_iso)
        if since.tzinfo is None:
            since = since.replace(tzinfo=timezone.utc)
        current = now or datetime.now(timezone.utc)
        return max(0.0, (current - since).total_seconds() / 86400.0)
