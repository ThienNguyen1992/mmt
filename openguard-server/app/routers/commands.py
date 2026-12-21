"""Router WebSocket và API gửi lệnh khẩn cấp từ phụ huynh tới thiết bị Agent (/commands)."""

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from jwt import PyJWTError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.csrf import csrf_protect
from app.core.deps import get_current_parent
from app.core.helpers import get_client_ip, get_owned_device
from app.core.security import decode_access_token
from app.core.ws_manager import manager
from app.database import get_db
from app.models.audit import AuditLog
from app.models.device import Device
from app.models.parent import Parent

router = APIRouter(prefix="/commands", tags=["commands"])

# Tập hợp các loại lệnh khẩn cấp hợp lệ được phép đẩy xuống thiết bị Agent.
ALLOWED_EMERGENCY_COMMANDS = {"lock_now", "unlock", "add_minutes", "wipe_local_cache"}


# Bước 1: Lấy JWT từ header Authorization (Bearer) hoặc query param token
# Bước 2: Giải mã access token và kiểm tra type == "access"
# Bước 3: Truy vấn Device đang hoạt động khớp payload.sub trong DB.
def _authenticate_ws(websocket: WebSocket, db: Session) -> Device | None:
    """Xác thực JWT access token của Agent qua header Authorization hoặc query param.

    Ví dụ Input:
        websocket=WebSocket(headers={"authorization": "Bearer eyJ..."}), db=Session()
    Ví dụ Output:
        Device(id="dev-1", is_active=True) hoặc None nếu token không hợp lệ
    """
    auth_header = websocket.headers.get("authorization", "")
    token = auth_header.removeprefix("Bearer ").strip() if auth_header.startswith("Bearer ") else ""

    if not token:
        token = websocket.query_params.get("token", "")
    if not token:
        return None
    try:
        payload = decode_access_token(token)
    except PyJWTError:
        return None
    if payload.get("type") != "access":
        return None
    return (
        db.query(Device)
        .filter(Device.id == payload.get("sub"), Device.is_active == True)  # noqa: E712
        .first()
    )


# Agent
# Bước 1: Mở phiên DB tạm để xác thực WebSocket và đối chiếu device_id (đóng mã 4401 nếu thất bại)
# Bước 2: Đăng ký kết nối vào manager và xả các lệnh đang chờ
# Bước 3: Vòng lặp nhận JSON, phản hồi pong cho ping và ngắt kết nối khi client đóng.
@router.websocket("/ws/{device_id}")
async def websocket_endpoint(websocket: WebSocket, device_id: str):
    """Mở kênh WebSocket duy trì kết nối thời gian thực và trả lời ping/pong cho Agent.

    Ví dụ Input:
        websocket=WebSocket(), device_id="dev-1"
    Ví dụ Output:
        None (giữ kết nối WebSocket đến khi Agent ngắt hoặc đóng mã 4401 nếu lỗi xác thực)
    """
    db_provider = websocket.app.dependency_overrides.get(get_db, get_db)
    db_gen = db_provider()
    db = next(db_gen)
    try:
        device = _authenticate_ws(websocket, db)
    finally:
        try:
            next(db_gen)
        except StopIteration:
            pass

    if not device or device.id != device_id:
        await websocket.close(code=4401)
        return

    await manager.connect(device_id, websocket)
    await manager.flush_pending(device_id)
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(msg, dict) and msg.get("type") == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        await manager.disconnect(device_id, websocket)
    except Exception:
        await manager.disconnect(device_id, websocket)


# Web
# Bước 1: Kiểm tra thiết bị thuộc quyền sở hữu phụ huynh (404) và loại lệnh nằm trong ALLOWED_EMERGENCY_COMMANDS (422)
# Bước 2: Bổ sung minutes mặc định cho lệnh unlock, gắn issued_at và đẩy lệnh qua WebSocket hoặc xếp hàng
# Bước 3: Ghi AuditLog, commit và trả về trạng thái giao lệnh.
@router.post("/send/{device_id}", dependencies=[Depends(csrf_protect)])
async def send_emergency_command(
    device_id: str,
    command: dict,
    request: Request,
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Phụ huynh gửi lệnh khẩn cấp xuống thiết bị qua WebSocket và ghi AuditLog.

    Ví dụ Input:
        device_id="dev-1", command={"type": "lock_now"}, parent=Parent(id="p-1")
    Ví dụ Output:
        {"delivered": True, "command": {"type": "lock_now", "issued_at": "2026-..."}}
        (delivered=False nghĩa là lệnh đã được xếp hàng chờ thiết bị kết nối lại)
    """
    device = get_owned_device(db, device_id, parent.id)

    if command.get("type") not in ALLOWED_EMERGENCY_COMMANDS:
        raise HTTPException(status_code=422, detail="Loại lệnh khẩn không hợp lệ")

    if command.get("type") == "unlock" and not device.is_locked:
        raise HTTPException(
            status_code=409,
            detail="Thiết bị hiện không bị khóa (đang mở bình thường).",
        )
    if command.get("type") == "lock_now" and device.is_locked:
        raise HTTPException(
            status_code=409,
            detail="Thiết bị hiện đang bị khóa rồi.",
        )

    payload = dict(command)
    if payload.get("type") == "unlock" and "minutes" not in payload:
        payload["minutes"] = settings.unlock_default_extra_minutes
    payload["issued_at"] = datetime.now(timezone.utc).isoformat()
    # Thiết bị offline -> xếp hàng, giao qua WebSocket khi kết nối lại hoặc qua Heartbeat
    sent = await manager.enqueue_or_send_command(device_id, payload)
    if sent:
        if payload.get("type") == "lock_now":
            device.is_locked = True
        elif payload.get("type") == "unlock":
            device.is_locked = False

    ip = get_client_ip(request)
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=device.child_id,
            actor_role=parent.role,
            action="send_emergency_command",
            ip_address=ip,
            new_value=json.dumps(payload, ensure_ascii=False),
        )
    )
    db.commit()
    return {"delivered": sent, "command": payload}
