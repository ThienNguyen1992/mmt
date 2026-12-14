"""ORM model danh bạ tên hiển thị của ứng dụng do Agent đọc từ file .exe trên máy của trẻ."""

from sqlalchemy import Column, DateTime, ForeignKey, String, UniqueConstraint

from app.database import Base
from app.models.parent import gen_uuid, utc_now


class AppDisplayName(Base):
    """Cặp (tên tiến trình -> tên thân thiện) của một thiết bị, chỉ chứa metadata của phần mềm."""

    __tablename__ = "app_display_names"
    __table_args__ = (UniqueConstraint("device_id", "process_name", name="uq_app_name_device"),)

    id = Column(String, primary_key=True, default=gen_uuid)
    device_id = Column(
        String, ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    child_id = Column(
        String, ForeignKey("children.id", ondelete="CASCADE"), nullable=False, index=True
    )
    process_name = Column(String(255), nullable=False)  # vd "r5apex.exe" (viết thường)
    display_name = Column(String(120), nullable=False)  # vd "Apex Legends"
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
