"""Router quản lý chính sách bảo vệ, heartbeat định kỳ và cảnh báo ngắt kết nối (/policy)."""

import json
import math
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from shared.policy_history import summarize_policy_change
from sqlalchemy.orm import Session

from app.core.csrf import csrf_protect
from app.core.deps import get_current_device, get_current_parent
from app.core.ws_manager import manager
from app.database import get_db
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.device import Device
from app.models.device_alert import DeviceAlert
from app.models.parent import Parent
from app.models.policy import Policy
from app.schemas.heartbeat import (
    DisconnectRequest,
    DisconnectResponse,
    HeartbeatRequest,
    HeartbeatResponse,
)
from app.schemas.policy import (
    PolicyHistoryChange,
    PolicyHistoryItem,
    PolicyHistoryResponse,
    PolicyResponse,
    PolicyUpdateRequest,
)
from app.services.policy_service import create_new_policy_version, get_latest_policy

router = APIRouter(prefix="/policy", tags=["policy"])


# Web
# Cập nhật policy mới cho thiết bị từ phụ huynh:
# 1. Kiểm tra thiết bị thuộc tài khoản phụ huynh hiện tại (không có trả 404).
# 2. Lấy policy mới nhất làm giá trị cũ, gọi create_new_policy_version tạo phiên bản mới đã ký (chưa commit).
# 3. Ghi AuditLog hành động update_policy kèm IP client, commit và refresh bản ghi policy mới rồi trả về PolicyResponse.
@router.post("/{device_id}", response_model=PolicyResponse, dependencies=[Depends(csrf_protect)])
def update_policy(
    device_id: str,
    payload: PolicyUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Tạo phiên bản policy mới ký Ed25519 cho thiết bị và ghi lại AuditLog.

    Ví dụ Input:
        device_id="dev-1", payload=PolicyUpdateRequest(content=PolicyContent(...))
    Ví dụ Output:
        PolicyResponse(policy_id="pol-2", device_id="dev-1", version=2, ...)
    """
    device = (
        db.query(Device)
        .join(Child)
        .filter(Device.id == device_id, Child.parent_id == parent.id)
        .first()
    )
    if not device:
        raise HTTPException(status_code=404, detail="Không tìm thấy thiết bị thuộc tài khoản này")

    old_policy = get_latest_policy(db, device_id)
    old_value = old_policy.content_json if old_policy else None
    new_policy = create_new_policy_version(db, device_id, payload.content, commit=False)

    client_ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=device.child_id,
            actor_role=parent.role,
            action="update_policy",
            ip_address=client_ip,
            old_value=old_value,
            new_value=new_policy.content_json,
        )
    )
    db.commit()
    db.refresh(new_policy)

    return PolicyResponse(
        policy_id=new_policy.id,
        device_id=device_id,
        version=new_policy.version,
        content=json.loads(new_policy.content_json),
        signature=new_policy.signature,
        created_at=new_policy.created_at.isoformat(),
    )


# Web
# Lấy lịch sử thay đổi policy có phân trang cho phụ huynh:
# 1. Kiểm tra quyền sở hữu thiết bị của phụ huynh (không có trả 404) và truy vấn các Policy của thiết bị theo version giảm dần.
# 2. Parse content_json dạng dict, so sánh từng phiên bản với phiên bản liền trước qua summarize_policy_change để lọc các bản có thay đổi.
# 3. Tính tổng số trang, cắt lát theo page/page_size và trả về PolicyHistoryResponse.
@router.get("/{device_id}/history", response_model=PolicyHistoryResponse)
def get_policy_history(
    device_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Lấy lịch sử thay đổi policy của thiết bị (mới nhất trước, phân trang 10 mục/trang)."""
    device = (
        db.query(Device)
        .join(Child)
        .filter(Device.id == device_id, Child.parent_id == parent.id)
        .first()
    )
    if not device:
        raise HTTPException(status_code=404, detail="Không tìm thấy thiết bị thuộc tài khoản này")

    rows = (
        db.query(Policy)
        .filter(Policy.device_id == device_id)
        .order_by(Policy.version.desc(), Policy.created_at.desc())
        .all()
    )
    parsed: list[tuple[Policy, dict]] = []
    for row in rows:
        try:
            content = json.loads(row.content_json)
        except (TypeError, ValueError):
            continue
        if isinstance(content, dict):
            parsed.append((row, content))

    summarized: list[PolicyHistoryItem] = []
    total_versions = len(parsed)
    for idx, (row, content) in enumerate(parsed):
        old = parsed[idx + 1][1] if idx + 1 < total_versions else None
        changes = summarize_policy_change(old, content)
        if not changes:
            continue
        summarized.append(
            PolicyHistoryItem(
                policy_id=row.id,
                version=row.version,
                created_at=row.created_at.isoformat(),
                changes=[PolicyHistoryChange(icon=icon, text=text) for icon, text in changes],
            )
        )

    total = len(summarized)
    pages = max(1, math.ceil(total / page_size))
    current_page = min(max(1, page), pages)
    start = (current_page - 1) * page_size
    return PolicyHistoryResponse(
        device_id=device_id,
        page=current_page,
        pages=pages,
        page_size=page_size,
        total=total,
        items=summarized[start : start + page_size],
    )


# Agent
# Trả về policy mới nhất cho thiết bị Agent:
# 1. Kiểm tra device_id khớp với token thiết bị đang xác thực (lệch trả 403).
# 2. Gọi get_latest_policy lấy bản ghi mới nhất (chưa có trả 404) và trả về PolicyResponse.
@router.get("/{device_id}", response_model=PolicyResponse)
def get_policy(
    device_id: str,
    db: Session = Depends(get_db),
    device: Device = Depends(get_current_device),
):
    """Cho phép thiết bị Agent tải phiên bản policy mới nhất kèm chữ ký số.

    Ví dụ Input:
        device_id="dev-1", device=Device(id="dev-1")
    Ví dụ Output:
        PolicyResponse(policy_id="pol-2", version=2, signature="...", ...)
    """
    if device.id != device_id:
        raise HTTPException(status_code=403, detail="Token không khớp thiết bị")
    policy = get_latest_policy(db, device_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Thiết bị chưa có policy nào")
    return PolicyResponse(
        policy_id=policy.id,
        device_id=device_id,
        version=policy.version,
        content=json.loads(policy.content_json),
        signature=policy.signature,
        created_at=policy.created_at.isoformat(),
    )


# Cờ an ninh Agent được phép báo qua heartbeat -> nội dung cảnh báo hiển thị cho phụ huynh.
SECURITY_ALERT_MESSAGES = {
    "child_account_is_admin": (
        "The Windows account signed in on '{device}' is in the Administrators group. "
        "A child with admin rights can stop or uninstall protection: use a standard account."
    ),
}


# Ghi nhận cảnh báo an ninh cho thiết bị khi chưa có bản ghi trùng đang chờ xác nhận:
# 1. Tra cứu mẫu thông điệp trong SECURITY_ALERT_MESSAGES theo flag (bỏ qua nếu không hợp lệ).
# 2. Kiểm tra DeviceAlert chưa acknowledged cùng device_id và alert_type; nếu chưa tồn tại thì thêm mới vào session DB.
def _raise_security_alert(db: Session, device: Device, flag: str) -> None:
    """Tạo cảnh báo an ninh cho phụ huynh nếu chưa có cảnh báo cùng loại đang chờ xác nhận.

    Bỏ qua cờ lạ (không tin dữ liệu từ thiết bị). Một loại cảnh báo chỉ có một bản ghi chưa
    đọc cho mỗi thiết bị nên heartbeat mỗi 20 giây không làm ngập danh sách cảnh báo.

    Ví dụ Input: flag="child_account_is_admin"
    Ví dụ Output: None (thêm DeviceAlert nếu cần)
    """
    template = SECURITY_ALERT_MESSAGES.get(flag)
    if template is None:
        return
    exists = (
        db.query(DeviceAlert.id)
        .filter(
            DeviceAlert.device_id == device.id,
            DeviceAlert.alert_type == flag,
            DeviceAlert.acknowledged == False,  # noqa: E712
        )
        .first()
    )
    if exists:
        return
    db.add(
        DeviceAlert(
            device_id=device.id,
            child_id=device.child_id,
            alert_type=flag,
            message=template.format(device=device.name),
            acknowledged=False,
        )
    )


# Agent
# Xử lý tín hiệu heartbeat định kỳ từ Agent:
# 1. Kiểm tra device_id khớp với token thiết bị (lệch trả 403).
# 2. Cập nhật last_seen_at theo UTC, tạo cảnh báo an ninh cho các security_flags gửi lên rồi commit.
# 3. Lấy phiên bản policy mới nhất, đối chiếu với policy_version của client và trả về HeartbeatResponse kèm pending_commands.
@router.post("/heartbeat/{device_id}", response_model=HeartbeatResponse)
def heartbeat(
    device_id: str,
    payload: HeartbeatRequest,
    db: Session = Depends(get_db),
    device: Device = Depends(get_current_device),
):
    """Cập nhật trạng thái online của thiết bị, báo bản policy mới và trả lệnh chờ.

    Ví dụ Input:
        device_id="dev-1", payload=HeartbeatRequest(policy_version=1)
    Ví dụ Output:
        HeartbeatResponse(server_policy_version=2, policy_update_available=True, ...)
    """
    if device.id != device_id:
        raise HTTPException(status_code=403, detail="Token không khớp thiết bị")

    now = datetime.now(timezone.utc)
    device.last_seen_at = now
    for flag in payload.security_flags:
        _raise_security_alert(db, device, flag)
    db.commit()

    latest = get_latest_policy(db, device_id)
    server_ver = latest.version if latest else 0
    return HeartbeatResponse(
        server_policy_version=server_ver,
        policy_update_available=(server_ver != payload.policy_version),
        server_utc=now.isoformat(),
        pending_commands=manager.pop_pending_commands(device_id),
    )


# Bảng ánh xạ mã lý do ngắt kết nối từ Agent sang thông điệp cảnh báo tiếng Việt.
_DISCONNECT_ALERT_MESSAGES = {
    "service_manager_stop": "Protection service was stopped from Windows Service Manager.",
    "max_restarts_exceeded": "Agent was terminated 3 times in a row and stopped auto-restarting.",
}


# Agent
# Ghi nhận sự kiện Agent ngắt kết nối tức thì:
# 1. Kiểm tra device_id khớp với token thiết bị (lệch trả 403) và ánh xạ reason sang thông điệp cảnh báo.
# 2. Đặt last_seen_at về None, tạo và flush DeviceAlert chưa xác nhận cho thiết bị.
# 3. Nếu tìm thấy hồ sơ Child tương ứng thì ghi thêm AuditLog với actor_role="agent", sau đó commit và trả về DisconnectResponse.
@router.post("/disconnect/{device_id}", response_model=DisconnectResponse)
def report_disconnect(
    device_id: str,
    payload: DisconnectRequest,
    request: Request,
    db: Session = Depends(get_db),
    device: Device = Depends(get_current_device),
):
    """Nhận tín hiệu ngắt kết nối tức thì từ Agent và tạo cảnh báo cho phụ huynh.

    Ví dụ Input:
        device_id="dev-1", payload=DisconnectRequest(reason="service_manager_stop")
    Ví dụ Output:
        DisconnectResponse(status="recorded", alert_id="alert-1")
    """
    if device.id != device_id:
        raise HTTPException(status_code=403, detail="Token không khớp thiết bị")

    reason = payload.reason.strip()
    summary = _DISCONNECT_ALERT_MESSAGES.get(reason, f"Agent disconnected ({reason}).")
    message = f"Device '{device.name}' disconnected: {summary}"

    device.last_seen_at = None
    alert = DeviceAlert(
        device_id=device.id,
        child_id=device.child_id,
        alert_type=reason,
        message=message,
        acknowledged=False,
    )
    db.add(alert)
    db.flush()

    child = db.query(Child).filter(Child.id == device.child_id).first()
    if child is not None:
        client_ip = request.client.host if request.client else "unknown"
        db.add(
            AuditLog(
                parent_id=child.parent_id,
                child_id=device.child_id,
                actor_role="agent",
                action=f"agent_disconnect:{reason}",
                ip_address=client_ip,
                new_value=payload.detail or reason,
            )
        )

    db.commit()
    return DisconnectResponse(status="recorded", alert_id=alert.id)
