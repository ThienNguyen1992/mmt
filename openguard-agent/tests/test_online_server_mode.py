"""Agent nối Server online (Render): ghép đôi không ghim cert, DNS không chặn tên miền Server."""

from agent import main as agent_main
from agent.core import sync_client
from agent.core.cert_pinning import _public_ca_bundle, create_pinned_ssl_context
from agent.core.dns_proxy.dns_packet import build_query
from agent.core.dns_proxy.server import DNSProxyServer, _normalize_server_domain


def _run_enroll(monkeypatch, start_cfg, public_ca):
    store = {"cfg": dict(start_cfg)}
    calls = {}
    monkeypatch.setattr(agent_main, "load_config", lambda: dict(store["cfg"]))
    monkeypatch.setattr(agent_main, "save_config", lambda c: store.update(cfg=dict(c)))

    def fake_enroll(url, code, verify_cert_path=None, pinned_cert_path=None, device_name=None):
        calls.update(url=url, verify=verify_cert_path, pinned=pinned_cert_path)
        return {"device_id": "dev-1"}

    monkeypatch.setattr(sync_client, "enroll", fake_enroll)
    rc = agent_main.run_enroll_mode(
        code="AB12CD34",
        host="openguard-kid-server.onrender.com",
        port=443,
        ca_cert="./certs/ca.crt",
        pinned_cert="./certs/server.crt",
        device_name="VM",
        public_ca=public_ca,
    )
    return rc, store["cfg"], calls


def test_public_ca_enroll_drops_pinning_and_old_fingerprint(monkeypatch):
    rc, cfg, calls = _run_enroll(monkeypatch, {"pinned_cert_sha256": "ab" * 32}, public_ca=True)
    assert rc == 0
    assert calls == {
        "url": "https://openguard-kid-server.onrender.com:443",
        "verify": None,
        "pinned": None,
    }
    assert cfg["tls_mode"] == "public_ca"
    assert cfg["ca_cert_path"] == "" and cfg["pinned_cert_path"] == ""
    assert "pinned_cert_sha256" not in cfg
    # Phiên HTTPS sau đó không gắn adapter ghim fingerprint
    monkeypatch.setattr(sync_client, "load_config", lambda: cfg)
    session = sync_client._get_session(cfg["ca_cert_path"], cfg["pinned_cert_path"])
    assert type(session.get_adapter("https://x")).__name__ != "PinnedHTTPSAdapter"


def test_default_enroll_still_pins(monkeypatch):
    rc, cfg, calls = _run_enroll(monkeypatch, {}, public_ca=False)
    assert rc == 0
    assert cfg["tls_mode"] == "pinned"
    assert calls["verify"].endswith("ca.crt") and calls["pinned"].endswith("server.crt")


def test_public_ca_context_uses_bundled_ca_and_tls12():
    import ssl

    assert _public_ca_bundle()  # certifi đi kèm exe
    ctx = create_pinned_ssl_context(None)
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    assert ctx.minimum_version == ssl.TLSVersion.TLSv1_2


class _LockedBridge:
    def is_locked(self):
        return True

    def __getattr__(self, _name):
        return lambda *a, **k: None


def test_dns_never_blocks_agent_server_domain_even_when_locked(monkeypatch):
    srv = DNSProxyServer(
        policy_bridge=_LockedBridge(),
        category_map={},
        server_domain="openguard-kid-server.onrender.com",
    )
    forwarded = []
    monkeypatch.setattr(srv, "_forward_and_cache", lambda raw, q: forwarded.append(q.qname) or b"ok")
    assert srv.resolve(build_query("openguard-kid-server.onrender.com")) == b"ok"
    assert forwarded == ["openguard-kid-server.onrender.com"]
    # Tên miền khác vẫn bị chặn khi máy đang khóa
    assert srv.resolve(build_query("example.com")) != b"ok"


def test_server_domain_ignores_ip_addresses():
    assert _normalize_server_domain("192.168.1.10") is None
    assert _normalize_server_domain("") is None
    assert _normalize_server_domain("Host.Example.COM.") == "host.example.com"
