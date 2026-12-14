"""Schema Pydantic cho các yêu cầu và phản hồi xác thực tài khoản phụ huynh / child-view."""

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


class ChildViewLoginRequest(BaseModel):
    """Dữ liệu chuyển sang phiên xem chỉ đọc dành cho trẻ em theo child_id."""

    child_id: str


class RegisterResponse(BaseModel):
    """Dữ liệu trả về sau khi tạo tài khoản phụ huynh thành công."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    role: str
