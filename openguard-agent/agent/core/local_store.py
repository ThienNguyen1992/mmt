"""Kho lưu trữ SQLite cục bộ (`ogk_agent.db`) với WAL mode cho policy, sự kiện và trạng thái."""

import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from agent.core.config import ensure_app_data_dir
from agent.core.logger import get_logger

logger = get_logger("local_store")
# Khóa tái nhập bảo vệ thao tác ghi SQLite đồng thời giữa các luồng
_write_lock = threading.RLock()
# Khóa bảo vệ quá trình khởi tạo lược đồ bảng một lần duy nhất cho mỗi đường dẫn DB
_schema_lock = threading.Lock()
# Tập các đường dẫn DB đã được khởi tạo schema và cấu hình WAL trong phiên chạy hiện tại
_initialized_dbs: set[str] = set()
_wal_dbs: set[str] = set()

# Câu lệnh SQL tạo các bảng SQLite cục bộ (chỉ thực thi 1 lần cho mỗi file DB)
_SCHEMA_SQL = """
    CREATE TABLE IF NOT EXISTS policy_cache (
        device_id     TEXT PRIMARY KEY,
        policy_id     TEXT NOT NULL DEFAULT '0',
        version       INTEGER NOT NULL,
        content_json  TEXT NOT NULL,
        signature     TEXT NOT NULL,
        cached_at     TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS pending_events (
        idempotency_key TEXT PRIMARY KEY,
        ts              TEXT NOT NULL,
        device_id       TEXT NOT NULL,
        child_id        TEXT NOT NULL,
        type            TEXT NOT NULL,
        subject         TEXT,
        duration_sec    INTEGER DEFAULT 0,
        policy_id       TEXT,
        synced          INTEGER DEFAULT 0,
        retry_count     INTEGER DEFAULT 0,
        created_at      TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_pending_unsynced
        ON pending_events(synced, created_at);

    CREATE TABLE IF NOT EXISTS agent_state (
        key        TEXT PRIMARY KEY,
        value      TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS app_names (
        process_name TEXT PRIMARY KEY,
        display_name TEXT NOT NULL,
        synced       INTEGER DEFAULT 0,
        created_at   TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS notifications (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        notif_type TEXT NOT NULL,
        payload    TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
"""

# Bảng lịch sử policy tách riêng để nâng cấp DB cũ không cần chạy lại toàn bộ schema.
_POLICY_HISTORY_SQL = """
    CREATE TABLE IF NOT EXISTS policy_history (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        device_id    TEXT NOT NULL,
        policy_id    TEXT NOT NULL DEFAULT '',
        version      INTEGER NOT NULL,
        content_json TEXT NOT NULL,
        signature    TEXT NOT NULL,
        applied_at   TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_policy_history_device
        ON policy_history(device_id, applied_at DESC);
"""


def ensure_policy_history_table(conn: sqlite3.Connection) -> None:
    """Tạo bảng `policy_history` nếu chưa có (an toàn khi nâng cấp từ DB cũ).

    Ví dụ Input: conn=<sqlite3.Connection>
    Ví dụ Output: None
    """
    conn.executescript(_POLICY_HISTORY_SQL)


def list_policy_history(device_id: str, limit: int = 500) -> list[dict]:
    """Đọc lịch sử policy đã áp dụng của thiết bị, mới nhất trước.

    Nếu chưa có dòng lịch sử nào (bản cũ chưa ghi), trả về policy trong `policy_cache`
    như một mốc duy nhất để trẻ vẫn thấy luật đang áp dụng.

    Ví dụ Input: device_id="dev-1", limit=500
    Ví dụ Output: [{"version": 5, "content_json": "{...}", "applied_at": "..."}]
    """
    with get_connection() as conn:
        ensure_policy_history_table(conn)
        rows = conn.execute(
            """
            SELECT version, content_json, applied_at
            FROM policy_history WHERE device_id=?
            ORDER BY datetime(applied_at) DESC, id DESC LIMIT ?
            """,
            (device_id, limit),
        ).fetchall()
        if rows:
            return [dict(r) for r in rows]
        cached = conn.execute(
            "SELECT version, content_json, cached_at AS applied_at "
            "FROM policy_cache WHERE device_id=?",
            (device_id,),
        ).fetchone()
    return [dict(cached)] if cached else []


def get_db_path() -> str:
    """Trả về đường dẫn tệp SQLite `ogk_agent.db` dựa theo `DATA_DIR` hiện tại.

    Ví dụ Output: "C:/ProgramData/OpenGuardKids/data/ogk_agent.db"
    """
    # Đọc động từ config để pytest monkeypatch DATA_DIR hoạt động sạch sẽ
    from agent.core import config as cfg

    return os.path.join(cfg.DATA_DIR, "ogk_agent.db")


