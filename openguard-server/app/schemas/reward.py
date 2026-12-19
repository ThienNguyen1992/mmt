"""Schema Pydantic cho cơ chế nhiệm vụ thưởng giờ (F1 - CÓ THÌ TỐT)."""

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


class RewardTaskCreateRequest(BaseModel):
    """Dữ liệu phụ huynh tạo nhiệm vụ thưởng giờ mới cho trẻ."""

    child_id: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=500)
    reward_minutes: int = Field(default=15, ge=1, le=120)

    @field_validator("title")
    @classmethod
    def clean_title(cls, v: str) -> str:
        cleaned = " ".join(v.split())
        if not cleaned:
            raise ValueError("Tên nhiệm vụ không được để trống")
        return cleaned


class RewardTaskSubmitRequest(BaseModel):
    """Ghi chú của trẻ khi đánh dấu đã hoàn thành nhiệm vụ."""

    child_note: Optional[str] = Field(default=None, max_length=300)


class RewardTaskReviewRequest(BaseModel):
    """Quyết định duyệt hoặc từ chối nhiệm vụ hoàn thành từ phụ huynh."""

    action: Literal["approve", "reject"]
    parent_note: Optional[str] = Field(default=None, max_length=300)
