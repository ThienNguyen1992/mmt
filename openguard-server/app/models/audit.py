"""ORM model ghi nhận nhật ký kiểm toán mọi thao tác nhạy cảm của phụ huynh."""

from sqlalchemy import Column, DateTime, ForeignKey, String, Text

from app.database import Base
from app.models.parent import gen_uuid, utc_now


class AuditLog(Base):
    """Bảng audit_logs lưu vết hành động quản trị (đổi policy, khóa/mở máy, xóa dữ liệu)."""

    __tablename__ = "audit_logs"

    id = Column(String, primary_key=True, default=gen_uuid)
    parent_id = Column(
        String, ForeignKey("parents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    child_id = Column(
        String, ForeignKey("children.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_role = Column(String, default="parent", nullable=False)  # vai trò người thực hiện
    action = Column(String, nullable=False, index=True)  # mã hành động (vd: policy_update)
    ip_address = Column(String, nullable=False)  # địa chỉ IP nguồn gửi yêu cầu
    old_value = Column(Text, nullable=True)  # giá trị JSON trước khi thay đổi
    new_value = Column(Text, nullable=True)  # giá trị JSON sau khi thay đổi
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
