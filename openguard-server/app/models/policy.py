"""ORM model lưu các phiên bản chính sách quản lý thiết bị kèm chữ ký số Ed25519."""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text

from app.database import Base
from app.models.parent import gen_uuid, utc_now


class Policy(Base):
    """Bảng policies lưu lịch sử phiên bản policy (JSON chuẩn hóa) và chữ ký xác thực."""

    __tablename__ = "policies"

    id = Column(String, primary_key=True, default=gen_uuid)
    device_id = Column(
        String, ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version = Column(Integer, nullable=False)  # số phiên bản tăng dần theo thiết bị
    content_json = Column(Text, nullable=False)  # chuỗi JSON chứa hạn mức, lịch, luật app/domain
    signature = Column(String, nullable=False)  # chữ ký Ed25519 dạng base64
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
