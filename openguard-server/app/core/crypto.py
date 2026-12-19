"""Hàm mật mã học: mã hóa AES-256-GCM, băm bí mật thiết bị và ký/xác minh Ed25519."""

import base64
import hashlib
import os
from functools import lru_cache

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import settings


@lru_cache(maxsize=8)
def _derive_aes_key(aes_gcm_key_b64: str, secret_key: str) -> bytes:
    """Dẫn xuất và cache khóa AES-256 theo cặp cấu hình hiện tại."""
    if aes_gcm_key_b64:
        key = base64.b64decode(aes_gcm_key_b64)
        if len(key) != 32:
            raise ValueError("AES_GCM_KEY_B64 phải đúng 32 bytes (256-bit)")
        return key
    # Fallback dev/test chỉ khi chưa cấu hình key riêng: dẫn xuất từ secret_key
    return hashlib.sha256(secret_key.encode("utf-8")).digest()


@lru_cache(maxsize=8)
def _get_aes_gcm(key: bytes) -> AESGCM:
    """Cache thể hiện AESGCM theo khóa AES-256 để tránh cấp phát lặp lại."""
    return AESGCM(key)


def _get_aes_key() -> bytes:
    """Lấy khóa AES-256 (32 bytes) từ cấu hình hoặc dẫn xuất SHA-256 trong môi trường dev.

    Ví dụ Input: Không có tham số (đọc settings.aes_gcm_key_b64)
    Ví dụ Output: b'\\x9f...32 bytes...'
    """
    return _derive_aes_key(settings.aes_gcm_key_b64, settings.secret_key)


def encrypt_aes_gcm(plaintext: str) -> str:
    """Mã hóa chuỗi nhạy cảm bằng AES-256-GCM; trả về base64(nonce_12B + ciphertext_tag).

    Ví dụ Input: plaintext="Nguyễn Văn An"
    Ví dụ Output: "vX9m...base64..."
    """
    aes = _get_aes_gcm(_get_aes_key())
    nonce = os.urandom(12)
    ct = aes.encrypt(nonce, plaintext.encode("utf-8"), None)
    return base64.b64encode(nonce + ct).decode("ascii")


def decrypt_aes_gcm(token_b64: str) -> str:
    """Giải mã token base64(nonce_12B + ciphertext_tag) về chuỗi văn bản gốc.

    Ví dụ Input: token_b64="vX9m...base64..."
    Ví dụ Output: "Nguyễn Văn An"
    """
    aes = _get_aes_gcm(_get_aes_key())
    raw = base64.b64decode(token_b64.encode("ascii"))
    nonce, ct = raw[:12], raw[12:]
    return aes.decrypt(nonce, ct, None).decode("utf-8")


def hash_device_secret(raw_secret: str) -> str:
    """Băm chuỗi bí mật của thiết bị bằng SHA-256 ở dạng hex 64 ký tự.

    Ví dụ Input: raw_secret="fp-win11-abc123"
    Ví dụ Output: "9a3b...64_hex_chars..."
    """
    return hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()


@lru_cache(maxsize=8)
def _read_keypair_cached(
    priv_path: str, pub_path: str, priv_mtime_ns: int, pub_mtime_ns: int
) -> tuple[bytes, bytes]:
    """Đọc và cache cặp khóa PEM theo đường dẫn và mtime để tránh đọc đĩa lặp lại."""
    with open(priv_path, "rb") as f_priv, open(pub_path, "rb") as f_pub:
        return f_priv.read(), f_pub.read()


@lru_cache(maxsize=16)
def _load_private_key(priv_pem: bytes) -> Ed25519PrivateKey:
    """Giải mã và cache khóa riêng Ed25519 theo nội dung PEM."""
    priv = serialization.load_pem_private_key(priv_pem, password=None)
    if not isinstance(priv, Ed25519PrivateKey):
        raise TypeError("Private key không phải Ed25519")
    return priv


@lru_cache(maxsize=16)
def _load_public_key(pub_pem: bytes) -> Ed25519PublicKey | None:
    """Giải mã và cache khóa công khai Ed25519 theo nội dung PEM."""
    pub = serialization.load_pem_public_key(pub_pem)
    return pub if isinstance(pub, Ed25519PublicKey) else None


def ensure_ed25519_keypair(priv_path: str, pub_path: str) -> tuple[bytes, bytes]:
    """Đọc cặp khóa Ed25519 từ đĩa hoặc tự động sinh mới nếu chưa tồn tại.

    Ví dụ Input: priv_path="./certs/priv.pem", pub_path="./certs/pub.pem"
    Ví dụ Output: (b"-----BEGIN PRIVATE KEY-----...", b"-----BEGIN PUBLIC KEY-----...")
    """
    priv_file = settings.resolve_path(priv_path)
    pub_file = settings.resolve_path(pub_path)
    priv_file.parent.mkdir(parents=True, exist_ok=True)
    pub_file.parent.mkdir(parents=True, exist_ok=True)

    if priv_file.exists() and pub_file.exists():
        return _read_keypair_cached(
            str(priv_file),
            str(pub_file),
            priv_file.stat().st_mtime_ns,
            pub_file.stat().st_mtime_ns,
        )

    priv = Ed25519PrivateKey.generate()
    priv_pem = priv.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    priv_file.write_bytes(priv_pem)
    pub_file.write_bytes(pub_pem)
    return priv_pem, pub_pem


def sign_ed25519(message: bytes, priv_pem: bytes) -> str:
    """Ký dữ liệu nhị phân bằng khóa riêng Ed25519 và mã hóa chữ ký dạng Base64.

    Ví dụ Input: message=b'{"quota":90}', priv_pem=b"-----BEGIN PRIVATE KEY-----..."
    Ví dụ Output: "kP2x...base64_sig..."
    """
    priv = _load_private_key(priv_pem)
    sig = priv.sign(message)
    return base64.b64encode(sig).decode("ascii")


def verify_ed25519(message: bytes, signature_b64: str, pub_pem: bytes) -> bool:
    """Xác minh chữ ký số Ed25519 bằng khóa công khai PEM, trả về True nếu hợp lệ.

    Ví dụ Input: message=b'{"quota":90}', signature_b64="kP2x...", pub_pem=b"-----BEGIN..."
    Ví dụ Output: True
    """
    try:
        pub = _load_public_key(pub_pem)
        if pub is None:
            return False
        pub.verify(base64.b64decode(signature_b64.encode("ascii")), message)
        return True
    except Exception:
        return False
