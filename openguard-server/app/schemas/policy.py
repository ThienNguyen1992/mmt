"""Schema Pydantic định nghĩa và kiểm tra tính hợp lệ của chính sách (Policy) quản lý trẻ."""

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.shared_utils.schedule_utils import DEFAULT_WEEKLY_SCHEDULE, WEEKLY_SLOTS


class AppRule(BaseModel):
    """Một luật cho phép hoặc chặn ứng dụng cụ thể theo tên, đường dẫn hoặc mã băm."""

    match_type: Literal["name", "path", "hash"] = "name"
    value: str
    action: Literal["allow", "block"]
    group: Literal["study", "game", "entertainment", "other"] = "other"
    reason: Optional[str] = Field(default=None, max_length=200)
    # Số phút được dùng mỗi ngày cho riêng ứng dụng này (chỉ luật Allow theo tên .exe)
    daily_limit_min: Optional[int] = Field(default=None, ge=1, le=1440)

    @model_validator(mode="after")
    def limit_only_for_allowed_name(self) -> "AppRule":
        """Giới hạn phút riêng chỉ hợp lệ với luật Allow so theo tên tiến trình.

        Ví dụ Input: AppRule(match_type="hash", value="ab..", action="allow", daily_limit_min=10)
        Ví dụ Output: ValueError
        """
        if self.daily_limit_min is not None and (
            self.match_type != "name" or self.action != "allow"
        ):
            raise ValueError("Số phút mỗi ngày chỉ áp dụng cho luật cho phép theo tên .exe")
        return self


class AppListEntry(BaseModel):
    """Một dòng trong danh sách Blacklist hoặc Whitelist mà phụ huynh lưu trên trang nâng cao."""

    match_type: Literal["name", "path", "hash"] = "name"
    value: str = Field(min_length=1, max_length=520)
    group: Literal["study", "game", "entertainment", "other"] = "other"
    # Chỉ Blacklist: để trống = chặn hẳn, có số phút = cho dùng từng ấy phút mỗi ngày
    daily_limit_min: Optional[int] = Field(default=None, ge=1, le=1440)
    reason: Optional[str] = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def limit_only_for_name(self) -> "AppListEntry":
        """Số phút riêng chỉ dùng được với luật so theo tên tiến trình (.exe)."""
        if self.daily_limit_min is not None and self.match_type != "name":
            raise ValueError("Số phút mỗi ngày chỉ áp dụng cho luật theo tên .exe")
        return self


def _no_duplicate_entries(entries: list, label: str) -> list:
    """Báo lỗi nếu một danh sách có hai dòng trùng cặp (match_type, value) không phân biệt hoa."""
    seen = set()
    for e in entries:
        key = (e.match_type, e.value.strip().lower())
        if key in seen:
            raise ValueError(f"{label} bị trùng: {e.match_type}={e.value}")
        seen.add(key)
    return entries


class AppRulesConfig(BaseModel):
    """Cấu hình kiểm soát ứng dụng theo chế độ blacklist/whitelist và hạn mức từng nhóm."""

    mode: Literal["blacklist", "whitelist"] = "blacklist"
    rules: List[AppRule] = Field(default_factory=list)
    # Ngân sách riêng theo nhóm (phút/ngày). Vd: {"game": 45}
    group_quotas_min: Dict[str, int] = Field(default_factory=dict)
    # Hai danh sách lưu riêng: đổi chế độ không làm mất dữ liệu của chế độ kia.
    # `rules` ở trên là bản đang áp dụng mà Agent đọc.
    blacklist_rules: List[AppListEntry] = Field(default_factory=list, max_length=500)
    whitelist_rules: List[AppListEntry] = Field(default_factory=list, max_length=500)

    @field_validator("blacklist_rules")
    @classmethod
    def no_duplicate_blacklist(cls, entries: List[AppListEntry]) -> List[AppListEntry]:
        """Không cho hai dòng trùng nhau trong Blacklist."""
        return _no_duplicate_entries(entries, "Blacklist")

    @field_validator("whitelist_rules")
    @classmethod
    def no_duplicate_whitelist(cls, entries: List[AppListEntry]) -> List[AppListEntry]:
        """Không cho hai dòng trùng nhau trong Whitelist; Whitelist không có số phút riêng."""
        for e in entries:
            if e.daily_limit_min is not None:
                raise ValueError("Whitelist không dùng số phút mỗi ngày")
        return _no_duplicate_entries(entries, "Whitelist")

    @field_validator("rules")
    @classmethod
    def no_duplicate_rules(cls, rules: List[AppRule]) -> List[AppRule]:
        """Đảm bảo không có hai luật ứng dụng trùng cặp (match_type, value) không phân biệt hoa.

        Ví dụ Input: rules=[AppRule(match_type="name", value="steam.exe", action="block")]
        Ví dụ Output: [AppRule(...)] (hoặc ValueError nếu xuất hiện luật trùng lặp)
        """
        seen = set()
        for r in rules:
            key = (r.match_type, r.value.lower())
            if key in seen:
                raise ValueError(f"Rule ứng dụng trùng lặp: {r.match_type}={r.value}")
            seen.add(key)
        return rules

    @field_validator("group_quotas_min")
    @classmethod
    def validate_group_quotas(cls, quotas: Dict[str, int]) -> Dict[str, int]:
        """Kiểm tra tên nhóm ứng dụng hợp lệ và số phút ngân sách không âm.

        Ví dụ Input: quotas={"game": 45, "study": 120}
        Ví dụ Output: {"game": 45, "study": 120} (hoặc ValueError nếu nhóm sai / phút < 0)
        """
        valid_groups = {"study", "game", "entertainment", "other"}
        for group_name, minutes in quotas.items():
            if group_name not in valid_groups:
                raise ValueError(f"Nhóm ứng dụng không hợp lệ: {group_name}")
            if minutes < 0:
                raise ValueError(f"Ngân sách nhóm '{group_name}' không được âm: {minutes}")
        return quotas


