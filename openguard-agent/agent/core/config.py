"""Quản lý cấu hình JSON cục bộ, đường dẫn ProgramData và mã hóa token qua DPAPI."""

import json
import os
import threading

# Thư mục gốc của OpenGuard Kids trong ProgramData trên Windows
APP_ROOT_DIR = os.path.join(os.environ.get("ProgramData", "C:\\ProgramData"), "OpenGuardKids")
# Tách 2 thư mục con để siết ACL:
# - DATA_DIR: CHỈ SYSTEM & Administrators (chứa DB, config DPAPI, logs)
# - IPC_DIR:  SYSTEM & Admins Full, Users Read-Only (chỉ chứa ipc_token.txt cho Tray UI)
# Thư mục dữ liệu riêng tư của Service (SQLite DB, agent_config.json, logs)
DATA_DIR = os.path.join(APP_ROOT_DIR, "data")
# Thư mục chia sẻ chỉ-đọc cho Tray UI lấy token xác thực IPC
IPC_DIR = os.path.join(APP_ROOT_DIR, "ipc")
# Tên alias cũ của DATA_DIR để giữ tương thích ngược trong bộ test
APP_DATA_DIR = DATA_DIR  # alias tương thích ngược trong test
# Đường dẫn mặc định tới tệp cấu hình chính của Agent
CONFIG_PATH = os.path.join(DATA_DIR, "agent_config.json")

# Danh sách các trường bí mật phải mã hóa bằng Windows DPAPI khi lưu xuống đĩa
SECRET_FIELDS = ("refresh_token", "access_token")
_config_lock = threading.Lock()
# Khóa bảo vệ quá trình tạo thư mục DATA_DIR/IPC_DIR một lần duy nhất
_dir_lock = threading.Lock()
# Tập các cặp (DATA_DIR, IPC_DIR) đã được đảm bảo tồn tại trong phiên chạy
_ensured_dirs: set[tuple[str, str]] = set()

# Cấu hình mặc định ban đầu khi thiết bị chưa từng chạy hoặc chưa enroll
DEFAULT_CONFIG = {
    "server_host": "127.0.0.1",
    "server_port": 8443,
    "heartbeat_interval_sec": 20,
    "device_id": None,
    "child_id": None,
    "enrolled": False,
    "policy_public_key_pem": None,
    "pinned_cert_sha256": None,
}


def get_config_path() -> str:
    """Trả về đường dẫn tệp cấu hình agent_config.json trong DATA_DIR hiện tại.

    Ví dụ Output: "C:/ProgramData/OpenGuardKids/data/agent_config.json"
    """
    return os.path.join(DATA_DIR, "agent_config.json")


def ensure_app_data_dir() -> None:
    """Đảm bảo cả hai thư mục DATA_DIR và IPC_DIR tồn tại (chỉ tạo 1 lần mỗi cặp đường dẫn).

    Ví dụ Output: None
    """
    pair = (DATA_DIR, IPC_DIR)
    if pair in _ensured_dirs and os.path.isdir(DATA_DIR) and os.path.isdir(IPC_DIR):
        return
    with _dir_lock:
        if pair in _ensured_dirs and os.path.isdir(DATA_DIR) and os.path.isdir(IPC_DIR):
            return
        os.makedirs(DATA_DIR, exist_ok=True)
        os.makedirs(IPC_DIR, exist_ok=True)
        _ensured_dirs.add(pair)


def load_config() -> dict:
    """Đọc cấu hình Agent từ JSON (tạo mới mặc định nếu chưa có) và giải mã secret DPAPI.

    Ví dụ Output: {"server_host": "127.0.0.1", "server_port": 8443, "enrolled": False, ...}
    """
    with _config_lock:
        ensure_app_data_dir()
        cfg_path = get_config_path()
        if not os.path.exists(cfg_path):
            cfg = dict(DEFAULT_CONFIG)
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)
            return cfg
        with open(cfg_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        # Phần giải mã DPAPI được gắn vào từ OGK-038 (E4)
        for field in SECRET_FIELDS:
            enc_key = f"{field}_enc"
            if raw.get(enc_key):
                try:
                    from agent.core.secure_storage import unprotect_secret

                    raw[field] = unprotect_secret(raw[enc_key])
                except Exception:
                    raw[field] = None
        return raw


def save_config(config: dict):
    """Lưu cấu hình Agent xuống JSON, tự động mã hóa các trường bí mật bằng Windows DPAPI.

    Ví dụ Input: config={"server_host": "10.0.0.1", "access_token": "jwt...", "enrolled": True}
    Ví dụ Output: None (ghi file an toàn dưới _config_lock)
    """
    with _config_lock:
        ensure_app_data_dir()
        cfg_path = get_config_path()
        to_write = dict(config)
        for field in SECRET_FIELDS:
            if to_write.get(field):
                try:
                    from agent.core.secure_storage import protect_secret

                    to_write[f"{field}_enc"] = protect_secret(to_write[field], f"OGK {field}")
                    to_write.pop(field, None)
                except ImportError:
                    pass  # trước khi cài đặt OGK-038 hoặc khi test non-Windows
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(to_write, f, indent=2)
