"""ORM model quản lý thiết bị Windows Agent đã ghép nối và định danh phần cứng mã hóa."""

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String
from sqlalchemy.orm import relationship

from app.core.crypto import decrypt_aes_gcm, encrypt_aes_gcm
from app.database import Base
from app.models.parent import gen_uuid, utc_now


class Device(Base):
    """Bảng devices lưu trạng thái hoạt động, dấu thời gian heartbeat và fingerprint mã hóa."""

    __tablename__ = "devices"

    id = Column(String, primary_key=True, default=gen_uuid)
    child_id = Column(
        String, ForeignKey("children.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fingerprint_enc = Column(String, nullable=False)  # AES-GCM mã hóa hardware fingerprint
    device_secret_hash = Column(String, nullable=True)  # SHA-256 bí mật thiết bị
    name = Column(String, nullable=False, default="Thiết bị Windows")
    is_active = Column(Boolean, default=True, nullable=False)  # cờ kích hoạt hoặc đã gỡ bỏ
    is_locked = Column(Boolean, default=False, nullable=False)  # trạng thái đang khóa máy từ heartbeat/lệnh
    last_seen_at = Column(DateTime(timezone=True), nullable=True)  # lần nhận heartbeat gần nhất
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    # Lần ghép đôi (cài) gần nhất; cài lại cùng máy dùng lại bản ghi nên cần mốc riêng
    enrolled_at = Column(DateTime(timezone=True), nullable=True)

    # Liên kết ngược về hồ sơ trẻ sở hữu thiết bị
    child = relationship("Child", back_populates="devices")

    @property
    def fingerprint(self) -> str:
        """Giải mã dấu vân tay phần cứng (fingerprint) từ AES-GCM để đối chiếu.

        Ví dụ Input: device=Device(fingerprint_enc="vX9m...base64...")
        Ví dụ Output: "WIN11-HWID-9F8E7D"
        """
        try:
            return decrypt_aes_gcm(self.fingerprint_enc)
        except Exception:
            return self.fingerprint_enc

    @fingerprint.setter
    def fingerprint(self, plain: str) -> None:
        """Mã hóa dấu vân tay phần cứng bằng AES-GCM trước khi lưu xuống cột fingerprint_enc.

        Ví dụ Input: plain="WIN11-HWID-9F8E7D"
        Ví dụ Output: None (cập nhật self.fingerprint_enc thành chuỗi đã mã hóa Base64)
        """
        self.fingerprint_enc = encrypt_aes_gcm(plain)
