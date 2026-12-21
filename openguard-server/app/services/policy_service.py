"""Dịch vụ quản lý phiên bản chính sách (Policy) và ký số Ed25519."""

import json

from sqlalchemy.orm import Session

from app.core.security import sign_policy
from app.models.device import Device
from app.models.policy import Policy
from app.schemas.policy import DomainRulesConfig, PolicyContent

# Hạn mức mặc định của mọi policy đầu tiên (đề bài: ví dụ 90 phút; cuối tuần cho thêm).
DEFAULT_QUOTA_WEEKDAY_MIN = 90
DEFAULT_QUOTA_WEEKEND_MIN = 120
# Nhóm nội dung chặn sẵn theo độ tuổi (khớp DEFAULT_PRESET_BLOCKED phía Agent).
AGE_PRESET_BLOCKED_CATEGORIES: dict[str, list[str]] = {
    "6-11": ["social_media", "gaming", "inappropriate"],
    "12-15": ["inappropriate"],
}


# Chuẩn hóa nội dung PolicyContent hoặc dict thành chuỗi JSON tất định để ký/xác thực:
# 1. Chuyển PolicyContent sang dict bằng model_dump() nếu cần.
# 2. Tuần tự hóa JSON với sort_keys=True, không khoảng trắng thừa và giữ nguyên Unicode.
def canonical_policy_json(content: PolicyContent | dict) -> str:
    """Chuẩn hóa PolicyContent thành JSON tất định để ký và xác thực chữ ký Ed25519.

    Ví dụ Input:
        content=PolicyContent(quota_weekday_min=90, quota_weekend_min=120)
    Ví dụ Output:
        '{"app_rules":{...},"domain_rules":{...},"quota_weekday_min":90,...}'
    """
    data = content.model_dump() if isinstance(content, PolicyContent) else content
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


# Lấy bản ghi Policy mới nhất của một thiết bị:
# 1. Lọc bảng Policy theo device_id, sắp xếp version giảm dần và trả về bản ghi đầu tiên (hoặc None).
def get_latest_policy(db: Session, device_id: str) -> Policy | None:
    """Lấy bản ghi Policy có số phiên bản cao nhất của một thiết bị.

    Ví dụ Input:
        db=Session(), device_id="dev-1"
    Ví dụ Output:
        Policy(id="pol-3", device_id="dev-1", version=3) hoặc None
    """
    return (
        db.query(Policy)
        .filter(Policy.device_id == device_id)
        .order_by(Policy.version.desc())
        .first()
    )


# Lấy toàn bộ lịch sử phiên bản Policy của một thiết bị:
# 1. Lọc bảng Policy theo device_id, sắp xếp version tăng dần và trả về danh sách.
def get_policy_history(db: Session, device_id: str) -> list[Policy]:
    """Trả về toàn bộ lịch sử các phiên bản Policy của thiết bị theo thứ tự tăng dần.

    Ví dụ Input:
        db=Session(), device_id="dev-1"
    Ví dụ Output:
        [Policy(version=1), Policy(version=2), Policy(version=3)]
    """
    return (
        db.query(Policy).filter(Policy.device_id == device_id).order_by(Policy.version.asc()).all()
    )


# Tạo phiên bản Policy mới cho thiết bị và ký số Ed25519:
# 1. Lấy phiên bản mới nhất hiện có để tính next_version (mặc định 1 nếu chưa có).
# 2. Chuẩn hóa content thành JSON tất định và ký bằng sign_policy.
# 3. Thêm bản ghi Policy mới vào session; commit và refresh nếu commit=True, ngược lại chỉ flush.
def create_new_policy_version(
    db: Session,
    device_id: str,
    content: PolicyContent,
    *,
    commit: bool = True,
) -> Policy:
    """Tạo bản ghi Policy mới tăng dần version và ký Ed25519, giữ nguyên lịch sử cũ.

    Ví dụ Input:
        db=Session(), device_id="dev-1", content=PolicyContent(...), commit=True
    Ví dụ Output:
        Policy(id="pol-4", device_id="dev-1", version=4, signature="...")
    """
    latest = get_latest_policy(db, device_id)
    next_version = (latest.version + 1) if latest else 1
    content_json = canonical_policy_json(content)
    signature = sign_policy(content_json)

    new_policy = Policy(
        device_id=device_id,
        version=next_version,
        content_json=content_json,
        signature=signature,
    )
    db.add(new_policy)
    if commit:
        db.commit()
        db.refresh(new_policy)
    else:
        db.flush()
    return new_policy


# Dựng nội dung policy mặc định theo độ tuổi của trẻ:
# 1. Chuẩn hóa age_group (chỉ nhận "6-11" hoặc "12-15", còn lại coi là "6-11").
# 2. Đặt hạn mức 90 phút ngày thường / 120 phút cuối tuần và nhóm chặn sẵn theo độ tuổi.
def build_default_policy_content(age_group: str | None) -> PolicyContent:
    """Tạo PolicyContent mặc định cho một trẻ theo nhóm tuổi.

    Ví dụ Input: age_group="12-15"
    Ví dụ Output: PolicyContent(quota_weekday_min=90, quota_weekend_min=120,
                  domain_rules.age_preset="12-15", blocked_categories=["inappropriate"])
    """
    preset = age_group if age_group in AGE_PRESET_BLOCKED_CATEGORIES else "6-11"
    return PolicyContent(
        quota_weekday_min=DEFAULT_QUOTA_WEEKDAY_MIN,
        quota_weekend_min=DEFAULT_QUOTA_WEEKEND_MIN,
        domain_rules=DomainRulesConfig(
            age_preset=preset,
            blocked_categories=list(AGE_PRESET_BLOCKED_CATEGORIES[preset]),
        ),
    )


# Bảo đảm thiết bị vừa ghép đôi luôn có policy v1 đã ký, gắn với trẻ:
# 1. Nếu thiết bị đã có policy (cài lại cùng máy) thì giữ nguyên, trả None.
# 2. Nếu trẻ đã có máy khác đang hoạt động có policy thì chép policy mới nhất của máy đó.
# 3. Ngược lại dùng policy mặc định theo độ tuổi (90/120 phút).
# 4. Tạo phiên bản ký Ed25519 (chưa commit) và trả kèm nguồn gốc.
def ensure_initial_policy(
    db: Session,
    device: Device,
    age_group: str | None,
) -> tuple[Policy, str] | None:
    """Tạo policy đầu tiên cho thiết bị mới; trả (policy, nguồn) hoặc None nếu đã có.

    Ví dụ Input: device=Device(id="dev-2", child_id="c-1"), age_group="6-11"
    Ví dụ Output: (Policy(version=1, ...), "copy:dev-1") hoặc (Policy(version=1), "default:6-11")
    """
    if get_latest_policy(db, device.id) is not None:
        return None

    siblings = (
        db.query(Device)
        .filter(
            Device.child_id == device.child_id,
            Device.id != device.id,
            Device.is_active == True,  # noqa: E712
        )
        .all()
    )
    source_policy: Policy | None = None
    for sibling in siblings:
        candidate = get_latest_policy(db, sibling.id)
        if candidate is not None and (
            source_policy is None or candidate.created_at > source_policy.created_at
        ):
            source_policy = candidate

    if source_policy is not None:
        content = PolicyContent.model_validate(json.loads(source_policy.content_json))
        source = f"copy:{source_policy.device_id}"
    else:
        content = build_default_policy_content(age_group)
        source = f"default:{content.domain_rules.age_preset}"

    return create_new_policy_version(db, device.id, content, commit=False), source
