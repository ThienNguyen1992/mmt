"""ORM model cảnh báo bất thường từ thiết bị Agent (tắt dịch vụ, mất kết nối)."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.parent import gen_uuid, utc_now


class DeviceAlert(Base):
    """Cảnh báo trạng thái thiết bị (tắt Service Manager, vượt số lần tự bật lại, mất kết nối)."""

    __tablename__ = "device_alerts"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=gen_uuid)
    device_id: Mapped[str] = mapped_column(
        String, ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    child_id: Mapped[str] = mapped_column(
        String, ForeignKey("children.id", ondelete="CASCADE"), nullable=False, index=True
    )
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # loại sự cố cảnh báo
    message: Mapped[str] = mapped_column(String(500), nullable=False)  # nội dung mô tả cảnh báo hiển thị web
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)  # phụ huynh đã đọc
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # thời điểm xác nhận đã đọc
