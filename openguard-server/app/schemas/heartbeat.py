"""Schema Pydantic cho nhịp tim (Heartbeat) định kỳ và thông báo ngắt dịch vụ Agent."""

from pydantic import BaseModel, Field


class HeartbeatRequest(BaseModel):
    """Trạng thái định kỳ (mỗi 60s) do Agent gửi lên để báo online và kiểm tra policy mới."""

    policy_version: int
    quota_used_min: int
    is_locked: bool = False
    offline_since_iso: str | None = None
    # Chỉ gửi ở heartbeat đầu tiên sau khi có mạng lại: số giây trẻ dùng máy trong lúc mất kết nối
    offline_used_sec: int | None = Field(default=None, ge=0, le=31 * 86400)
    # Cờ an ninh do Agent phát hiện, vd "child_account_is_admin" (tối đa 8 cờ, chỉ mã, không PII)
    security_flags: list[str] = Field(default_factory=list, max_length=8)


class HeartbeatResponse(BaseModel):
    """Phản hồi từ server chứa phiên bản policy mới nhất, giờ UTC và lệnh đang chờ."""

    server_policy_version: int
    policy_update_available: bool
    server_utc: str
    pending_commands: list[dict] = Field(default_factory=list)


class DisconnectRequest(BaseModel):
    """Thông báo khẩn từ Watchdog hoặc Agent khi dịch vụ giám sát bị dừng bất thường."""

    reason: str = Field(default="service_stopped", min_length=1, max_length=64)
    detail: str | None = Field(default=None, max_length=255)


class DisconnectResponse(BaseModel):
    """Xác nhận server đã ghi nhận cảnh báo ngắt kết nối và trả về mã alert_id."""

    status: str
    alert_id: str
