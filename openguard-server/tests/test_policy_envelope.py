"""Vector vàng của phong bì chữ ký chính sách: server và agent phải dựng giống từng byte."""

from app.shared_utils.policy_envelope import POLICY_ENVELOPE_FORMAT, build_policy_envelope

# Chuỗi này được sao y nguyên vào tests của agent (tests/test_policy_envelope.py).
GOLDEN = (
    '{"content":{"b":"Cấm","quota_weekday_min":90},"device_id":"dev-1",'
    '"format":"ogk-policy/2","version":3}'
)


def test_envelope_golden_vector_matches_agent_copy() -> None:
    content = {"quota_weekday_min": 90, "b": "Cấm"}
    assert build_policy_envelope("dev-1", 3, content) == GOLDEN
    # Dạng chuỗi JSON (như lưu trong CSDL) cho ra cùng kết quả
    assert build_policy_envelope("dev-1", 3, '{"b": "Cấm", "quota_weekday_min": 90}') == GOLDEN
    assert POLICY_ENVELOPE_FORMAT == "ogk-policy/2"


def test_envelope_changes_with_device_version_and_content() -> None:
    base = build_policy_envelope("dev-1", 3, {"a": 1})
    assert build_policy_envelope("dev-2", 3, {"a": 1}) != base
    assert build_policy_envelope("dev-1", 4, {"a": 1}) != base
    assert build_policy_envelope("dev-1", 3, {"a": 2}) != base
