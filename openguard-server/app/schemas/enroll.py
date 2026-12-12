from pydantic import BaseModel, Field


class CreateEnrollmentCodeRequest(BaseModel):
    child_id: str
    consent_confirmed: bool = True


class CreateEnrollmentCodeResponse(BaseModel):
    code: str
    expires_at: str


class EnrollDeviceRequest(BaseModel):
    code: str
    fingerprint: str = Field(min_length=8, max_length=128)
    device_name: str | None = None


class EnrollDeviceResponse(BaseModel):
    device_id: str
    child_id: str
    access_token: str
    refresh_token: str
    policy_public_key_pem: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class RefreshTokenResponse(BaseModel):
    access_token: str
