"""ORM model cho phiên đăng nhập Web Dashboard (Session) và Refresh Token của thiết bị."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.parent import gen_uuid, utc_now


class Session(Base):
    """Bảng sessions quản lý cookie phiên đăng nhập cho phụ huynh và chế độ child-view."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    parent_id: Mapped[str] = mapped_column(
        String, ForeignKey("parents.id", ondelete="CASCADE"), nullable=False
    )
    child_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("children.id", ondelete="CASCADE"), nullable=True
    )  # dùng cho role="child-view"
    role: Mapped[str] = mapped_column(
        String, default="parent", nullable=False
    )  # "parent" | "child-view"
    session_token: Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class RefreshToken(Base):
    """Bảng refresh_tokens lưu mã băm Refresh Token để cấp lại Access Token cho Agent."""

    __tablename__ = "refresh_tokens"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    device_id: Mapped[str] = mapped_column(
        String, ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class ChildViewCode(Base):
    """Mã 8 ký tự dùng 1 lần để trẻ đăng nhập phiên Web Dashboard chỉ đọc (`child-view`)."""

    __tablename__ = "child_view_codes"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False, index=True)
    parent_id: Mapped[str] = mapped_column(
        String, ForeignKey("parents.id", ondelete="CASCADE"), nullable=False
    )
    child_id: Mapped[str] = mapped_column(
        String, ForeignKey("children.id", ondelete="CASCADE"), nullable=False, index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
