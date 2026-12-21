import base64
import json

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from agent.core import config as agent_config
from agent.core import local_store
from agent.core.policy_enforcer import PolicyEnforcer, canonical_json
from agent.shared_utils.policy_envelope import build_policy_envelope


def _generate_ed25519_pair() -> tuple[Ed25519PrivateKey, str]:
    priv = Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return priv, pub_pem.decode("ascii")


def _sign_content(
    content: dict, priv: Ed25519PrivateKey, device_id: str = "dev-028", version: int = 1
) -> str:
    """Ký phong bì (device_id + version + content) giống server."""
    sig = priv.sign(build_policy_envelope(device_id, version, content).encode("utf-8"))
    return base64.b64encode(sig).decode("ascii")


def test_policy_enforcer_verifies_caches_and_reloads(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))

    priv, pub_pem = _generate_ed25519_pair()
    enforcer = PolicyEnforcer("dev-028", public_key_pem=pub_pem)
    assert enforcer.get_current_version() == 0

    content_v1 = {"quota_weekday_min": 60, "quota_weekend_min": 120}
    sig_v1 = _sign_content(content_v1, priv, "dev-028", 1)

    assert enforcer.apply_new_policy(1, content_v1, sig_v1, policy_id="pol-1") is True
    assert enforcer.get_current_version() == 1
    assert enforcer.get_current_policy_id() == "pol-1"
    assert enforcer.get_content()["quota_weekday_min"] == 60

    # Reload from SQLite cache in a fresh PolicyEnforcer instance
    reloaded = PolicyEnforcer("dev-028", public_key_pem=pub_pem)
    assert reloaded.get_current_version() == 1
    assert reloaded.get_content()["quota_weekday_min"] == 60


def test_policy_enforcer_rejects_forged_update_and_tampered_sqlite_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))

    priv, pub_pem = _generate_ed25519_pair()
    rogue_priv, _ = _generate_ed25519_pair()
    enforcer = PolicyEnforcer("dev-028", public_key_pem=pub_pem)

    valid_content = {"quota_weekday_min": 60, "quota_weekend_min": 120}
    valid_sig = _sign_content(valid_content, priv, "dev-028", 1)
    assert enforcer.apply_new_policy(1, valid_content, valid_sig, policy_id="pol-1") is True

    # 1) Forged signature from wrong key -> rejected, keeps v1
    forged_content = {"quota_weekday_min": 999, "quota_weekend_min": 999}
    rogue_sig = _sign_content(forged_content, rogue_priv, "dev-028", 2)
    assert enforcer.apply_new_policy(2, forged_content, rogue_sig, policy_id="pol-2") is False
    assert enforcer.get_current_version() == 1
    assert enforcer.get_content()["quota_weekday_min"] == 60

    # 2) Valid signature paired with tampered payload -> rejected, keeps v1
    assert enforcer.apply_new_policy(2, forged_content, valid_sig, policy_id="pol-2") is False
    assert enforcer.get_current_version() == 1

    # 3) Direct manual edit of SQLite policy_cache -> rejected on reload
    with local_store.get_connection() as conn:
        conn.execute(
            "UPDATE policy_cache SET content_json=? WHERE device_id=?",
            (json.dumps(forged_content), "dev-028"),
        )
        conn.commit()

    tampered_loader = PolicyEnforcer("dev-028", public_key_pem=pub_pem)
    assert tampered_loader.get_current_version() == 0
    assert tampered_loader.get_content() is None


