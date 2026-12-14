"""ORM model hồ sơ trẻ em, bảo vệ tên hiển thị bằng mã hóa AES-256-GCM."""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.core.crypto import decrypt_aes_gcm, encrypt_aes_gcm
from app.database import Base
from app.models.parent import gen_uuid, utc_now


class Child(Base):
    """Bảng children lưu thông tin hồ sơ trẻ và nhóm độ tuổi áp dụng chính sách mặc định."""

    __tablename__ = "children"

    id = Column(String, primary_key=True, default=gen_uuid)
    parent_id = Column(
        String, ForeignKey("parents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name_enc = Column(String, nullable=False)  # AES-GCM mã hóa tên trẻ (F5)
    birth_year = Column(Integer, nullable=True)  # năm sinh tham khảo để phân nhóm tuổi
    age_group = Column(String, default="6-11", nullable=False)  # chính sách mặc định 6-11 tuổi
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Danh sách thiết bị thuộc quyền sử dụng của trẻ
    devices = relationship("Device", back_populates="child", cascade="all, delete-orphan")

    @property
    def name(self) -> str:
        """Giải mã tên trẻ từ trường name_enc bằng AES-GCM để hiển thị.

        Ví dụ Input: child=Child(name_enc="vX9m...base64...")
        Ví dụ Output: "Bé Minh"
        """
        try:
            return decrypt_aes_gcm(self.name_enc)
        except Exception:
            return self.name_enc

    @name.setter
    def name(self, plain: str) -> None:
        """Mã hóa tên trẻ bằng AES-GCM trước khi gán vào cột name_enc.

        Ví dụ Input: plain="Bé Minh"
        Ví dụ Output: None (cập nhật self.name_enc thành chuỗi đã mã hóa Base64)
        """
        self.name_enc = encrypt_aes_gcm(plain)
