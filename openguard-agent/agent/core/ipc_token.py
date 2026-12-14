"""Quản lý sinh, đọc và xác thực hằng thời gian đối với token IPC giữa Service và Tray UI."""

import hmac
import os
import secrets

from agent.core import config as agent_config


def get_ipc_token_path() -> str:
    """Trả về đường dẫn tới tệp lưu token IPC trong thư mục IPC_DIR.

    Ví dụ Output: "C:/ProgramData/OpenGuardKids/ipc/ipc_token.txt"
    """
    return os.path.join(agent_config.IPC_DIR, "ipc_token.txt")


def rotate_ipc_token() -> str:
    """Sinh mới IPC token ngẫu nhiên mỗi lần Service khởi động và ghi ra `ipc_token.txt`.

    Ví dụ Output: "dGhpcy1pcy1hLXJhbmRvbS10b2tlbg..."
    """
    agent_config.ensure_app_data_dir()
    token = secrets.token_urlsafe(32)
    with open(get_ipc_token_path(), "w", encoding="utf-8") as f:
        f.write(token)
    return token


def read_ipc_token() -> str:
    """Đọc IPC token hiện tại từ tệp `ipc_token.txt` (trả chuỗi rỗng nếu chưa tồn tại).

    Ví dụ Output: "dGhpcy1pcy1hLXJhbmRvbS10b2tlbg..."
    """
    path = get_ipc_token_path()
    if not os.path.exists(path):
        return ""
    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()


def verify_ipc_token(candidate: str | None) -> bool:
    """So sánh `X-IPC-Token` bằng `hmac.compare_digest` để chống timing attack.

    Ví dụ Input: candidate="dGhpcy1pcy1hLXJhbmRvbS10b2tlbg..."
    Ví dụ Output: True (khớp token) hoặc False
    """
    if not candidate:
        return False
    expected = read_ipc_token()
    if not expected:
        return False
    return hmac.compare_digest(candidate, expected)