@contextmanager
def get_connection(ensure_schema: bool = True):
    """Mở kết nối SQLite đã bật chế độ WAL, synchronous NORMAL và foreign_keys.

    Ví dụ Input: ensure_schema=True
    Ví dụ Output: Context manager trả về đối tượng sqlite3.Connection
    """
    db_path = get_db_path()
    existed = os.path.exists(db_path)
    if not existed:
        _initialized_dbs.discard(db_path)
        _wal_dbs.discard(db_path)
        ensure_app_data_dir()
    conn = sqlite3.connect(db_path, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    if db_path not in _wal_dbs:
        conn.execute("PRAGMA journal_mode=WAL;")
        _wal_dbs.add(db_path)
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    if ensure_schema and db_path not in _initialized_dbs:
        with _schema_lock:
            if db_path not in _initialized_dbs:
                conn.executescript(_SCHEMA_SQL)
                conn.commit()
                _initialized_dbs.add(db_path)
    try:
        yield conn
    finally:
        conn.close()


def init_schema() -> None:
    """Khởi tạo 1 lần các bảng policy_cache, pending_events, agent_state, app_names, notifications.

    Ví dụ Output: None
    """
    db_path = get_db_path()
    if db_path in _initialized_dbs and os.path.exists(db_path):
        return
    ensure_app_data_dir()
    with _write_lock, get_connection(ensure_schema=False) as conn:
        with _schema_lock:
            conn.executescript(_SCHEMA_SQL)
            conn.commit()
            _initialized_dbs.add(db_path)


def set_state(key: str, value: str) -> None:
    """Lưu hoặc cập nhật một cặp khóa-giá trị vào bảng `agent_state`.

    Ví dụ Input: key="usage_date", value="2026-12-12"
    Ví dụ Output: None
    """
    set_states({key: value})


def set_states(values: dict[str, str]) -> None:
    """Lưu hoặc cập nhật hàng loạt cặp khóa-giá trị vào `agent_state` trong một giao dịch."""
    if not values:
        return
    now_iso = datetime.now(timezone.utc).isoformat()
    rows = [(k, str(v), now_iso) for k, v in values.items()]
    with _write_lock, get_connection() as conn:
        conn.executemany(
            """
            INSERT INTO agent_state (key, value, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
            """,
            rows,
        )
        conn.commit()


def get_states(keys: list[str]) -> dict[str, str]:
    """Đọc nhiều khóa từ `agent_state` trong một lần truy vấn SQLite."""
    if not keys:
        return {}
    placeholders = ",".join("?" for _ in keys)
    with get_connection() as conn:
        rows = conn.execute(
            f"SELECT key, value FROM agent_state WHERE key IN ({placeholders})",
            keys,
        ).fetchall()
    return {r["key"]: r["value"] for r in rows}


def get_state(key: str, default: str | None = None) -> str | None:
    """Đọc giá trị chuỗi theo `key` từ bảng `agent_state` hoặc trả về `default`.

    Ví dụ Input: key="usage_date", default=""
    Ví dụ Output: "2026-12-12"
    """
    with get_connection() as conn:
        row = conn.execute("SELECT value FROM agent_state WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def get_state_int(key: str, default: int = 0) -> int:
    """Đọc giá trị số nguyên từ `agent_state`, trả về `default` nếu thiếu hoặc lỗi định dạng.

    Ví dụ Input: key="offline_failure_count", default=0
    Ví dụ Output: 3
    """
    raw = get_state(key)
    try:
        return int(raw) if raw is not None else default
    except ValueError:
        return default


def purge_synced_events(older_than_days: int = 7) -> int:
    """Xóa các sự kiện đã đồng bộ (`synced=1`) cũ hơn `older_than_days` ngày để gọn DB.

    Ví dụ Input: older_than_days=7
    Ví dụ Output: 120 (số bản ghi đã xóa)
    """
    with _write_lock, get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM pending_events WHERE synced=1 AND created_at < datetime('now', ?)",
            (f"-{older_than_days} days",),
        )
        conn.commit()
        return cur.rowcount


# Xóa lịch sử web/app của lần cài trước khi ghép đôi lại (cài lại dùng chung thư mục ProgramData):
# 1. Xóa hàng đợi sự kiện `pending_events` (kể cả bản chưa gửi của lần cài cũ) và thông báo còn treo.
# 2. Giữ nguyên `agent_state` (giờ đã dùng hôm nay) để cài lại không thành cách "hồi" thêm giờ chơi.
def clear_activity_for_new_install() -> int:
    """Đặt lại bộ đếm web/app để Tray chỉ tính từ lúc cài xong.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: 37 (số sự kiện cũ đã xóa)
    """
    with _write_lock, get_connection() as conn:
        removed = conn.execute("DELETE FROM pending_events").rowcount
        conn.execute("DELETE FROM notifications")
        conn.commit()
    return int(removed or 0)


# Đặt lại mốc phiên bản chính sách khi ghép đôi lại:
# 1. Agent từ chối chính sách có phiên bản thấp hơn bản đang lưu (chống phát lại bản cũ), nên khi
#    phụ huynh chủ động ghép đôi lại (kể cả sau khi khôi phục server từ bản sao lưu) phải bắt đầu
#    lại từ đầu thay vì kẹt ở phiên bản cũ.
def clear_policy_cache() -> None:
    """Xóa chính sách đang lưu đệm để lần đồng bộ kế tiếp nhận bản của server làm mốc mới.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: None
    """
    with _write_lock, get_connection() as conn:
        conn.execute("DELETE FROM policy_cache")
        conn.commit()


def clear_all_local_data() -> None:
    """F3: Thực thi khi phụ huynh bấm 'Xóa toàn bộ dữ liệu của con tôi'."""
    with _write_lock, get_connection() as conn:
        conn.executescript("""
            DELETE FROM pending_events;
            DELETE FROM notifications;
            DELETE FROM app_names;
            DELETE FROM agent_state WHERE key LIKE 'usage_%' OR key LIKE 'group_exhausted_%';
            """)
        conn.commit()
    logger.info("Đã xóa sạch dữ liệu sử dụng và hàng đợi event trong bộ đệm Agent")
