"""Router ghép đôi thiết bị Agent, làm mới/thu hồi token và tải gói cài đặt (/enroll)."""

import io
import ipaddress
import json
import re
import secrets
import zipfile
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.core.crypto import hash_device_secret
from app.core.csrf import csrf_protect
from app.core.deps import get_current_parent
from app.core.helpers import as_utc, get_client_ip, get_owned_child, get_owned_device
from app.core.rate_limit import limiter
from app.core.security import (
    generate_device_access_token,
    generate_enrollment_code,
    generate_refresh_token_raw,
    get_policy_keys,
    hash_refresh_token,
)
from app.database import get_db
from app.models.audit import AuditLog
from app.models.child import Child
from app.models.device import Device
from app.models.device_alert import DeviceAlert
from app.models.app_name import AppDisplayName
from app.models.enrollment import EnrollmentCode
from app.models.event import Event
from app.models.misc import RefreshToken
from app.models.parent import Parent
from app.schemas.enroll import (
    CreateEnrollmentCodeRequest,
    CreateEnrollmentCodeResponse,
    EnrollDeviceRequest,
    EnrollDeviceResponse,
    RefreshTokenRequest,
    RefreshTokenResponse,
)
from app.services.policy_service import (
    DEFAULT_QUOTA_WEEKDAY_MIN,
    DEFAULT_QUOTA_WEEKEND_MIN,
    ensure_initial_policy,
)

router = APIRouter(prefix="/enroll", tags=["enroll"])

# Hostname theo RFC 1123: các nhãn chữ/số/gạch ngang, ngăn cách bằng dấu chấm
_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$"
)


# Bước 1: Thử phân tích host như địa chỉ IPv4/IPv6
# Bước 2: Nếu không phải IP thì đối chiếu với biểu thức hostname RFC 1123.
def _is_safe_host(host: str) -> bool:
    """Chỉ chấp nhận IPv4/IPv6 hoặc hostname hợp lệ, chặn ký tự đặc biệt của cmd.exe.

    Ví dụ Input: host="192.168.1.10" -> True; host="x&calc" -> False
    Ví dụ Output: True
    """
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return bool(_HOSTNAME_RE.match(host))


