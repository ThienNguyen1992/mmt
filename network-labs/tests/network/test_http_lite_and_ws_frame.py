"""Tests for HTTP/1.1 parser and RFC 6455 WebSocket frame codec (OGK-097)."""

import pytest
from shared.http_lite import (
    HTTPParseError,
    build_http_response,
    build_ws_upgrade_request,
    compute_ws_accept_key,
    parse_http_request,
    parse_http_response,
)
from shared.ws_frame import (
    OPCODE_BINARY,
    OPCODE_PING,
    OPCODE_TEXT,
    WSFrameError,
    decode_ws_frame,
    encode_ws_frame,
)


def test_http_request_and_response_lowercase_headers():
    raw_req = build_ws_upgrade_request(
        host="127.0.0.1:8443",
        path="/ws/commands",
        sec_websocket_key="dGhlIHNhbXBsZSBub25jZQ==",
        extra_headers={"Authorization": "Bearer abc"},
    )
    req = parse_http_request(raw_req)
    assert req.method == "GET"
    assert req.path == "/ws/commands"
    assert req.headers["sec-websocket-key"] == "dGhlIHNhbXBsZSBub25jZQ=="
    assert req.headers["authorization"] == "Bearer abc"
    assert compute_ws_accept_key(req.headers["sec-websocket-key"]) == (
        "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="
    )

    raw_resp = build_http_response(
        200,
        "OK",
        headers={"Content-Type": "application/json", "X-IPC-Token": "tok"},
        body=b'{"ok":true}',
    )
    resp = parse_http_response(raw_resp)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/json"
    assert resp.headers["x-ipc-token"] == "tok"
    assert resp.body == b'{"ok":true}'


def test_http_malformed_raises_http_parse_error():
    with pytest.raises(HTTPParseError):
        parse_http_request(b"GET / HTTP/1.1\r\nHost: localhost")


def test_ws_frame_short_medium_large_and_control_roundtrip():
    short_wire = encode_ws_frame('{"type":"lock_now"}', opcode=OPCODE_TEXT, mask=True)
    short = decode_ws_frame(short_wire)
    assert short.fin is True
    assert short.opcode == OPCODE_TEXT
    assert short.masked is True
    assert short.payload == b'{"type":"lock_now"}'

    medium_data = b"x" * 300
    med = decode_ws_frame(encode_ws_frame(medium_data, opcode=OPCODE_BINARY, mask=False))
    assert med.opcode == OPCODE_BINARY
    assert med.masked is False
    assert med.payload == medium_data

    large_data = b"y" * 70000
    large = decode_ws_frame(encode_ws_frame(large_data, opcode=OPCODE_BINARY, mask=True))
    assert large.payload == large_data

    ping = decode_ws_frame(encode_ws_frame(b"hi", opcode=OPCODE_PING, mask=False))
    assert ping.opcode == OPCODE_PING
    assert ping.payload == b"hi"


def test_ws_frame_truncated_raises_ws_frame_error_not_index_error():
    for bad in (
        b"",
        b"\x81",
        b"\x81\xfe\x01",  # 126 extended len truncated (1 byte instead of 2)
        b"\x81\xff\x00\x00\x00",  # 127 extended len truncated
        b"\x81\x85\x01\x02",  # masked truncated mask key
        b"\x81\x85\x01\x02\x03\x04hi",  # truncated payload (expected 5, got 2)
    ):
        with pytest.raises(WSFrameError):
            decode_ws_frame(bad)
