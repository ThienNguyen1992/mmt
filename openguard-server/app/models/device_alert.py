from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String

from app.database import Base
from app.models.parent import gen_uuid, utc_now


class DeviceAlert(Base):
    """Cảnh báo trạng thái thiết bị (tắt Service Manager, vượt số lần tự bật lại, mất kết nối)."""

    __tablename__ = "device_alerts"

    id = Column(String, primary_key=True, default=gen_uuid)
    device_id = Column(
        String, ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    child_id = Column(
        String, ForeignKey("children.id", ondelete="CASCADE"), nullable=False, index=True
    )
    alert_type = Column(String(64), nullable=False, index=True)
    message = Column(String(500), nullable=False)
    acknowledged = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
