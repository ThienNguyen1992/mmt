"""Dịch vụ quản lý phiên bản chính sách (Policy) và ký số Ed25519."""

import json

from sqlalchemy.orm import Session

from app.core.security import sign_policy
from app.models.policy import Policy
from app.schemas.policy import PolicyContent


def canonical_policy_json(content: PolicyContent | dict) -> str:
    """Chuẩn hóa PolicyContent thành JSON tất định để ký và xác thực chữ ký Ed25519.

    Ví dụ Input:
        content=PolicyContent(quota_weekday_min=90, quota_weekend_min=120)
    Ví dụ Output:
        '{"app_rules":{...},"domain_rules":{...},"quota_weekday_min":90,...}'
    """
    data = content.model_dump() if isinstance(content, PolicyContent) else content
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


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
