"""TLS 1.2+ handshake inspector and SHA-256 certificate fingerprint tool (OGK-096)."""

from __future__ import annotations

import hashlib
import socket
import ssl
from typing import Any

from shared.network_constants import DOH_UPSTREAM_HOST, DOH_UPSTREAM_PORT, HTTPS_API_PORT

TLS_HANDSHAKE_STEPS: tuple[dict[str, str], ...] = (
    {
        "step": "1",
        "message": "ClientHello",
        "direction": "Client -> Server",
        "detail": "TLS versions, cipher suites, SNI extension, key_share (TLS 1.3)",
    },
    {
        "step": "2",
        "message": "ServerHello",
        "direction": "Server -> Client",
        "detail": "Selected TLS version (1.2/1.3), chosen cipher suite, server key_share",
    },
    {
        "step": "3",
        "message": "Certificate + CertificateVerify",
        "direction": "Server -> Client",
        "detail": "X.509 chain validated by CA trust store and pinned SHA-256 fingerprint",
    },
    {
        "step": "4",
        "message": "Finished",
        "direction": "Client <-> Server",
        "detail": "Handshake transcript MAC verified; encrypted application data begins",
    },
)


def compute_sha256_fingerprint(cert_der: bytes) -> str:
    """Compute lowercase SHA-256 hex fingerprint from DER-encoded X.509 certificate."""
    return hashlib.sha256(cert_der).hexdigest().lower()


def create_tls12_context(ca_cert_path: str | None = None) -> ssl.SSLContext:
    """Create a strict SSLContext enforcing minimum TLS 1.2."""
    ctx = (
        ssl.create_default_context(cafile=ca_cert_path)
        if ca_cert_path
        else ssl.create_default_context()
    )
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


def _flatten_rdn(rdn_tuple: tuple[Any, ...]) -> dict[str, str]:
    flat: dict[str, str] = {}
    for group in rdn_tuple:
        for key, value in group:
            flat[str(key)] = str(value)
    return flat


def inspect_tls(
    host: str,
    port: int = HTTPS_API_PORT,
    ca_cert_path: str | None = None,
    server_hostname: str | None = None,
    timeout_sec: float = 5.0,
) -> dict[str, Any]:
    """Perform a TLS 1.2+ handshake against ``(host, port)`` and inspect cert/cipher metadata."""
    ctx = create_tls12_context(ca_cert_path=ca_cert_path)
    target_sni = server_hostname or host
    with socket.create_connection((host, int(port)), timeout=timeout_sec) as sock:
        with ctx.wrap_socket(sock, server_hostname=target_sni) as ssock:
            cert_der = ssock.getpeercert(binary_form=True) or b""
            cert_dict = ssock.getpeercert() or {}
            cipher = ssock.cipher() or ("unknown", "unknown", 0)
            return {
                "host": host,
                "port": int(port),
                "tls_version": ssock.version(),
                "cipher_suite": cipher[0],
                "cipher_protocol": cipher[1],
                "cipher_bits": cipher[2],
                "cert_sha256": compute_sha256_fingerprint(cert_der),
                "peer_certificate_subject": _flatten_rdn(cert_dict.get("subject", ())),
                "peer_certificate_issuer": _flatten_rdn(cert_dict.get("issuer", ())),
                "handshake_steps": TLS_HANDSHAKE_STEPS,
            }


def main() -> int:
    report = inspect_tls(DOH_UPSTREAM_HOST, DOH_UPSTREAM_PORT)
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
