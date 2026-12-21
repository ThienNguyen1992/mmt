"""Xác thực chữ ký Ed25519 và lưu đệm an toàn chính sách (policy_cache) tại Agent."""

import base64
import json
from datetime import datetime, timezone

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from agent.core.config import load_config
from agent.core.local_store import _write_lock, ensure_policy_history_table, get_connection
from agent.core.logger import get_logger
from agent.shared_utils.policy_envelope import build_policy_envelope

logger = get_logger("policy_enforcer")


# Các bước:
# 1. Tuần tự hóa `content` thành chuỗi JSON với khóa sắp xếp cố định (`sort_keys=True`), không khoảng trắng thừa và giữ nguyên UTF-8.
def canonical_json(content: dict) -> str:
    """Chuẩn hóa dictionary thành chuỗi JSON định dạng cố định để ký/xác thực chữ ký số.

    Ví dụ Input: content={"b": 2, "a": 1}
    Ví dụ Output: '{"a":1,"b":2}'
    """
    return json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


# Các bước:
# 1. Nạp khóa công khai PEM và kiểm tra đúng kiểu `Ed25519PublicKey`.
# 2. Giải mã Base64 chữ ký và xác thực đối chiếu với `content_json` mã hóa UTF-8.
# 3. Trả về `True` nếu hợp lệ, hoặc `False` nếu sai khóa/chữ ký/ngoại lệ.
def verify_policy_signature_pem(content_json: str, signature_b64: str, pub_pem_str: str) -> bool:
    """Xác thực chữ ký Ed25519 chỉ dùng Public Key (Agent không giữ Private Key).

    Ví dụ Input: content_json='{"quota_weekday_min":120}', signature_b64="...",
        pub_pem_str="-----BEGIN PUBLIC KEY-----..."
    Ví dụ Output: True (chữ ký hợp lệ) hoặc False
    """
    try:
        pub = serialization.load_pem_public_key(pub_pem_str.encode("ascii"))
        if not isinstance(pub, Ed25519PublicKey):
            return False
        pub.verify(base64.b64decode(signature_b64.encode("ascii")), content_json.encode("utf-8"))
        return True
    except Exception:
        return False


# Các bước:
# 1. Dựng lại phong bì (device_id CỦA AGENT + version + content) giống hệt phía server.
# 2. Xác thực chữ ký Ed25519 trên phong bì đó; nội dung hoặc phiên bản bị đổi/chuyển máy khác đều sai.
def verify_bound_policy_signature_pem(
    device_id: str, version: int, content: dict, signature_b64: str, pub_pem_str: str
) -> bool:
    """Xác thực chữ ký phủ cả device_id và version để chặn phát lại chính sách cũ/của máy khác.

    Ví dụ Input: device_id="dev-1", version=3, content={"quota_weekday_min": 90}, signature_b64="..."
    Ví dụ Output: True (đúng thiết bị, đúng phiên bản, đúng nội dung) hoặc False
    """
    try:
        message = build_policy_envelope(device_id, version, content)
    except (TypeError, ValueError):
        return False
    return verify_policy_signature_pem(message, signature_b64, pub_pem_str)


