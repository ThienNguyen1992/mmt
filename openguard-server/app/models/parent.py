"""ORM model tài khoản phụ huynh và các hàm tạo khóa chính UUID / thời gian UTC mặc định."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def gen_uuid() -> str:
    """Sinh chuỗi UUID v4 ngẫu nhiên dùng làm khóa chính mặc định cho các bảng ORM.

    Ví dụ Input: Không có tham số
    Ví dụ Output: "550e8400-e29b-41d4-a716-446655440000"
    """
    return str(uuid.uuid4())


def utc_now() -> datetime:
    """Trả về thời điểm hiện tại theo múi giờ chuẩn UTC có gắn tzinfo.

    Ví dụ Input: Không có tham số
    Ví dụ Output: datetime(2026, 12, 12, 14, 24, 0, tzinfo=timezone.utc)
    """
    return datetime.now(timezone.utc)


class Parent(Base):
    """Bảng parents lưu thông tin đăng nhập và trạng thái khóa chống dò mật khẩu."""

    __tablename__ = "parents"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String, nullable=False)  # băm Argon2
    role: Mapped[str] = mapped_column(String, default="parent", nullable=False)
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    totp_secret_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    totp_backup_hashes_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # True khi mật khẩu do admin đặt: phụ huynh bắt buộc đổi ở lần đăng nhập đầu tiên
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