# Web
# Bước 1: Kiểm tra xác nhận đồng ý (422) và quyền sở hữu hồ sơ trẻ (404)
# Bước 2: Tái sử dụng mã ghép đôi chưa dùng còn hạn nếu có
# Bước 3: Sinh mã 8 ký tự duy nhất, lưu EnrollmentCode cùng AuditLog và commit.
@router.post(
    "/create-code",
    response_model=CreateEnrollmentCodeResponse,
    dependencies=[Depends(csrf_protect)],
)
@limiter.limit("10/minute")
def create_enrollment_code(
    request: Request,
    payload: CreateEnrollmentCodeRequest,
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Sinh mã ghép đôi 8 ký tự dùng một lần cho thiết bị trẻ sau khi phụ huynh đồng ý.

    Ví dụ Input:
        payload=CreateEnrollmentCodeRequest(child_id="child-1", consent_confirmed=True)
    Ví dụ Output:
        CreateEnrollmentCodeResponse(code="AB12CD34", expires_at="2026-...")
    """
    if not payload.consent_confirmed:
        raise HTTPException(
            status_code=422,
            detail="Cần xác nhận sự đồng ý của phụ huynh (Nghị định 13/2023)",
        )

    child = get_owned_child(db, payload.child_id, parent.id)

    now = datetime.now(timezone.utc)
    existing = (
        db.query(EnrollmentCode)
        .filter(
            EnrollmentCode.parent_id == parent.id,
            EnrollmentCode.child_id == child.id,
            EnrollmentCode.used == False,  # noqa: E712
        )
        .order_by(EnrollmentCode.created_at.desc())
        .first()
    )
    if existing and as_utc(existing.expires_at) > now:
        return CreateEnrollmentCodeResponse(
            code=existing.code,
            expires_at=as_utc(existing.expires_at).isoformat(),
        )

    while True:
        code = generate_enrollment_code()
        exists = (
            db.query(EnrollmentCode.id)
            .filter(EnrollmentCode.code == code, EnrollmentCode.used == False)  # noqa: E712
            .first()
        )
        if not exists:
            break

    expires_at = now + timedelta(minutes=settings.enrollment_code_expire_minutes)
    ip = get_client_ip(request)
    db.add(
        EnrollmentCode(
            code=code,
            parent_id=parent.id,
            child_id=child.id,
            consent_confirmed=True,
            consent_ip=ip,
            expires_at=expires_at,
        )
    )
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=child.id,
            actor_role=parent.role,
            action="create_enrollment_code",
            ip_address=ip,
            new_value=f"code={code[:2]}******",
        )
    )
    db.commit()
    return CreateEnrollmentCodeResponse(code=code, expires_at=expires_at.isoformat())


# Agent
# Bước 1: Kiểm tra mã ghép đôi tồn tại (404), chưa dùng và còn hạn (410)
# Bước 2: Tái sử dụng Device cùng fingerprint (thu hồi refresh token cũ) hoặc tạo Device mới
# Bước 3: Đánh dấu mã đã dùng, sinh access_token và refresh_token, lưu DB và trả kèm public key.
@router.post("/device", response_model=EnrollDeviceResponse)
@limiter.limit("10/minute")
def enroll_device(
    request: Request,
    payload: EnrollDeviceRequest,
    db: Session = Depends(get_db),
):
    """Xác thực mã ghép đôi, tạo/tái sử dụng thiết bị và cấp cặp JWT + refresh token.

    Ví dụ Input:
        payload=EnrollDeviceRequest(code="AB12CD34", fingerprint="HW-FP-01", device_name="PC")
    Ví dụ Output:
        EnrollDeviceResponse(device_id="dev-1", child_id="child-1", access_token="...", ...)
    """
    enrollment = (
        db.query(EnrollmentCode).filter(EnrollmentCode.code == payload.code.strip().upper()).first()
    )
    if not enrollment:
        raise HTTPException(status_code=404, detail="Mã ghép đôi không tồn tại")
    if enrollment.used:
        raise HTTPException(status_code=410, detail="Mã ghép đôi đã được sử dụng")

    now = datetime.now(timezone.utc)
    if as_utc(enrollment.expires_at) < now:
        raise HTTPException(status_code=410, detail="Mã ghép đôi đã hết hạn")

    existing_devices = (
        db.query(Device)
        .filter(Device.child_id == enrollment.child_id, Device.is_active == True)  # noqa: E712
        .all()
    )
    device = next((d for d in existing_devices if d.fingerprint == payload.fingerprint), None)

    if device is not None:
        # Tái sử dụng thiết bị cũ cùng máy để tránh duplicate trên Dashboard khi cài lại nhiều lần
        if payload.device_name:
            device.name = payload.device_name
        device.last_seen_at = now
        db.query(RefreshToken).filter(
            RefreshToken.device_id == device.id,
            RefreshToken.revoked == False,  # noqa: E712
        ).update({"revoked": True})
    else:
        device = Device(
            child_id=enrollment.child_id,
            device_secret_hash=hash_device_secret(secrets.token_urlsafe(32)),
            name=payload.device_name or "Thiết bị Windows",
        )
        device.fingerprint = payload.fingerprint
        db.add(device)
        db.flush()

    enrollment.used = True
    enrollment.used_at = now
    device.enrolled_at = now  # báo cáo web/app của máy này chỉ tính từ lần cài này

    # Policy đầu tiên gắn với trẻ: máy mới nhận ngay 90/120 phút (hoặc chép từ máy khác của trẻ)
    child = db.query(Child).filter(Child.id == enrollment.child_id).first()
    created = ensure_initial_policy(db, device, child.age_group if child else None)
    if created is not None:
        initial_policy, source = created
        if source.startswith("copy:"):
            detail = "Chép chính sách đang dùng ở máy khác của trẻ"
        else:
            detail = (
                f"Chính sách mặc định độ tuổi {source.split(':', 1)[1]}: "
                f"Ngày thường {DEFAULT_QUOTA_WEEKDAY_MIN} phút, "
                f"Cuối tuần {DEFAULT_QUOTA_WEEKEND_MIN} phút"
            )
        db.add(
            AuditLog(
                parent_id=enrollment.parent_id,
                child_id=enrollment.child_id,
                actor_role="agent",
                action="create_initial_policy",
                ip_address=get_client_ip(request),
                new_value=f"{detail} (v{initial_policy.version}, máy {device.name})",
            )
        )

    access_token = generate_device_access_token(device.id)
    refresh_raw = generate_refresh_token_raw()
    db.add(
        RefreshToken(
            device_id=device.id,
            token_hash=hash_refresh_token(refresh_raw), # chỉ lưu hash không lưu raw nên không bị lộ
            expires_at=now + timedelta(days=settings.refresh_token_expire_days),
        )
    )
    db.commit()

    _, pub_pem = get_policy_keys()
    return EnrollDeviceResponse(
        device_id=device.id,
        child_id=enrollment.child_id,
        access_token=access_token,
        refresh_token=refresh_raw,
        policy_public_key_pem=pub_pem.decode("ascii"),
    )


# Agent
# Bước 1: Băm refresh_token và tìm bản ghi chưa bị thu hồi, còn hạn (nếu không hợp lệ thì kiểm tra thiết bị đã bị gỡ để gắn header X-Device-Revoked)
# Bước 2: Kiểm tra thiết bị vẫn đang hoạt động (401 nếu đã gỡ)
# Bước 3: Cấp và trả về JWT access_token mới.
@router.post("/refresh", response_model=RefreshTokenResponse)
@limiter.limit("20/minute")
def refresh_access_token(
    request: Request,
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
):
    """Cấp mới JWT access token cho Agent từ refresh token còn hiệu lực.

    Ví dụ Input:
        payload=RefreshTokenRequest(refresh_token="rt_raw_token")
    Ví dụ Output:
        RefreshTokenResponse(access_token="eyJ...")
    """
    token_hash = hash_refresh_token(payload.refresh_token)
    db_refresh = (
        db.query(RefreshToken)
        .filter(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked == False,  # noqa: E712
        )
        .first()
    )
    if not db_refresh or as_utc(db_refresh.expires_at) < datetime.now(timezone.utc):
        # Kiểm tra xem refresh token có thuộc về thiết bị đã bị xóa/thu hồi hay không
        # để Agent phân biệt giữa hết hạn bình thường và thiết bị bị gỡ khỏi hệ thống.
        revoked_row = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
        headers = None
        if revoked_row is not None:
            active_dev = (
                db.query(Device.id)
                .filter(Device.id == revoked_row.device_id, Device.is_active == True)  # noqa: E712
                .first()
            )
            if active_dev is None:
                headers = {"X-Device-Revoked": "1"}
        raise HTTPException(
            status_code=401,
            detail="Refresh token không hợp lệ hoặc hết hạn",
            headers=headers,
        )

    device = (
        db.query(Device)
        .filter(Device.id == db_refresh.device_id, Device.is_active == True)  # noqa: E712
        .first()
    )
    if not device:
        raise HTTPException(
            status_code=401,
            detail="Thiết bị đã bị gỡ",
            headers={"X-Device-Revoked": "1"},
        )

    return RefreshTokenResponse(access_token=generate_device_access_token(device.id))


# Web
# Bước 1: Tìm thiết bị thuộc quyền sở hữu của phụ huynh (404 nếu không thấy)
# Bước 2: Thu hồi toàn bộ RefreshToken, xác nhận các DeviceAlert đang mở và đặt device.is_active=False
# Bước 3: Xóa lịch sử web/app (Event) và tên hiển thị app của máy này để cài lại bắt đầu sạch.
# Bước 4: Ghi AuditLog revoke_device (kèm số sự kiện đã xóa), commit và trả thông báo.
@router.post("/revoke/{device_id}", dependencies=[Depends(csrf_protect)])
def revoke_device(
    device_id: str,
    request: Request,
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Vô hiệu hóa thiết bị và thu hồi toàn bộ refresh token liên quan.

    Ví dụ Input:
        device_id="dev-1", parent=Parent(id="p-1")
    Ví dụ Output:
        {"message": "Đã gỡ thiết bị và thu hồi toàn bộ token"}
    """
    device = get_owned_device(db, device_id, parent.id)

    db.query(RefreshToken).filter(RefreshToken.device_id == device_id).update({"revoked": True})
    db.query(DeviceAlert).filter(
        DeviceAlert.device_id == device_id,
        DeviceAlert.acknowledged == False,  # noqa: E712
    ).update({"acknowledged": True})  # ba mẹ đã đọc
    device.is_active = False

    # Lịch sử web/app chỉ của máy này (các máy khác của trẻ giữ nguyên) - cài lại bắt đầu trắng
    deleted_events = (
        db.query(Event).filter(Event.device_id == device_id).delete(synchronize_session=False)
    )
    db.query(AppDisplayName).filter(AppDisplayName.device_id == device_id).delete(
        synchronize_session=False
    )

    ip = get_client_ip(request)
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=device.child_id,
            actor_role=parent.role,
            action="revoke_device",
            ip_address=ip,
            new_value=f"device_id={device_id}; đã xóa {deleted_events} sự kiện web/app",
        )
    )
    db.commit()
    return {
        "message": "Đã gỡ thiết bị, thu hồi token và xóa lịch sử web/app của máy này",
        "deleted_events": deleted_events,
    }