class PolicyEnforcer:
    """Quản lý nạp, xác thực Ed25519 và lưu trữ bộ nhớ đệm policy của thiết bị."""

    # Các bước:
    # 1. Lưu `device_id`, `_public_key_pem` và khởi tạo `current_policy = None`.
    # 2. Nếu có `device_id`, gọi `_load_from_cache()` để nạp policy đã lưu sẵn.
    def __init__(self, device_id: str | None, public_key_pem: str | None = None):
        """Khởi tạo PolicyEnforcer và nạp sẵn policy hợp lệ từ cache SQLite nếu có.

        Ví dụ Input: device_id="dev-1", public_key_pem="-----BEGIN PUBLIC KEY-----..."
        Ví dụ Output: None
        """
        self.device_id = device_id
        self._public_key_pem = public_key_pem
        self.current_policy: dict | None = None
        if self.device_id:
            self._load_from_cache()

    # Các bước:
    # 1. Trả về `self._public_key_pem` nếu đã truyền sẵn khi khởi tạo.
    # 2. Ngược lại đọc `policy_public_key_pem` từ cấu hình qua `load_config()`.
    def _get_pub_key(self) -> str | None:
        """Lấy chuỗi Public Key Ed25519 dạng PEM từ bộ nhớ hoặc từ `agent_config.json`.

        Ví dụ Output: "-----BEGIN PUBLIC KEY-----..." (hoặc None)
        """
        if self._public_key_pem:
            return self._public_key_pem
        return load_config().get("policy_public_key_pem")

    # Các bước:
    # 1. Truy vấn bản ghi policy của `self.device_id` từ bảng `policy_cache` trong SQLite.
    # 2. Lấy khóa công khai và xác thực chữ ký Ed25519; nếu thiếu khóa hoặc sai chữ ký thì ghi log nghiêm trọng và bỏ qua.
    # 3. Giải mã JSON nội dung và gán vào `self.current_policy`.
    def _load_from_cache(self) -> None:
        """Đọc policy từ bảng `policy_cache` và bỏ qua nếu phát hiện bị sửa đổi trái phép."""
        with get_connection() as conn:
            row = conn.execute(
                "SELECT version, content_json, signature, policy_id "
                "FROM policy_cache WHERE device_id=?",
                (self.device_id,),
            ).fetchone()
        if not row:
            return
        pub = self._get_pub_key()
        try:
            content = json.loads(row["content_json"])
        except ValueError:
            content = None
        # Cache do bản agent cũ ghi chỉ có chữ ký phủ content: vẫn chấp nhận để nâng cấp mượt
        # (tệp nằm trong DATA_DIR chỉ SYSTEM/Admin ghi); mọi policy tải từ mạng thì bắt buộc dùng
        # chữ ký ràng buộc thiết bị + phiên bản (xem apply_new_policy).
        trusted = (
            bool(pub)
            and isinstance(content, dict)
            and (
                verify_bound_policy_signature_pem(
                    self.device_id, row["version"], content, row["signature"], pub
                )
                or verify_policy_signature_pem(row["content_json"], row["signature"], pub)
            )
        )
        if not trusted:
            logger.critical("Policy trong cache local bị sửa đổi trái phép — bỏ qua cache!")
            return
        self.current_policy = {
            "policy_id": row["policy_id"],
            "version": row["version"],
            "content": content,
            "signature": row["signature"],
        }

    # Các bước:
    # 1. Lấy khóa công khai Ed25519; nếu thiếu thì ghi log lỗi và trả về `False`.
    # 2. Chuẩn hóa `content` bằng `canonical_json` và xác thực chữ ký; từ chối nếu chữ ký không hợp lệ.
    # 3. Ghi đè `policy_cache` và thêm vào `policy_history` (nếu nội dung thay đổi) trong khóa `_write_lock`.
    # 4. Cập nhật `self.current_policy`, ghi log thành công và trả về `True`.
    def apply_new_policy(
        self,
        version: int,
        content: dict,
        signature: str,
        policy_id: str = "",
    ) -> bool:
        """Xác thực chữ ký Ed25519 cho policy mới, lưu vào `policy_cache` và áp dụng ngay.

        `signature` là chữ ký PHONG BÌ (device_id + version + content), không phải chữ ký content.
        Từ chối chính sách có phiên bản thấp hơn bản đang áp dụng (chống phát lại bản cũ).

        Ví dụ Input: version=5, content={"quota_weekday_min": 90}, signature="base64...",
            policy_id="pol-5"
        Ví dụ Output: True (chữ ký hợp lệ và đã lưu) hoặc False (từ chối policy)
        """
        pub = self._get_pub_key()
        if not pub:
            logger.error("Chưa có policy_public_key_pem để xác thực policy")
            return False
        if not self.device_id:
            logger.error("TỪ CHỐI policy version=%s: agent chưa có device_id", version)
            return False

        # Kiểm tra chữ ký TRƯỚC khi so phiên bản: số phiên bản chỉ đáng tin khi đã được ký.
        if not verify_bound_policy_signature_pem(self.device_id, version, content, signature, pub):
            logger.error(
                "TỪ CHỐI policy version=%s: chữ ký Ed25519 không hợp lệ hoặc không gắn với "
                "thiết bị/phiên bản này!",
                version,
            )
            return False

        current_version = self.get_current_version()
        if version < current_version:
            logger.error(
                "TỪ CHỐI policy version=%s: thấp hơn bản đang áp dụng (version=%s) — nghi ngờ "
                "bị phát lại chính sách cũ. Nếu server vừa được khôi phục từ bản sao lưu cũ, hãy "
                "ghép đôi lại thiết bị.",
                version,
                current_version,
            )
            return False

        content_json = canonical_json(content)

        with _write_lock, get_connection() as conn:
            conn.execute(
                """
                INSERT INTO policy_cache (
                    device_id, policy_id, version, content_json, signature, cached_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(device_id) DO UPDATE SET
                    policy_id=excluded.policy_id,
                    version=excluded.version,
                    content_json=excluded.content_json,
                    signature=excluded.signature,
                    cached_at=excluded.cached_at
                """,
                (
                    self.device_id,
                    policy_id or str(version),
                    version,
                    content_json,
                    signature,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            ensure_policy_history_table(conn)
            latest = conn.execute(
                "SELECT content_json FROM policy_history WHERE device_id=? "
                "ORDER BY id DESC LIMIT 1",
                (self.device_id,),
            ).fetchone()
            if latest is None or latest["content_json"] != content_json:
                conn.execute(
                    """
                    INSERT INTO policy_history
                        (device_id, policy_id, version, content_json, signature, applied_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        self.device_id,
                        policy_id or str(version),
                        version,
                        content_json,
                        signature,
                        datetime.now(timezone.utc).isoformat(),
                    ),
                )
            conn.commit()

        self.current_policy = {
            "policy_id": policy_id or str(version),
            "version": version,
            "content": content,
            "signature": signature,
        }
        logger.info("Áp dụng policy mới thành công, version=%s", version)
        return True

    # Các bước:
    # 1. Trả về trường `version` của `self.current_policy`, hoặc `0` nếu chưa có policy.
    def get_current_version(self) -> int:
        """Trả về số phiên bản (version) của policy đang áp dụng (0 nếu chưa có).

        Ví dụ Output: 5
        """
        return self.current_policy["version"] if self.current_policy else 0

    # Các bước:
    # 1. Trả về `policy_id` từ `self.current_policy` (mặc định `"0"` nếu chưa có policy).
    def get_current_policy_id(self) -> str:
        """Trả về mã `policy_id` đang áp dụng (hoặc `"0"` nếu chưa có policy).

        Ví dụ Output: "pol-5"
        """
        return self.current_policy.get("policy_id", "0") if self.current_policy else "0"

    # Các bước:
    # 1. Trả về dictionary `content` của `self.current_policy`, hoặc `None` nếu chưa có.
    def get_content(self) -> dict | None:
        """Trả về dictionary nội dung của policy hiện tại hoặc None nếu chưa có.

        Ví dụ Output: {"quota_weekday_min": 90, "weekly_schedule": "..."}
        """
        return self.current_policy["content"] if self.current_policy else None
