"""Tests for TLS 1.2+ handshake inspector and SHA-256 cert fingerprint verification (OGK-096)."""

from __future__ import annotations

import socket
import ssl
import subprocess
import threading
from pathlib import Path

import pytest

from scripts.tls_inspect import compute_sha256_fingerprint, inspect_tls

REPO_ROOT = Path(__file__).resolve().parents[3]
SERVER_PYTHON = REPO_ROOT / "openguard-server" / ".venv" / "Scripts" / "python.exe"


def _generate_self_signed_cert(out_dir: Path) -> tuple[Path, Path]:
    cert_path = out_dir / "test_server.crt"
    key_path = out_dir / "test_server.key"
    gen_script = """
import datetime, ipaddress
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
now = datetime.datetime.now(datetime.timezone.utc)
cert = (
    x509.CertificateBuilder()
    .subject_name(subject)
    .issuer_name(issuer)
    .public_key(key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(now - datetime.timedelta(minutes=5))
    .not_valid_after(now + datetime.timedelta(days=1))
    .add_extension(
        x509.SubjectAlternativeName([
            x509.DNSName("localhost"),
            x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
        ]),
        critical=False,
    )
    .sign(key, hashes.SHA256())
)
Path(%r).write_bytes(cert.public_bytes(serialization.Encoding.PEM))
Path(%r).write_bytes(
    key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    )
)
""" % (
        str(cert_path),
        str(key_path),
    )
    subprocess.run([str(SERVER_PYTHON), "-c", gen_script], check=True)
    return cert_path, key_path


def _start_tls_server(
    cert_path: Path,
    key_path: Path,
    max_version: ssl.TLSVersion | None = None,
) -> tuple[socket.socket, int, threading.Thread]:
    srv_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    if max_version is not None:
        srv_ctx.minimum_version = ssl.TLSVersion.TLSv1
        srv_ctx.maximum_version = max_version
    srv_ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))

    raw_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    raw_sock.bind(("127.0.0.1", 0))
    raw_sock.listen(2)
    port = raw_sock.getsockname()[1]

    def _accept_one() -> None:
        try:
            conn, _ = raw_sock.accept()
            with conn:
                try:
                    with srv_ctx.wrap_socket(conn, server_side=True) as tls_conn:
                        tls_conn.recv(1024)
                except ssl.SSLError:
                    pass
        except OSError:
            pass

    thread = threading.Thread(target=_accept_one, daemon=True)
    thread.start()
    return raw_sock, port, thread


def test_inspect_tls_verifies_tls12_plus_and_sha256_fingerprint(tmp_path: Path):
    cert_path, key_path = _generate_self_signed_cert(tmp_path)
    expected_der = ssl.PEM_cert_to_DER_cert(cert_path.read_text(encoding="utf-8"))
    expected_fp = compute_sha256_fingerprint(expected_der)

    raw_sock, port, thread = _start_tls_server(cert_path, key_path)
    try:
        info = inspect_tls("127.0.0.1", port, ca_cert_path=str(cert_path))
    finally:
        raw_sock.close()
        thread.join(timeout=2)

    assert info["tls_version"] in ("TLSv1.2", "TLSv1.3")
    assert info["cipher_bits"] >= 128
    assert info["cert_sha256"] == expected_fp
    assert info["peer_certificate_subject"]["commonName"] == "localhost"
    assert len(info["handshake_steps"]) == 4


def test_inspect_tls_rejects_tls11_downgrade(tmp_path: Path):
    cert_path, key_path = _generate_self_signed_cert(tmp_path)
    # Note: modern OpenSSL may disable TLS 1.1 completely on server or client side;
    # either configuration causes TLS 1.2 client handshake to fail with SSLError/ValueError.
    try:
        raw_sock, port, thread = _start_tls_server(
            cert_path,
            key_path,
            max_version=ssl.TLSVersion.TLSv1_1,
        )
    except ValueError:
        pytest.skip("OpenSSL policy disables TLSv1.1 at context creation")
        return

    try:
        with pytest.raises((ssl.SSLError, OSError)):
            inspect_tls("127.0.0.1", port, ca_cert_path=str(cert_path), timeout_sec=2.0)
    finally:
        raw_sock.close()
        thread.join(timeout=2)
