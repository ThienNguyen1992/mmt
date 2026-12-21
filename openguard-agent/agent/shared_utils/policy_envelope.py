"""Phong bì chữ ký chính sách: ràng buộc chữ ký với thiết bị và số phiên bản.

Chữ ký cũ chỉ phủ phần ``content`` nên ai chặn được đường truyền có thể gửi lại một chính sách cũ
(vẫn hợp lệ) hoặc chính sách của máy khác, thậm chí khai gian số phiên bản. Chữ ký mới phủ cả
``device_id`` và ``version``; Agent dùng ``device_id`` CỦA CHÍNH NÓ để dựng lại thông điệp nên
không thể bị lừa nhận chính sách của thiết bị khác.

Tệp này có bản sao giống hệt ở ``app/shared_utils`` (server) và ``agent/shared_utils`` (agent):
hai bên PHẢI dựng thông điệp ký giống từng byte.
"""

from __future__ import annotations

import json
from typing import Any

# Nhãn định dạng đưa vào thông điệp ký để không thể nhầm với chữ ký chỉ phủ content (bản cũ).
POLICY_ENVELOPE_FORMAT = "ogk-policy/2"


def build_policy_envelope(device_id: str, version: int, content: Any) -> str:
    """Dựng chuỗi JSON tất định để ký/xác thực: định dạng + device_id + version + content.

    ``content`` có thể là dict hoặc chuỗi JSON (dạng đã lưu trong CSDL).

    Ví dụ Input: device_id="dev-1", version=3, content='{"quota_weekday_min":90}'
    Ví dụ Output: '{"content":{"quota_weekday_min":90},"device_id":"dev-1",
                   "format":"ogk-policy/2","version":3}' (một dòng, không khoảng trắng)
    """
    if isinstance(content, (str, bytes)):
        content = json.loads(content)
    envelope = {
        "format": POLICY_ENVELOPE_FORMAT,
        "device_id": str(device_id),
        "version": int(version),
        "content": content,
    }
    return json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
