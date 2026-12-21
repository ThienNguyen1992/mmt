"""Tiện ích bảo mật: băm mật khẩu Argon2, sinh/giải mã JWT, token phiên và chữ ký Policy."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from passlib.context import CryptContext

from app.config import settings
from app.core.crypto import ensure_ed25519_keypair, sign_ed25519, verify_ed25519
from app.shared_utils.policy_envelope import build_policy_envelope

# Ngữ cảnh băm mật khẩu dùng thuật toán Argon2 cho tài khoản phụ huynh
pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")


def hash_password(plain_password: str) -> str:
    """Băm mật khẩu văn bản thuần bằng Argon2 trước khi lưu vào cơ sở dữ liệu.

    Ví dụ Input: plain_password="MatKhauAnToan123!"
    Ví dụ Output: "$argon2id$v=19$m=65536,t=3,p=4$..."
    """
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Đối chiếu mật khẩu người dùng nhập với chuỗi băm Argon2 đã lưu.

    Ví dụ Input: plain_password="MatKhauAnToan123!", password_hash="$argon2id$..."
    Ví dụ Output: True
    """
    return pwd_context.verify(plain_password, password_hash)


# Done
def generate_session_token() -> str:
    """Sinh chuỗi session token ngẫu nhiên an toàn 48 bytes (URL-safe).

    Ví dụ Input: Không có tham số
    Ví dụ Output: "n8K2pQ7x...64_chars..."
    """
    return secrets.token_urlsafe(48)


def generate_enrollment_code(length: int = 8) -> str:
    """Sinh mã ghép nối thiết bị ngẫu nhiên, bỏ các ký tự dễ nhầm (0/O, 1/I).

    Ví dụ Input: length=8
    Ví dụ Output: "K7M9P2XQ"
    """
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # bỏ 0/O, 1/I tránh nhầm
    return "".join(secrets.choice(alphabet) for _ in range(length))


def generate_device_access_token(device_id: str) -> str:
    """Tạo JWT Access Token (HS256) ngắn hạn gắn định danh thiết bị Agent.

    Ví dụ Input: device_id="dev-1234"
    Ví dụ Output: "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
    """
    now = datetime.now(timezone.utc)
    payload = {
        "sub": device_id,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict:
    """Giải mã và xác thực chữ ký HS256 của Access Token JWT.

    Ví dụ Input: token="eyJhbGciOiJIUzI1NiIs..."
    Ví dụ Output: {"sub": "dev-1234", "type": "access", "iat": 1733900000, "exp": 1733900900}
    """
    return jwt.decode(token, settings.secret_key, algorithms=["HS256"])


def generate_refresh_token_raw() -> str:
    """Sinh chuỗi Refresh Token gốc ngẫu nhiên 64 bytes (URL-safe) cho thiết bị.

    Ví dụ Input: Không có tham số
    Ví dụ Output: "xQ9r...86_chars..."
    """
    return secrets.token_urlsafe(64)


def hash_refresh_token(raw_token: str) -> str:
    """Băm Refresh Token bằng SHA-256 trước khi lưu xuống bảng refresh_tokens.

    Ví dụ Input: raw_token="xQ9r..."
    Ví dụ Output: "4f8c...64_hex_chars..."
    """
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def get_policy_keys() -> tuple[bytes, bytes]:
    """Lấy cặp khóa Ed25519 (private PEM, public PEM) dùng để ký chính sách.

    Ví dụ Input: Không có tham số (đọc đường dẫn khóa từ settings)
    Ví dụ Output: (b"-----BEGIN PRIVATE KEY-----...", b"-----BEGIN PUBLIC KEY-----...")
    """
    return ensure_ed25519_keypair(
        settings.policy_signing_private_key_pem_path,
        settings.policy_signing_public_key_pem_path,
    )


def sign_policy(content_json: str) -> str:
    """Ký policy bằng Ed25519 Private Key (Agent chỉ giữ Public Key, không thể tự giả mạo).

    Ví dụ Input: content_json='{"quota_weekday_min":90}'
    Ví dụ Output: "mB7z...base64_sig..."
    """
    priv_pem, _ = get_policy_keys()
    return sign_ed25519(content_json.encode("utf-8"), priv_pem)


def verify_policy_signature(content_json: str, signature_b64: str) -> bool:
    """Kiểm tra tính toàn vẹn của JSON policy bằng Public Key Ed25519.

    Ví dụ Input: content_json='{"quota_weekday_min":90}', signature_b64="mB7z..."
    Ví dụ Output: True
    """
    _, pub_pem = get_policy_keys()
    return verify_ed25519(content_json.encode("utf-8"), signature_b64, pub_pem)


def sign_policy_bound(device_id: str, version: int, content_json: str) -> str:
    """Ký "phong bì" (device_id + version + content) để Agent chống phát lại chính sách cũ.

    Chữ ký này được tính lúc phản hồi (không lưu DB) từ bản ghi Policy đã lưu, nên chính sách
    cũ vẫn dùng được mà không cần đổi cấu trúc bảng.

    Ví dụ Input: device_id="dev-1", version=3, content_json='{"quota_weekday_min":90}'
    Ví dụ Output: "mB7z...base64_sig..."
    """
    priv_pem, _ = get_policy_keys()
    message = build_policy_envelope(device_id, version, content_json)
    return sign_ed25519(message.encode("utf-8"), priv_pem)


def verify_policy_bound_signature(
    device_id: str, version: int, content_json: str, signature_b64: str
) -> bool:
    """Kiểm tra chữ ký phong bì của một chính sách (dùng trong test và công cụ chẩn đoán).

    Ví dụ Input: device_id="dev-1", version=3, content_json='{"quota_weekday_min":90}', ...
    Ví dụ Output: True
    """
    _, pub_pem = get_policy_keys()
    message = build_policy_envelope(device_id, version, content_json)
    return verify_ed25519(message.encode("utf-8"), signature_b64, pub_pem)


def generate_totp_challenge_token(parent_id: str, ttl_minutes: int = 5) -> str:
    """Sinh JWT ngắn hạn (5 phút) cho bước xác thực OTP sau khi đã đúng mật khẩu."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": parent_id,
        "type": "totp_challenge",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_totp_challenge_token(token: str) -> str:
    """Giải mã và xác thực token thử thách TOTP, trả về parent_id."""
    payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    if payload.get("type") != "totp_challenge" or not payload.get("sub"):
        raise jwt.InvalidTokenError("Token thử thách TOTP không hợp lệ")
    return str(payload["sub"])


def generate_backup_codes(count: int = 8) -> list[str]:
    """Sinh danh sách mã khôi phục TOTP 8 ký tự dùng một lần."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return ["".join(secrets.choice(alphabet) for _ in range(8)) for _ in range(count)]


def hash_backup_code(code: str) -> str:
    """Băm SHA-256 mã khôi phục TOTP (chuẩn hóa chữ hoa, bỏ khoảng trắng/gạch nối)."""
    normalized = code.strip().replace("-", "").replace(" ", "").upper()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
