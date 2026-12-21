"""Vector vàng của phong bì chữ ký chính sách: agent và server phải dựng giống từng byte."""

from agent.shared_utils.policy_envelope import POLICY_ENVELOPE_FORMAT, build_policy_envelope

# Chuỗi này được sao y nguyên từ tests của server (tests/test_policy_envelope.py).
GOLDEN = (
    '{"content":{"b":"Cấm","quota_weekday_min":90},"device_id":"dev-1",'
    '"format":"ogk-policy/2","version":3}'
)


def test_envelope_golden_vector_matches_server_copy() -> None:
    content = {"quota_weekday_min": 90, "b": "Cấm"}
    assert build_policy_envelope("dev-1", 3, content) == GOLDEN
    assert build_policy_envelope("dev-1", 3, '{"b": "Cấm", "quota_weekday_min": 90}') == GOLDEN
    assert POLICY_ENVELOPE_FORMAT == "ogk-policy/2"
