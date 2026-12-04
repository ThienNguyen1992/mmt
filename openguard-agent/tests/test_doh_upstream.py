"""Tests for RFC 8484 DoH upstream client and UpstreamResolver integration (OGK-103)."""

import ssl
from unittest.mock import MagicMock, patch

from agent.core.dns_proxy.dns_packet import build_a_response, build_query, parse_full_message
from agent.core.dns_proxy.doh_upstream import DoHUpstreamClient
from agent.core.dns_proxy.upstream_resolver import UpstreamResolver


def test_doh_upstream_resolves_wire_dns_message_with_tls12_plus():
    query = build_query("khanacademy.org", txn_id=0x2233)
    wire_resp = build_a_response(parse_full_message(query), ["104.16.1.1"], ttl=120)

    mock_resp = MagicMock()
    mock_resp.status = 200
    mock_resp.read.return_value = wire_resp
    mock_resp.__enter__ = MagicMock(return_value=mock_resp)
    mock_resp.__exit__ = MagicMock(return_value=False)

    client = DoHUpstreamClient()
    assert client._ctx.minimum_version == ssl.TLSVersion.TLSv1_2

    with patch(
        "agent.core.dns_proxy.doh_upstream.urllib.request.urlopen",
        return_value=mock_resp,
    ) as mock_open:
        got = client.resolve(query)

    assert got == wire_resp
    req_arg = mock_open.call_args.args[0]
    assert req_arg.get_header("Content-type") == "application/dns-message"
    assert req_arg.get_header("Accept") == "application/dns-message"


def test_upstream_resolver_uses_doh_client_and_preserves_transaction_id():
    query = build_query("wikipedia.org", txn_id=0xBEEF)
    upstream_resp = build_a_response(parse_full_message(query), ["198.35.26.96"], ttl=60)
    fake_doh = MagicMock()
    fake_doh.resolve.return_value = upstream_resp

    resolver = UpstreamResolver(servers=["127.0.0.1"], upstream_port=59997, doh_client=fake_doh)
    got = resolver.forward(query)
    assert got is not None
    parsed = parse_full_message(got)
    assert parsed.txn_id == 0xBEEF
    assert fake_doh.resolve.call_count == 1


def test_doh_upstream_returns_none_on_network_error():
    client = DoHUpstreamClient(timeout=0.5)
    with patch(
        "agent.core.dns_proxy.doh_upstream.urllib.request.urlopen",
        side_effect=OSError("network blocked"),
    ):
        assert client.resolve(build_query("example.com")) is None
