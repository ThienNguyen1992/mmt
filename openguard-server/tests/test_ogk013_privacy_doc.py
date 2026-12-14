from pathlib import Path

from app.models.event import Event, EventType

PRIVACY_PATH = Path(__file__).resolve().parents[2] / "PRIVACY.md"


def test_privacy_doc_matches_all_event_columns_and_9_types():
    assert PRIVACY_PATH.exists(), "Thiếu file PRIVACY.md ở thư mục gốc openguard-kids/"
    text = PRIVACY_PATH.read_text(encoding="utf-8")

    # Mọi cột trong bảng Event phải được giải thích rõ mục đích trong PRIVACY.md
    for col in Event.__table__.columns:
        assert f"events.{col.name}" in text, f"PRIVACY.md thiếu mô tả cột events.{col.name}"

    assert str(len(EventType)) in text or "9 loại" in text


def test_privacy_doc_covers_sensitive_tables_retention_and_decree_13():
    text = PRIVACY_PATH.read_text(encoding="utf-8")

    for required_token in (
        "children.name_enc",
        "devices.fingerprint_enc",
        "audit_logs",
        "enrollment_codes",
        "90 ngày",
        "AES-256-GCM",
        "Ed25519",
        "Argon2id",
        "Nghị định 13/2023",
        "TUYỆT ĐỐI KHÔNG thu thập",
        "keylogger",
        "Xóa toàn bộ dữ liệu của con tôi",
    ):
        assert required_token in text, f"PRIVACY.md thiếu nội dung bắt buộc: {required_token}"


def test_privacy_doc_mentions_every_server_table():
    import app.models  # noqa: F401
    from app.database import Base

    text = PRIVACY_PATH.read_text(encoding="utf-8")
    missing = [name for name in Base.metadata.tables if f"`{name}" not in text]
    assert not missing, f"PRIVACY.md chưa giải thích các bảng: {missing}"


def test_privacy_doc_mentions_every_agent_local_table():
    import re

    agent_store = (
        Path(__file__).resolve().parents[2]
        / "openguard-agent"
        / "agent"
        / "core"
        / "local_store.py"
    )
    tables = re.findall(
        r"CREATE TABLE IF NOT EXISTS (\w+)", agent_store.read_text(encoding="utf-8")
    )
    assert tables, "không đọc được schema bộ đệm Agent"
    text = PRIVACY_PATH.read_text(encoding="utf-8")
    missing = [t for t in tables if f"`{t}`" not in text]
    assert not missing, f"PRIVACY.md chưa giải thích bảng cục bộ của Agent: {missing}"
