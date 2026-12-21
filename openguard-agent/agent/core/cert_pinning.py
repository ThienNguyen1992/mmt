"""Mô-đun ghim chứng chỉ TLS (Certificate Pinning) và ép chuẩn TLS 1.2+ cho HTTP client."""

import hashlib
import socket
import ssl

import requests
from requests.adapters import HTTPAdapter
from urllib3.poolmanager import PoolManager

from agent.core.logger import get_logger

logger = get_logger("cert_pinning")


# Các bước:
# 1. Băm dữ liệu chứng chỉ DER bằng SHA-256 và trả về chuỗi hex viết thường.
def compute_cert_fingerprint(cert_der: bytes) -> str:
    """Tính SHA-256 hex fingerprint (chữ thường) từ chứng chỉ định dạng DER.

    Ví dụ Input: cert_der=b"0\\x82..."
    Ví dụ Output: "a3f1...9c" (chuỗi hex 64 ký tự)
    """
    return hashlib.sha256(cert_der).hexdigest().lower()


# Các bước:
# 1. Mở và đọc toàn bộ nội dung văn bản của tệp chứng chỉ PEM.
# 2. Chuyển đổi chứng chỉ PEM sang định dạng nhị phân DER và tính SHA-256 fingerprint.
def load_expected_fingerprint(pem_path: str) -> str:
    """Đọc tệp chứng chỉ PEM và trích xuất SHA-256 fingerprint tương ứng.

    Ví dụ Input: pem_path="./certs/server.crt"
    Ví dụ Output: "a3f1...9c"
    """
    with open(pem_path, "r", encoding="utf-8") as f:
        pem_text = f.read()
    cert_der = ssl.PEM_cert_to_DER_cert(pem_text)
    return compute_cert_fingerprint(cert_der)


# Bộ CA công khai (Mozilla, gói certifi) dùng khi Server có chứng chỉ do CA công khai cấp
# (vd Render). Đi kèm exe nên không phụ thuộc kho chứng chỉ của Windows trên máy trẻ.
def _public_ca_bundle() -> str | None:
    """Trả về đường dẫn bộ CA certifi, hoặc None để dùng kho CA mặc định của hệ thống."""
    try:
        import certifi

        return certifi.where()
    except Exception:  # noqa: BLE001 - thiếu certifi thì dùng kho CA của hệ thống
        return None


# Các bước:
# 1. Tạo `SSLContext` mặc định kèm `cafile` nếu `ca_cert_path` được cung cấp.
# 2. Ép phiên bản TLS tối thiểu là `TLSv1_2` và trả về đối tượng `SSLContext`.
def create_pinned_ssl_context(ca_cert_path: str | None = None) -> ssl.SSLContext:
    """Tạo SSLContext ép buộc tối thiểu TLS 1.2+ và nạp CA tùy chọn.

    Ví dụ Input: ca_cert_path="./certs/ca.crt"
    Ví dụ Output: Đối tượng ssl.SSLContext đã đặt minimum_version=TLSv1_2
    """
    ctx = ssl.create_default_context(cafile=ca_cert_path or _public_ca_bundle())
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


# Các bước:
# 1. Tạo `SSLContext` TLS 1.2+ và mở kết nối TCP tới `(host, port)` rồi bọc socket bằng TLS.
# 2. Lấy chứng chỉ peer dạng DER và tính SHA-256 fingerprint thực tế.
# 3. So sánh với `expected_fingerprint`; ghi log cảnh báo MITM và trả `False` nếu lệch, ngược lại trả `True`.
def verify_server_certificate(
    host: str,
    port: int,
    expected_fingerprint: str,
    ca_cert_path: str | None = None,
) -> bool:
    """Kiểm tra trực tiếp fingerprint của server cert qua kết nối socket TLS 1.2+.

    Ví dụ Input: host="127.0.0.1", port=8443, expected_fingerprint="a3f1...9c"
    Ví dụ Output: True (khớp fingerprint) hoặc False (nghi ngờ MITM/không khớp)
    """
    ctx = create_pinned_ssl_context(ca_cert_path)
    with socket.create_connection((host, port), timeout=5.0) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as ssock:
            cert_der = ssock.getpeercert(binary_form=True)
            if not cert_der:
                return False
            live_fp = compute_cert_fingerprint(cert_der)
    if live_fp != expected_fingerprint.lower():
        logger.error(
            "CẢNH BÁO MITM: Fingerprint cert server (%s) != pinned (%s)",
            live_fp,
            expected_fingerprint,
        )
        return False
    return True


class PinnedHTTPSAdapter(HTTPAdapter):
    """HTTPAdapter ép TLS 1.2+ và ghim SHA-256 fingerprint trên mỗi kết nối."""

    # Các bước:
    # 1. Lưu `expected_fingerprint` dạng chữ thường và `ca_cert_path`.
    # 2. Gọi `super().__init__(**kwargs)` của `HTTPAdapter`.
    def __init__(self, expected_fingerprint: str, ca_cert_path: str | None = None, **kwargs):
        """Khởi tạo HTTPAdapter với SHA-256 fingerprint cần ghim và đường dẫn CA.

        Ví dụ Input: expected_fingerprint="a3f1...9c", ca_cert_path="./certs/ca.crt"
        Ví dụ Output: None
        """
        self.expected_fingerprint = expected_fingerprint.lower()
        self.ca_cert_path = ca_cert_path
        super().__init__(**kwargs)

    # Các bước:
    # 1. Tạo `SSLContext` ép TLS 1.2+ từ `self.ca_cert_path`.
    # 2. Khởi tạo `PoolManager` với `ssl_context` và `assert_fingerprint=self.expected_fingerprint`.
    def init_poolmanager(self, connections, maxsize, block=False, **pool_kwargs):
        """Khởi tạo urllib3 PoolManager kèm SSLContext TLS 1.2+ và assert_fingerprint.

        Ví dụ Input: connections=10, maxsize=10, block=False
        Ví dụ Output: None (gán self.poolmanager)
        """
        ctx = create_pinned_ssl_context(self.ca_cert_path)
        self.poolmanager = PoolManager(
            num_pools=connections,
            maxsize=maxsize,
            block=block,
            ssl_context=ctx,
            assert_fingerprint=self.expected_fingerprint,
            **pool_kwargs,
        )


# Các bước:
# 1. Tạo đối tượng `requests.Session` mới và gắn `session.verify = ca_cert_path` nếu có.
# 2. Xác định fingerprint từ `expected_fingerprint` hoặc đọc từ `pinned_cert_path`.
# 3. Nếu có fingerprint, mount `PinnedHTTPSAdapter` cho tiền tố `https://` và trả về `session`.
def build_pinned_session(
    pinned_cert_path: str | None = None,
    ca_cert_path: str | None = None,
    expected_fingerprint: str | None = None,
) -> requests.Session:
    """Tạo requests.Session có bật TLS 1.2+ và Certificate Pinning qua HTTPS.

    Ví dụ Input: pinned_cert_path="./certs/server.crt", ca_cert_path="./certs/ca.crt"
    Ví dụ Output: Đối tượng requests.Session đã mount PinnedHTTPSAdapter cho https://
    """
    session = requests.Session()
    if ca_cert_path:
        session.verify = ca_cert_path
    fp = expected_fingerprint
    if not fp and pinned_cert_path:
        fp = load_expected_fingerprint(pinned_cert_path)
    if fp:
        session.mount("https://", PinnedHTTPSAdapter(fp, ca_cert_path=ca_cert_path))
    return session
