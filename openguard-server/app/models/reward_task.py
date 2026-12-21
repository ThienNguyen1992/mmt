"""ORM model nhiệm vụ thưởng giờ học tập/việc nhà do phụ huynh giao cho trẻ (F1)."""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text

from app.database import Base
from app.models.parent import gen_uuid, utc_now


class RewardTask(Base):
    """F1 (CÓ THÌ TỐT): Nhiệm vụ thưởng thêm phút sử dụng máy khi trẻ hoàn thành."""

    __tablename__ = "reward_tasks"

    id = Column(String, primary_key=True, default=gen_uuid)
    parent_id = Column(
        String, ForeignKey("parents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    child_id = Column(
        String, ForeignKey("children.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = Column(String(160), nullable=False)
    description = Column(Text, nullable=True)
    reward_minutes = Column(Integer, default=15, nullable=False)
    # Trạng thái: "assigned" (mới giao) | "in_progress" (trẻ bấm Làm) | "declined" (trẻ từ chối
    # hoặc bỏ qua) | "completed_pending" (trẻ báo xong, chờ duyệt) | "approved" | "rejected"
    # | "cancelled" (bố mẹ xóa khi trẻ chưa nhận làm)
    status = Column(String(32), default="assigned", nullable=False)
    child_note = Column(Text, nullable=True)
    parent_note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    # Xóa mềm: phụ huynh ẩn nhiệm vụ khỏi danh sách của mình, trẻ vẫn thấy trong lịch sử
    deleted_at = Column(DateTime(timezone=True), nullable=True)
