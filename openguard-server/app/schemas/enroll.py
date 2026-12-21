"""Schema Pydantic cho quy trình tạo mã ghép nối thiết bị và làm mới JWT token."""

from pydantic import BaseModel, ConfigDict, Field


class CreateEnrollmentCodeRequest(BaseModel):
    """Yêu cầu sinh mã ghép nối 8 ký tự gắn với hồ sơ trẻ và xác nhận đồng thuận.

    ``consent_confirmed`` BẮT BUỘC (không có mặc định) và trường lạ bị từ chối: nếu client gửi sai
    tên trường thì phải báo lỗi 422 chứ không được âm thầm coi như phụ huynh đã đồng ý.
    """

    model_config = ConfigDict(extra="forbid")

    child_id: str
    consent_confirmed: bool


class CreateEnrollmentCodeResponse(BaseModel):
    """Phản hồi chứa mã ghép nối và thời điểm hết hạn chuẩn ISO-8601."""

    code: str
    expires_at: str


class EnrollDeviceRequest(BaseModel):
    """Yêu cầu ghép nối máy con từ Agent gửi mã code và dấu vân tay phần cứng."""

    code: str
    fingerprint: str = Field(min_length=8, max_length=128)
    device_name: str | None = None


class EnrollDeviceResponse(BaseModel):
    """Phản hồi cấp cặp token JWT/Refresh và khóa công khai Ed25519 để xác minh policy."""

    device_id: str
    child_id: str
    access_token: str
    refresh_token: str
    policy_public_key_pem: str


class RefreshTokenRequest(BaseModel):
    """Yêu cầu cấp lại Access Token mới bằng Refresh Token còn hạn."""

    refresh_token: str


class RefreshTokenResponse(BaseModel):
    """Phản hồi trả về Access Token JWT mới cho thiết bị Agent."""

    access_token: str