# Web
# Bước 1: Xác thực target_host là IP/hostname hợp lệ (422 nếu sai) và lấy cổng server
# Bước 2: Tạo nội dung bootstrap JSON, các script cài đặt/gỡ bỏ Windows (.bat/.vbs) và README
# Bước 3: Đóng gói tất cả cùng file thực thi và chứng chỉ (nếu tồn tại) thành file ZIP trả về cho trình duyệt.
@router.get("/agent-bundle")
def download_agent_bundle(
    request: Request,
    server_host: str | None = Query(default=None, max_length=255),
    _parent: Parent = Depends(get_current_parent),
):
    """Đóng gói zip cài đặt Windows Service + Tray UI độc lập cho máy trẻ.

    Ví dụ Input:
        server_host="192.168.1.10"
    Ví dụ Output:
        Response(media_type="application/zip", content=b"PK...")
    """
    # Xác định địa chỉ server đích để nhúng vào bootstrap và script cài đặt.
    # Giá trị này được ghép vào setup.bat chạy quyền Administrator nên chỉ nhận IP/hostname.
    # Khi deploy online, Server tự biết tên miền công khai của mình (AGENT_SERVER_HOST) nên bỏ qua ô nhập.
    target_host = (
        settings.agent_server_host.strip()
        or (server_host or "").strip()
        or (request.url.hostname or "127.0.0.1")
    )
    if not _is_safe_host(target_host):
        raise HTTPException(
            status_code=422,
            detail="server_host phải là địa chỉ IP hoặc tên miền hợp lệ (vd 192.168.1.10)",
        )
    target_port = int(settings.agent_server_port or settings.server_port)
    public_ca = settings.agent_tls_mode == "public_ca"
    enroll_tls_flag = " --public-ca" if public_ca else ""

    ca_path = settings.resolve_path("./certs/ca.crt")
    srv_cert_path = settings.resolve_path(settings.tls_cert_path)
    dist_dir = settings.resolve_path(settings.agent_dist_dir)
    agent_exe_path = dist_dir / "OGKAgent.exe"
    tray_exe_path = dist_dir / "OGKAgentTray.exe"

    bootstrap_json = json.dumps(
        {
            "server_host": target_host,
            "server_port": target_port,
            "tls_mode": settings.agent_tls_mode,
        },
        indent=2,
    )
    # Đoạn kiểm tra quyền Administrator (dùng `net session`, chỉ chạy thành công khi Run as administrator)
    # để gắn vào đầu setup.bat / start.bat / uninstall.bat, tránh lỗi nửa chừng khi thao tác Program Files, Service, Registry.
    admin_guard_bat = (
        "net session >nul 2>&1\r\n"
        "if errorlevel 1 (\r\n"
        "  echo [ERROR] Administrator privileges are required!\r\n"
        '  echo Please close this window, right-click the file -^> "Run as administrator".\r\n'
        "  pause\r\n"
        "  exit /b 1\r\n"
        ")\r\n"
    )
    # Script setup.bat đóng gói trong file zip để phụ huynh chạy (Run as administrator) khi cài Agent lên máy trẻ:
    # 1. Kiểm tra quyền Admin (admin_guard_bat) và tắt/gỡ bản OGKAgent cũ (nếu có).
    # 2. Copy toàn bộ file cài đặt (EXE, certs, script) vào C:\Program Files\OpenGuardKids.
    # 3. Nhập mã ghép đôi 8 ký tự và chạy `OGKAgent.exe --enroll` kết nối tới target_host:target_port.
    # 4. Chạy `--setup-acl` siết quyền thư mục và `--install` cài đặt/khởi chạy Windows Service OGKAgent.
    # 5. Đăng ký Registry/Task Scheduler để tự bật Tray UI khi đăng nhập Windows và khởi chạy Tray ngay.
    setup_bat = (
        "@echo off\r\n"
        f"{admin_guard_bat}"
        'set "SRC_DIR=%~dp0"\r\n'
        'if "%SRC_DIR:~-1%"=="\\" set "SRC_DIR=%SRC_DIR:~0,-1%"\r\n'
        'set "INSTALL_DIR=%ProgramFiles%\\OpenGuardKids"\r\n'
        'cd /d "%SRC_DIR%"\r\n'
        'if not exist "OGKAgent.exe" (\r\n'
        "  echo OGKAgent.exe was not found in the extracted folder.\r\n"
        "  pause\r\n"
        "  exit /b 1\r\n"
        ")\r\n"
        "echo ============================================================\r\n"
        "echo   OpenGuard Kids - Setup Wizard\r\n"
        "echo ============================================================\r\n"
        "echo [1/6] [##--------] 15%% - Stopping existing service/process (if any)...\r\n"
        "taskkill /F /IM OGKAgentTray.exe >nul 2>&1\r\n"
        "sc stop OGKAgent >nul 2>&1\r\n"
        'if exist "%INSTALL_DIR%\\OGKAgent.exe" (\r\n'
        '  "%INSTALL_DIR%\\OGKAgent.exe" --uninstall >nul 2>&1\r\n'
        ")\r\n"
        "OGKAgent.exe --uninstall >nul 2>&1\r\n"
        "taskkill /F /IM OGKAgent.exe >nul 2>&1\r\n"
        "timeout /t 1 /nobreak >nul\r\n"
        'echo [2/6] [####------] 35%% - Copying installer files to "%INSTALL_DIR%"...\r\n'
        'if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"\r\n'
        'if not exist "%INSTALL_DIR%\\certs" mkdir "%INSTALL_DIR%\\certs"\r\n'
        'copy /Y "%SRC_DIR%\\OGKAgent.exe" "%INSTALL_DIR%\\OGKAgent.exe" >nul\r\n'
        "if errorlevel 1 (\r\n"
        '  echo Failed to copy OGKAgent.exe to "%INSTALL_DIR%".\r\n'
        "  pause\r\n"
        "  exit /b 1\r\n"
        ")\r\n"
        'if exist "%SRC_DIR%\\OGKAgentTray.exe" (\r\n'
        '  copy /Y "%SRC_DIR%\\OGKAgentTray.exe" "%INSTALL_DIR%\\OGKAgentTray.exe" >nul\r\n'
        ")\r\n"
        'copy /Y "%SRC_DIR%\\agent_bootstrap.json" "%INSTALL_DIR%\\agent_bootstrap.json" >nul\r\n'
        'copy /Y "%SRC_DIR%\\run_hidden.vbs" "%INSTALL_DIR%\\run_hidden.vbs" >nul\r\n'
        'copy /Y "%SRC_DIR%\\start_hidden.bat" "%INSTALL_DIR%\\start_hidden.bat" >nul\r\n'
        'copy /Y "%SRC_DIR%\\uninstall.bat" "%INSTALL_DIR%\\uninstall.bat" >nul\r\n'
        'if exist "%SRC_DIR%\\certs\\*" (\r\n'
        '  copy /Y "%SRC_DIR%\\certs\\*" "%INSTALL_DIR%\\certs\\" >nul\r\n'
        ")\r\n"
        'cd /d "%INSTALL_DIR%"\r\n'
        "echo [3/6] [#####-----] 50%% - Pairing device with Server...\r\n"
        'set /p CODE="Enter 8-character pairing code from Web Dashboard: "\r\n'
        f'OGKAgent.exe --enroll --code "%CODE%" --host {target_host} --port {target_port}{enroll_tls_flag}\r\n'
        "if errorlevel 1 (\r\n"
        "  echo Pairing failed! Please verify the code and server connection.\r\n"
        "  pause\r\n"
        "  exit /b 1\r\n"
        ")\r\n"
        "echo [4/6] [#######---] 70%% - Hardening folder permissions (ACL)...\r\n"
        "OGKAgent.exe --setup-acl\r\n"
        "echo [5/6] [########--] 85%% - Installing Windows Service OGKAgent...\r\n"
        "OGKAgent.exe --install\r\n"
        "if errorlevel 1 (\r\n"
        "  echo Windows Service installation failed! Run setup.bat as Administrator.\r\n"
        "  pause\r\n"
        "  exit /b 1\r\n"
        ")\r\n"
        "echo [6/6] [##########] 100%% - Configuring Windows startup and Tray UI...\r\n"
        'schtasks /Delete /TN "OpenGuardKids_Runtime" /F >nul 2>&1\r\n'
        'if exist "%INSTALL_DIR%\\OGKAgentTray.exe" (\r\n'
        '  reg add "HKLM\\Software\\Microsoft\\Windows\\CurrentVersion\\Run" '
        '/v OpenGuardKidsTray /t REG_SZ /d "\\"%INSTALL_DIR%\\OGKAgentTray.exe\\"" /f >nul 2>&1\r\n'
        '  schtasks /Create /TN "OpenGuardKids_Tray" '
        '/TR "\\"%INSTALL_DIR%\\OGKAgentTray.exe\\"" /SC ONLOGON /F >nul 2>&1\r\n'
        '  start "" "%INSTALL_DIR%\\OGKAgentTray.exe"\r\n'
        ") else (\r\n"
        '  schtasks /Create /TN "OpenGuardKids_Tray" '
        '/TR "wscript.exe \\"%INSTALL_DIR%\\run_hidden.vbs\\" --tray" /SC ONLOGON /F >nul 2>&1\r\n'
        '  wscript.exe "%INSTALL_DIR%\\run_hidden.vbs" --tray\r\n'
        ")\r\n"
        'echo Installed into "%INSTALL_DIR%" and started Windows Service + Tray UI!\r\n'
        "echo You can now delete this .zip file and downloaded folder.\r\n"
        "pause\r\n"
    )
    # Script VBScript run_hidden.vbs để chạy ngầm OGKAgent.exe (ví dụ `--tray`) với chế độ ẩn cửa sổ console (window style = 0),
    # dùng làm phương án dự phòng khi không có file OGKAgentTray.exe riêng.
    run_hidden_vbs = (
        'Set fso = CreateObject("Scripting.FileSystemObject")\r\n'
        "baseDir = fso.GetParentFolderName(WScript.ScriptFullName)\r\n"
        'Set sh = CreateObject("WScript.Shell")\r\n'
        "sh.CurrentDirectory = baseDir\r\n"
        'arg = ""\r\n'
        "If WScript.Arguments.Count > 0 Then arg = WScript.Arguments(0)\r\n"
        'sh.Run """" & baseDir & "\\OGKAgent.exe"" " & arg, 0, False\r\n'
    )
    # Script start_hidden.bat dùng để khởi động lại nhanh Windows Service OGKAgent và Tray UI (cần quyền Admin)
    # mà không phải cài đặt hay ghép đôi lại từ đầu.
    start_hidden_bat = (
        "@echo off\r\n"
        f"{admin_guard_bat}"
        'set "WORK_DIR=%~dp0"\r\n'
        'if exist "%ProgramFiles%\\OpenGuardKids\\OGKAgent.exe" (\r\n'
        '  set "WORK_DIR=%ProgramFiles%\\OpenGuardKids"\r\n'
        ")\r\n"
        'cd /d "%WORK_DIR%"\r\n'
        "sc start OGKAgent >nul 2>&1\r\n"
        "timeout /t 2 /nobreak >nul\r\n"
        "taskkill /F /IM OGKAgentTray.exe >nul 2>&1\r\n"
        'if exist "OGKAgentTray.exe" (\r\n'
        '  start "" "%WORK_DIR%\\OGKAgentTray.exe"\r\n'
        ") else (\r\n"
        '  wscript.exe "%WORK_DIR%\\run_hidden.vbs" --tray\r\n'
        ")\r\n"
    )
    # Script uninstall.bat dùng để gỡ cài đặt thủ công trên máy trẻ (Run as administrator):
    # 1. Tắt Tray UI (OGKAgentTray.exe).
    # 2. Dừng và gỡ bỏ Windows Service OGKAgent (`sc stop`, `OGKAgent.exe --uninstall`, `taskkill`).
    # 3. Xóa các mục tự khởi động cùng Windows trong Registry (`OpenGuardKidsTray`) và Task Scheduler.
    # 4. Xóa thư mục dữ liệu %ProgramData%\OpenGuardKids và hẹn xóa %ProgramFiles%\OpenGuardKids sau khi bat thoát.
    uninstall_bat = (
        "@echo off\r\n"
        f"{admin_guard_bat}"
        'set "WORK_DIR=%~dp0"\r\n'
        'if exist "%ProgramFiles%\\OpenGuardKids\\OGKAgent.exe" (\r\n'
        '  set "WORK_DIR=%ProgramFiles%\\OpenGuardKids"\r\n'
        ")\r\n"
        'cd /d "%WORK_DIR%"\r\n'
        "echo ============================================================\r\n"
        "echo   OpenGuard Kids - Uninstall\r\n"
        "echo ============================================================\r\n"
        "echo [1/5] [##--------] 20%% - Stopping Tray UI (OGKAgentTray)...\r\n"
        "taskkill /F /IM OGKAgentTray.exe >nul 2>&1\r\n"
        "echo [2/5] [####------] 40%% - Removing Windows Service OGKAgent...\r\n"
        "sc stop OGKAgent >nul 2>&1\r\n"
        "OGKAgent.exe --uninstall\r\n"
        "taskkill /F /IM OGKAgent.exe >nul 2>&1\r\n"
        # Service bị dừng đột ngột nên không kịp tự dọn: gỡ rule Firewall OpenGuardKids_* (chặn DNS 53,
        # DoT/DoH) và trả DNS về DHCP cho card đang trỏ về proxy 127.0.0.1 / ::1, nếu không máy mất mạng.
        "echo        Removing firewall rules and restoring DNS...\r\n"
        'powershell -NoProfile -ExecutionPolicy Bypass -Command "'
        "Get-NetFirewallRule -DisplayName 'OpenGuardKids_*' -ErrorAction SilentlyContinue"
        " | Remove-NetFirewallRule; "
        "Get-DnsClientServerAddress | Where-Object { $_.ServerAddresses -contains '127.0.0.1'"
        " -or $_.ServerAddresses -contains '::1' } | ForEach-Object"
        ' { Set-DnsClientServerAddress -InterfaceIndex $_.InterfaceIndex -ResetServerAddresses }"'
        " >nul 2>&1\r\n"
        "ipconfig /flushdns >nul 2>&1\r\n"
        "echo [3/5] [######----] 60%% - Removing Windows startup entries (Registry/Task)...\r\n"
        'reg delete "HKLM\\Software\\Microsoft\\Windows\\CurrentVersion\\Run" '
        "/v OpenGuardKidsTray /f >nul 2>&1\r\n"
        'schtasks /Delete /TN "OpenGuardKids_Tray" /F >nul 2>&1\r\n'
        'schtasks /Delete /TN "OpenGuardKids_Runtime" /F >nul 2>&1\r\n'
        "echo [4/5] [########--] 80%% - Removing local data folder...\r\n"
        'cd /d "%TEMP%"\r\n'
        "timeout /t 2 /nobreak >nul\r\n"
        'if exist "%ProgramData%\\OpenGuardKids" rmdir /S /Q "%ProgramData%\\OpenGuardKids" >nul 2>&1\r\n'
        "echo [5/5] [##########] 100%% - Uninstalled Windows Service, Tray UI and data!\r\n"
        "echo Press any key to finish removing C:\\Program Files\\OpenGuardKids...\r\n"
        "pause\r\n"
        'start "" /b cmd /c "ping -n 3 127.0.0.1 >nul & rmdir /S /Q "%ProgramFiles%\\OpenGuardKids" >nul 2>&1"\r\n'
        "exit /b 0\r\n"
    )
    # Nội dung file hướng dẫn README_INSTALL.txt đóng gói kèm trong file zip,
    # ghi rõ địa chỉ Target Server và 5 bước cài đặt / gỡ cài đặt Agent cho phụ huynh.
    readme_txt = (
        "OpenGuard Kids - Windows Service + Tray UI Installer (no Python required)\n"
        f"Target Server: https://{target_host}:{target_port}\n\n"
        "1. Extract all files from this ZIP into a temporary folder.\n"
        "2. Right-click setup.bat -> Run as administrator.\n"
        "3. Enter the 8-character pairing code from the Web Dashboard.\n"
        "   The installer copies files to C:\\Program Files\\OpenGuardKids, pairs the device,\n"
        "   hardens folder ACLs, installs Windows Service OGKAgent, and launches Tray UI.\n"
        "4. After setup completes, you can delete the downloaded ZIP and extracted folder.\n"
        "5. To uninstall, run uninstall.bat (Run as administrator).\n"
    )

    # Tạo bộ đệm nhị phân trong RAM để nén file .zip mà không cần ghi file tạm ra ổ cứng
    buf = io.BytesIO()
    # Mở luồng ghi file zip với thuật toán nén DEFLATE vào bộ đệm buf
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # Ghi cấu hình server_host / server_port ban đầu vào file agent_bootstrap.json trong zip
        zf.writestr("agent_bootstrap.json", bootstrap_json)

        # Ghi script cài đặt chính (chạy với quyền Admin) vào zip
        zf.writestr("setup.bat", setup_bat)

        # Ghi script bật lại nhanh service + Tray UI vào zip
        zf.writestr("start_hidden.bat", start_hidden_bat)

        # Ghi script gỡ cài đặt Agent khỏi máy trẻ vào zip
        zf.writestr("uninstall.bat", uninstall_bat)

        # Ghi VBScript chạy ẩn cửa sổ console (dự phòng khi không có OGKAgentTray.exe)
        zf.writestr("run_hidden.vbs", run_hidden_vbs)

        # Ghi file hướng dẫn cài đặt/gỡ bỏ cho phụ huynh
        zf.writestr("README_INSTALL.txt", readme_txt)

        # Nếu đã build sẵn OGKAgent.exe (Windows Service + CLI) thì copy vào zip
        # (lưu nguyên không nén: exe PyInstaller đã nén sẵn, nén lại chỉ tốn CPU của Server)
        if agent_exe_path.is_file():
            zf.write(agent_exe_path, arcname="OGKAgent.exe", compress_type=zipfile.ZIP_STORED)

        # Nếu đã build sẵn OGKAgentTray.exe (giao diện khay hệ thống) thì copy vào zip
        if tray_exe_path.is_file():
            zf.write(tray_exe_path, arcname="OGKAgentTray.exe", compress_type=zipfile.ZIP_STORED)

        # Chế độ public_ca không cần chứng chỉ tự ký: Agent xác thực bằng bộ CA công khai
        if not public_ca:
            # Đóng gói chứng chỉ Root CA công khai vào thư mục certs/ để Agent xác thực TLS
            if ca_path.is_file():
                zf.write(ca_path, arcname="certs/ca.crt")

            # Đóng gói chứng chỉ Server công khai vào certs/ để Agent kiểm tra Certificate Pinning
            if srv_cert_path.is_file():
                zf.write(srv_cert_path, arcname="certs/server.crt")

    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="OpenGuardKids-Agent-Setup.zip"'},
    )
