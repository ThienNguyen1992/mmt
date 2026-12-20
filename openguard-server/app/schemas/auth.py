"""Schema Pydantic cho các yêu cầu và phản hồi xác thực tài khoản phụ huynh."""

from pydantic import BaseModel, ConfigDict, EmailStr, field_validator


class RegisterRequest(BaseModel):
    """Dữ liệu đầu vào khi đăng ký tài khoản phụ huynh mới."""

    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def password_min_length(cls, v: str) -> str:
        """Kiểm tra mật khẩu đăng ký phải có tối thiểu 10 ký tự.

        Ví dụ Input: v="MatKhau123!"
        Ví dụ Output: "MatKhau123!" (hoặc ValueError nếu độ dài < 10)
        """
        if len(v) < 10:
            raise ValueError("Mật khẩu phải có ít nhất 10 ký tự")
        return v


class LoginRequest(BaseModel):
    """Dữ liệu đầu vào khi phụ huynh đăng nhập bằng email và mật khẩu."""

    email: EmailStr
    password: str


class ChangePasswordRequest(BaseModel):
    """Yêu cầu đổi mật khẩu: nhập mật khẩu hiện tại và mật khẩu mới (≥ 10 ký tự)."""

    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def new_password_min_length(cls, v: str) -> str:
        """Kiểm tra mật khẩu mới phải có tối thiểu 10 ký tự.

        Ví dụ Input: v="MatKhauMoi123!"
        Ví dụ Output: "MatKhauMoi123!" (hoặc ValueError nếu độ dài < 10)
        """
        if len(v) < 10:
            raise ValueError("Mật khẩu phải có ít nhất 10 ký tự")
        return v


class RegisterResponse(BaseModel):
    """Dữ liệu trả về sau khi tạo tài khoản phụ huynh thành công."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    role: str


class ChildViewCodeRequest(BaseModel):
    """Yêu cầu tạo mã đăng nhập Chế độ Trẻ em (child-view) từ phụ huynh."""

    child_id: str


class ChildLoginRequest(BaseModel):
    """Yêu cầu đăng nhập phiên Chế độ Trẻ em (chỉ đọc) bằng mã 8 ký tự do phụ huynh cấp."""

    code: str


class TotpVerifyLoginRequest(BaseModel):
    """Yêu cầu xác thực mã OTP 2FA ở bước 2 của quá trình đăng nhập."""

    challenge_token: str
    otp_code: str


class TotpCodeRequest(BaseModel):
    """Yêu cầu chứa mã OTP 6 số để kích hoạt TOTP 2FA."""

    otp_code: str


class TotpDisableRequest(BaseModel):
    """Yêu cầu tắt TOTP 2FA (bắt buộc nhập mật khẩu và mã OTP hoặc backup code)."""

    password: str
    otp_code: str