_BUILTIN_CATEGORY_NAMES = frozenset(
    {
        "social_media",
        "social media",
        "gaming",
        "entertainment",
        "inappropriate",
        "inappropriate content",
        "education",
        "uncategorized",
    }
)


class CustomCategory(BaseModel):
    """Nhóm nội dung tùy chỉnh do phụ huynh tạo kèm danh sách tên miền và ứng dụng."""

    id: str
    label: str
    enabled: bool = True
    domains: List[str] = Field(default_factory=list)
    apps: List[str] = Field(default_factory=list)


class CategoryItem(BaseModel):
    """Một tên miền hoặc ứng dụng phụ huynh thêm vào một thẻ nhóm nội dung."""

    kind: Literal["domain", "app"]
    value: str = Field(min_length=1, max_length=253)
    reason: Optional[str] = Field(default=None, max_length=200)


class DomainRulesConfig(BaseModel):
    """Cấu hình lọc tên miền DNS theo nhóm nội dung, danh sách tùy chỉnh và SafeSearch."""

    # 6 nhóm: education, entertainment, social_media, gaming, inappropriate, uncategorized
    blocked_categories: List[str] = Field(default_factory=lambda: ["social_media", "gaming", "inappropriate"])
    custom_blocked_domains: List[str] = Field(default_factory=list)
    custom_allowed_domains: List[str] = Field(default_factory=list)
    custom_block_reasons: Dict[str, str] = Field(default_factory=dict)
    custom_categories: List[CustomCategory] = Field(default_factory=list)
    # Nội dung từng thẻ nhóm (kể cả khi thẻ đang tắt) để bỏ tick không làm mất dữ liệu.
    # Phần đang áp dụng vẫn nằm ở custom_blocked_domains / app_rules.rules.
    category_items: Dict[str, List[CategoryItem]] = Field(default_factory=dict)
    safesearch_enforce: bool = True
    age_preset: Literal["6-11", "12-15", "custom"] = "6-11"

    @model_validator(mode="after")
    def validate_custom_categories_and_duplicates(self) -> "DomainRulesConfig":
        """Kiểm tra tên category mới và domain/app không được trùng lặp."""
        seen_cat_names: set[str] = set(_BUILTIN_CATEGORY_NAMES)
        seen_cat_ids: set[str] = set(_BUILTIN_CATEGORY_NAMES)
        seen_domains: set[str] = set()
        seen_apps: set[str] = set()

        for cat in self.custom_categories:
            label_clean = cat.label.strip()
            if not label_clean:
                raise ValueError("Category name cannot be empty.")
            label_key = label_clean.lower()
            id_key = cat.id.strip().lower()
            if label_key in seen_cat_names or id_key in seen_cat_ids:
                raise ValueError(f"Category name '{label_clean}' already exists.")
            seen_cat_names.add(label_key)
            if id_key:
                seen_cat_ids.add(id_key)

            for dom in cat.domains:
                d_key = dom.strip().lower()
                if not d_key:
                    continue
                if d_key in seen_domains:
                    raise ValueError(f"Domain '{dom}' already exists in another category.")
                seen_domains.add(d_key)

            for app in cat.apps:
                a_key = app.strip().lower()
                if not a_key:
                    continue
                if a_key in seen_apps:
                    raise ValueError(f"App '{app}' already exists in another category.")
                seen_apps.add(a_key)

        if len(self.category_items) > 64 or any(
            len(k) > 64 or len(v) > 500 for k, v in self.category_items.items()
        ):
            raise ValueError("Quá nhiều mục trong các thẻ nhóm nội dung.")

        if not self.custom_categories:
            for dom in self.custom_blocked_domains:
                d_key = dom.strip().lower()
                if not d_key:
                    continue
                if d_key in seen_domains:
                    raise ValueError(f"Duplicate blocked domain: '{dom}'.")
                seen_domains.add(d_key)

        return self