def _enforcer(tmp_path, monkeypatch, device_id="dev-028"):
    monkeypatch.setattr(agent_config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(agent_config, "IPC_DIR", str(tmp_path / "ipc"))
    priv, pub_pem = _generate_ed25519_pair()
    return priv, pub_pem, PolicyEnforcer(device_id, public_key_pem=pub_pem)


def test_policy_enforcer_rejects_replay_of_older_signed_policy(tmp_path, monkeypatch):
    """Lỗi 2: chính sách cũ (chữ ký vẫn hợp lệ) không được áp dụng lại sau bản mới hơn."""
    priv, _, enforcer = _enforcer(tmp_path, monkeypatch)
    v1 = {"quota_weekday_min": 240}
    v2 = {"quota_weekday_min": 30}
    assert enforcer.apply_new_policy(1, v1, _sign_content(v1, priv, version=1), "pol-1")
    assert enforcer.apply_new_policy(2, v2, _sign_content(v2, priv, version=2), "pol-2")

    # Kẻ chen giữa gửi lại bản v1 thật (chữ ký đúng) -> phải bị từ chối, giữ nguyên v2
    assert not enforcer.apply_new_policy(1, v1, _sign_content(v1, priv, version=1), "pol-1")
    assert enforcer.get_current_version() == 2
    assert enforcer.get_content()["quota_weekday_min"] == 30

    # Đồng bộ lại đúng bản đang dùng (cùng phiên bản) vẫn được chấp nhận
    assert enforcer.apply_new_policy(2, v2, _sign_content(v2, priv, version=2), "pol-2")


def test_policy_enforcer_rejects_inflated_version_on_old_content(tmp_path, monkeypatch):
    """Khai gian số phiên bản cao hơn cho nội dung cũ -> chữ ký không khớp nên bị từ chối."""
    priv, _, enforcer = _enforcer(tmp_path, monkeypatch)
    v1 = {"quota_weekday_min": 240}
    sig_v1 = _sign_content(v1, priv, version=1)
    assert enforcer.apply_new_policy(1, v1, sig_v1, "pol-1")
    assert not enforcer.apply_new_policy(99, v1, sig_v1, "pol-99")
    assert enforcer.get_current_version() == 1


def test_policy_enforcer_rejects_policy_signed_for_another_device(tmp_path, monkeypatch):
    """Chính sách ký cho máy khác không được dùng trên máy này."""
    priv, _, enforcer = _enforcer(tmp_path, monkeypatch, device_id="dev-A")
    content = {"quota_weekday_min": 600}
    sig_for_b = _sign_content(content, priv, device_id="dev-B", version=1)
    assert not enforcer.apply_new_policy(1, content, sig_for_b, "pol-1")
    assert enforcer.get_current_version() == 0


def test_policy_enforcer_rejects_old_content_only_signature_from_network(tmp_path, monkeypatch):
    """Chữ ký kiểu cũ (chỉ phủ content) không còn được nhận qua đường mạng."""
    priv, _, enforcer = _enforcer(tmp_path, monkeypatch)
    content = {"quota_weekday_min": 60}
    legacy_sig = base64.b64encode(priv.sign(canonical_json(content).encode("utf-8"))).decode(
        "ascii"
    )
    assert not enforcer.apply_new_policy(1, content, legacy_sig, "pol-1")


def test_policy_enforcer_loads_legacy_cache_and_floor_resets_after_clear(tmp_path, monkeypatch):
    """Cache do bản cũ ghi vẫn nạp được; ghép đôi lại (clear_policy_cache) đặt lại mốc phiên bản."""
    priv, pub_pem, _ = _enforcer(tmp_path, monkeypatch)
    content = {"quota_weekday_min": 60}
    legacy_sig = base64.b64encode(priv.sign(canonical_json(content).encode("utf-8"))).decode(
        "ascii"
    )
    with local_store.get_connection() as conn:
        conn.execute(
            "INSERT INTO policy_cache (device_id, policy_id, version, content_json, signature,"
            " cached_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("dev-028", "pol-5", 5, canonical_json(content), legacy_sig, "2026-12-01T00:00:00Z"),
        )
        conn.commit()
    loaded = PolicyEnforcer("dev-028", public_key_pem=pub_pem)
    assert loaded.get_current_version() == 5

    local_store.clear_policy_cache()
    fresh = PolicyEnforcer("dev-028", public_key_pem=pub_pem)
    assert fresh.get_current_version() == 0
    assert fresh.apply_new_policy(1, content, _sign_content(content, priv, version=1), "pol-1")
