"""Schema Pydantic cho đồng bộ lô sự kiện từ Agent và kiểm tra tối giản dữ liệu NT2."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.event import EventType

# Các ký tự đặc trưng của URL đầy đủ bị cấm trong trường subject để bảo vệ riêng tư NT2
_FORBIDDEN_SUBJECT_TOKENS = ("://", "/", "?", "=", "#")


class EventItem(BaseModel):
    """Một sự kiện đơn lẻ trong lô đồng bộ từ Agent, cấm trường thừa ngoài đặc tả."""

    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(min_length=1, max_length=128)
    ts: datetime
    device_id: str = Field(min_length=1)
    child_id: str = Field(min_length=1)
    type: EventType
    subject: str | None = Field(default=None, max_length=255)
    duration_sec: int = Field(default=0, ge=0)
    policy_id: str | None = None

    @field_validator("subject")
    @classmethod
    def forbid_full_url(cls, v: str | None) -> str | None:
        """Làm sạch subject và chặn URL đầy đủ (chỉ nhận tên app hoặc tên miền cấp hai).

        Ví dụ Input: v=" youtube.com "
        Ví dụ Output: "youtube.com" (hoặc ValueError nếu chứa "https://youtube.com/watch?v=1")
        """
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if any(token in cleaned for token in _FORBIDDEN_SUBJECT_TOKENS):
            raise ValueError(
                "NT2: subject chỉ được chứa tên app hoặc tên miền cấp hai, cấm lưu URL đầy đủ"
            )
        return cleaned


class EventBatchRequest(BaseModel):
    """Danh sách tối đa 200 sự kiện gửi lên trong một lần đồng bộ hàng loạt."""

    events: list[EventItem] = Field(max_length=200)


class EventBatchResponse(BaseModel):
    """Thống kê số sự kiện đã lưu mới và số bản ghi trùng lặp được bỏ qua."""

    inserted: int
    skipped_duplicates: int


# Số cặp tên tối đa trong một lần báo và tối đa lưu cho mỗi thiết bị (chống lạm dụng)
MAX_APP_NAMES_PER_REQUEST = 100
MAX_APP_NAMES_PER_DEVICE = 500


class AppNameItem(BaseModel):
    """Một cặp tên tiến trình và tên hiển thị thân thiện do Agent đọc từ file .exe."""

    model_config = ConfigDict(extra="forbid")

    process_name: str = Field(min_length=1, max_length=255)
    display_name: str = Field(min_length=1, max_length=120)

    @field_validator("process_name")
    @classmethod
    def clean_process_name(cls, v: str) -> str:
        """Chuẩn hóa tên tiến trình viết thường và chỉ nhận tên file, không nhận đường dẫn.

        Ví dụ Input: v=" R5Apex.EXE "
        Ví dụ Output: "r5apex.exe" (hoặc ValueError nếu chứa "C:/Games/r5apex.exe")
        """
        cleaned = v.strip().lower()
        if not cleaned or any(ch in cleaned for ch in ("/", "\\", ":", "?", "=", "#")):
            raise ValueError("process_name chỉ được là tên file, không chứa đường dẫn hay URL")
        if any(ord(ch) < 32 for ch in cleaned):
            raise ValueError("process_name chứa ký tự điều khiển")
        return cleaned

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, v: str) -> str:
        """Làm sạch tên hiển thị: bỏ ký tự điều khiển, cấm thẻ HTML và URL.

        Ví dụ Input: v="  Apex  Legends "
        Ví dụ Output: "Apex Legends"
        """
        cleaned = " ".join("".join(ch for ch in v if ord(ch) >= 32).split())
        if not cleaned:
            raise ValueError("display_name rỗng")
        if "<" in cleaned or ">" in cleaned or "://" in cleaned:
            raise ValueError("display_name không được chứa thẻ HTML hoặc URL")
        return cleaned


class AppNamesRequest(BaseModel):
    """Lô cặp tên ứng dụng Agent báo lên."""

    names: list[AppNameItem] = Field(max_length=MAX_APP_NAMES_PER_REQUEST)


class AppNamesResponse(BaseModel):
    """Số cặp tên được lưu mới, cập nhật, hoặc bỏ qua do vượt giới hạn."""

    saved: int
    updated: int
    skipped: int
