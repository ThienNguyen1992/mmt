"""ORM model quản lý mã ghép nối thiết bị dùng một lần và bằng chứng đồng thuận phụ huynh."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.parent import gen_uuid, utc_now


class EnrollmentCode(Base):
    """Điểm ghi nhận sự đồng ý của phụ huynh khi gắn thiết bị (Nghị định 13/2023)."""

    __tablename__ = "enrollment_codes"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    code: Mapped[str] = mapped_column(String(8), unique=True, nullable=False, index=True)  # mã ghép nối ngắn hạn
    parent_id: Mapped[str] = mapped_column(String, ForeignKey("parents.id", ondelete="CASCADE"), nullable=False)
    child_id: Mapped[str] = mapped_column(String, ForeignKey("children.id", ondelete="CASCADE"), nullable=False)
    consent_confirmed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)  # xác nhận đồng ý giám sát
    consent_ip: Mapped[str | None] = mapped_column(String, nullable=True)  # địa chỉ IP phụ huynh lúc tạo mã đồng thuận
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)  # thời điểm hết hạn của mã
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # cờ đánh dấu mã đã được sử dụng
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # thời điểm Agent ghép nối xong
