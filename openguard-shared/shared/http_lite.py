"""Lightweight HTTP/1.1 & WebSocket upgrade handshake parser/builder (OGK-097)."""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class HTTPParseError(ValueError):
    """Raised on malformed HTTP/1.1 messages."""


@dataclass(frozen=True)
class HTTPRequest:
    method: str
    path: str
    version: str
    headers: dict[str, str]
    body: bytes


@dataclass(frozen=True)
class HTTPResponse:
    version: str
    status_code: int
    reason: str
    headers: dict[str, str]
    body: bytes


def _normalize_headers(headers: dict[str, str] | None) -> dict[str, str]:
    if not headers:
        return {}
    return {str(k).strip().lower(): str(v).strip() for k, v in headers.items()}


def _parse_header_lines(lines: list[bytes]) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for raw_line in lines:
        line = raw_line.decode("latin-1")
        if ":" not in line:
            raise HTTPParseError(f"Malformed HTTP header line: {line!r}")
        name, value = line.split(":", 1)
        parsed[name.strip().lower()] = value.strip()
    return parsed


def _split_head_body(raw: bytes) -> tuple[list[bytes], bytes]:
    idx = raw.find(b"\r\n\r\n")
    if idx < 0:
        raise HTTPParseError("Missing CRLFCRLF header terminator")
    head = raw[:idx]
    body = raw[idx + 4 :]
    lines = head.split(b"\r\n")
    if not lines or not lines[0]:
        raise HTTPParseError("Empty HTTP start line")
    return lines, body


def build_http_request(
    method: str,
    path: str,
    headers: dict[str, str] | None = None,
    body: bytes = b"",
    version: str = "HTTP/1.1",
) -> bytes:
    """Serialize an HTTP/1.1 request to wire bytes."""
    norm = _normalize_headers(headers)
    if body and "content-length" not in norm:
        norm["content-length"] = str(len(body))
    lines = [f"{method.upper()} {path} {version}"]
    lines.extend(f"{k}: {v}" for k, v in norm.items())
    return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body


def build_http_response(
    status_code: int,
    reason: str = "OK",
    headers: dict[str, str] | None = None,
    body: bytes = b"",
    version: str = "HTTP/1.1",
) -> bytes:
    """Serialize an HTTP/1.1 response to wire bytes."""
    norm = _normalize_headers(headers)
    if "content-length" not in norm:
        norm["content-length"] = str(len(body))
    lines = [f"{version} {int(status_code)} {reason}"]
    lines.extend(f"{k}: {v}" for k, v in norm.items())
    return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body


def parse_http_request(raw: bytes) -> HTTPRequest:
    """Parse raw HTTP/1.1 wire bytes into HTTPRequest with lowercase header keys."""
    lines, body = _split_head_body(raw)
    start_parts = lines[0].decode("latin-1").split(" ")
    if len(start_parts) != 3:
        raise HTTPParseError(f"Invalid HTTP request line: {lines[0]!r}")
    method, path, version = start_parts
    headers = _parse_header_lines(lines[1:])
    return HTTPRequest(
        method=method.upper(),
        path=path,
        version=version,
        headers=headers,
        body=body,
    )


def parse_http_response(raw: bytes) -> HTTPResponse:
    """Parse raw HTTP/1.1 response bytes into HTTPResponse with lowercase header keys."""
    lines, body = _split_head_body(raw)
    start_parts = lines[0].decode("latin-1").split(" ", 2)
    if len(start_parts) < 2:
        raise HTTPParseError(f"Invalid HTTP status line: {lines[0]!r}")
    version = start_parts[0]
    try:
        status_code = int(start_parts[1])
    except ValueError as exc:
        raise HTTPParseError(f"Invalid HTTP status code: {start_parts[1]!r}") from exc
    reason = start_parts[2] if len(start_parts) == 3 else ""
    headers = _parse_header_lines(lines[1:])
    return HTTPResponse(
        version=version,
        status_code=status_code,
        reason=reason,
        headers=headers,
        body=body,
    )


def compute_ws_accept_key(sec_websocket_key: str) -> str:
    """Compute RFC 6455 Sec-WebSocket-Accept header value."""
    digest = hashlib.sha1((sec_websocket_key.strip() + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def build_ws_upgrade_request(
    host: str,
    path: str,
    sec_websocket_key: str,
    extra_headers: dict[str, str] | None = None,
) -> bytes:
    """Build an HTTP/1.1 WebSocket Upgrade handshake request."""
    headers = {
        "host": host,
        "upgrade": "websocket",
        "connection": "Upgrade",
        "sec-websocket-key": sec_websocket_key,
        "sec-websocket-version": "13",
    }
    if extra_headers:
        headers.update(_normalize_headers(extra_headers))
    return build_http_request("GET", path, headers=headers)