def _validate_ab_schedule(value: str, field_name: str) -> str:
    """Kiểm tra chuỗi lịch tuần chỉ chứa ký tự 'A' (Cho phép) hoặc 'B' (Khóa)."""
    if not all(c in ("A", "B") for c in value):
        raise ValueError(f"{field_name} chỉ được chứa 'A' hoặc 'B'")
    return value


class ScheduleRangeConfig(BaseModel):
    """Cấu hình dropdown Từ – Đến – Hành động – Áp dụng gần nhất của tab Chọn theo khoảng."""

    start: int = Field(default=44, ge=0, le=47)
    end: int = Field(default=12, ge=0, le=48)
    action: Literal["A", "B"] = "B"
    days: Literal["all", "weekdays", "weekends", "today"] = "all"


class ScheduleUiConfig(BaseModel):
    """Trạng thái chế độ chọn lịch ('range' hoặc 'slots') và lịch dự phòng theo từng chế độ."""

    mode: Literal["range", "slots"] = "range"
    range_config: ScheduleRangeConfig = Field(default_factory=ScheduleRangeConfig)
    range_schedule: Optional[str] = Field(
        default=None, min_length=WEEKLY_SLOTS, max_length=WEEKLY_SLOTS
    )
    slots_schedule: Optional[str] = Field(
        default=None, min_length=WEEKLY_SLOTS, max_length=WEEKLY_SLOTS
    )

    @field_validator("range_schedule", "slots_schedule")
    @classmethod
    def validate_optional_schedules(cls, v: Optional[str], info) -> Optional[str]:
        """Kiểm tra chuỗi lịch dự phòng chỉ chứa 'A' hoặc 'B' nếu được cung cấp."""
        if v is None:
            return None
        return _validate_ab_schedule(v, info.field_name or "schedule")


class PolicyContent(BaseModel):
    """Nội dung đầy đủ của một chính sách gồm hạn mức ngày, lịch tuần, luật app và tên miền."""

    quota_weekday_min: int = Field(default=90, ge=0, le=1440)
    quota_weekend_min: int = Field(default=120, ge=0, le=1440)
    weekly_schedule: str = Field(
        default=DEFAULT_WEEKLY_SCHEDULE,
        min_length=WEEKLY_SLOTS,
        max_length=WEEKLY_SLOTS,
    )
    schedule_ui: Optional[ScheduleUiConfig] = None
    app_rules: AppRulesConfig = Field(default_factory=AppRulesConfig)
    domain_rules: DomainRulesConfig = Field(default_factory=DomainRulesConfig)

    @field_validator("weekly_schedule")
    @classmethod
    def validate_schedule_chars(cls, v: str) -> str:
        """Kiểm tra chuỗi lịch tuần chỉ chứa ký tự 'A' (Cho phép) hoặc 'B' (Khóa).

        Ví dụ Input: v="A" * 336
        Ví dụ Output: "AAA..." (hoặc ValueError nếu chứa ký tự khác 'A'/'B')
        """
        return _validate_ab_schedule(v, "weekly_schedule")


class PolicyUpdateRequest(BaseModel):
    """Payload yêu cầu cập nhật chính sách mới từ giao diện quản trị phụ huynh."""

    content: PolicyContent


class PolicyResponse(BaseModel):
    """Phản hồi chứa chính sách đã lưu kèm số phiên bản và chữ ký số Ed25519."""

    policy_id: str
    device_id: str
    version: int
    content: dict
    # Chữ ký chỉ phủ content (giữ cho agent bản cũ và công cụ kiểm tra).
    signature: str
    # Chữ ký phủ cả device_id + version + content: Agent mới BẮT BUỘC kiểm tra để chống phát lại.
    bound_signature: str
    created_at: str


class PolicyHistoryChange(BaseModel):
    """Một dòng mô tả thay đổi cụ thể trong một phiên bản policy."""

    icon: str
    text: str


class PolicyHistoryItem(BaseModel):
    """Một mốc thay đổi policy kèm thời điểm áp dụng và danh sách tóm tắt."""

    policy_id: str
    version: int
    created_at: str
    changes: List[PolicyHistoryChange]


class PolicyHistoryResponse(BaseModel):
    """Phản hồi danh sách lịch sử thay đổi policy có phân trang."""

    device_id: str
    page: int
    pages: int
    page_size: int
    total: int
    items: List[PolicyHistoryItem]
