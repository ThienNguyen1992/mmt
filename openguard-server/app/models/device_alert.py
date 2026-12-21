"""ORM model cảnh báo bất thường từ thiết bị Agent (tắt dịch vụ, mất kết nối)."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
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
    # Gộp sự cố lặp lại vào một thẻ chưa đọc: số lần xảy ra và lần gần nhất
    occurrences: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    last_occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Cảnh báo ngắt kết nối: thời điểm Agent gửi heartbeat trở lại (None = chưa kết nối lại)
    reconnected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Chi tiết có cấu trúc (JSON) để Web hiển thị theo giờ của phụ huynh,
    # vd offline_while_using: {"offline_since": iso, "offline_until": iso, "used_sec": 1500}
    detail_json: Mapped[str | None] = mapped_column(Text, nullable=True)
