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
from app.models.enrollment import EnrollmentCode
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

router = APIRouter(prefix="/enroll", tags=["enroll"])


def _as_utc(dt: datetime) -> datetime:
    """Chuẩn hóa đối tượng datetime về múi giờ UTC nếu chưa có tzinfo.

    Ví dụ Input:
        dt=datetime(2026, 1, 1, 10, 30)
    Ví dụ Output:
        datetime(2026, 1, 1, 10, 30, tzinfo=timezone.utc)
    """
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


# Hostname theo RFC 1123: các nhãn chữ/số/gạch ngang, ngăn cách bằng dấu chấm
_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$"
)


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

    child = (
        db.query(Child).filter(Child.id == payload.child_id, Child.parent_id == parent.id).first()
    )
    if not child:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ trẻ thuộc tài khoản này")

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
    if existing and _as_utc(existing.expires_at) > now:
        return CreateEnrollmentCodeResponse(
            code=existing.code,
            expires_at=_as_utc(existing.expires_at).isoformat(),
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
    ip = request.client.host if request.client else "unknown"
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
    if _as_utc(enrollment.expires_at) < now:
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

    access_token = generate_device_access_token(device.id)
    refresh_raw = generate_refresh_token_raw()
    db.add(
        RefreshToken(
            device_id=device.id,
            token_hash=hash_refresh_token(refresh_raw),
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
    if not db_refresh or _as_utc(db_refresh.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Refresh token không hợp lệ hoặc hết hạn")

    device = (
        db.query(Device)
        .filter(Device.id == db_refresh.device_id, Device.is_active == True)  # noqa: E712
        .first()
    )
    if not device:
        raise HTTPException(status_code=401, detail="Thiết bị đã bị gỡ")

    return RefreshTokenResponse(access_token=generate_device_access_token(device.id))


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
    device = (
        db.query(Device)
        .join(Child)
        .filter(Device.id == device_id, Child.parent_id == parent.id)
        .first()
    )
    if not device:
        raise HTTPException(status_code=404, detail="Không tìm thấy thiết bị")

    db.query(RefreshToken).filter(RefreshToken.device_id == device_id).update({"revoked": True})
    device.is_active = False

    ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=device.child_id,
            actor_role=parent.role,
            action="revoke_device",
            ip_address=ip,
            new_value=f"device_id={device_id}",
        )
    )
    db.commit()
    return {"message": "Đã gỡ thiết bị và thu hồi toàn bộ token"}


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
    target_host = (server_host or "").strip() or (request.url.hostname or "127.0.0.1")
    if not _is_safe_host(target_host):
        raise HTTPException(
            status_code=422,
            detail="server_host phải là địa chỉ IP hoặc tên miền hợp lệ (vd 192.168.1.10)",
        )
    target_port = int(settings.server_port)

    ca_path = settings.resolve_path("./certs/ca.crt")
    srv_cert_path = settings.resolve_path(settings.tls_cert_path)
    agent_exe_path = settings.resolve_path("../openguard-agent/dist/OGKAgent.exe")
    tray_exe_path = settings.resolve_path("../openguard-agent/dist/OGKAgentTray.exe")

    bootstrap_json = json.dumps(
        {"server_host": target_host, "server_port": target_port},
        indent=2,
    )
    admin_guard_bat = (
        "net session >nul 2>&1\r\n"
        "if errorlevel 1 (\r\n"
        "  echo [ERROR] Administrator privileges are required!\r\n"
        '  echo Please close this window, right-click the file -^> "Run as administrator".\r\n'
        "  pause\r\n"
        "  exit /b 1\r\n"
        ")\r\n"
    )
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
        f"OGKAgent.exe --enroll --code %CODE% --host {target_host} --port {target_port}\r\n"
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
    run_hidden_vbs = (
        'Set fso = CreateObject("Scripting.FileSystemObject")\r\n'
        "baseDir = fso.GetParentFolderName(WScript.ScriptFullName)\r\n"
        'Set sh = CreateObject("WScript.Shell")\r\n'
        "sh.CurrentDirectory = baseDir\r\n"
        'arg = ""\r\n'
        "If WScript.Arguments.Count > 0 Then arg = WScript.Arguments(0)\r\n"
        'sh.Run """" & baseDir & "\\OGKAgent.exe"" " & arg, 0, False\r\n'
    )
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
        "echo [1/4] [###-------] 25%% - Stopping Tray UI (OGKAgentTray)...\r\n"
        "taskkill /F /IM OGKAgentTray.exe >nul 2>&1\r\n"
        "echo [2/4] [#####-----] 50%% - Removing Windows Service OGKAgent...\r\n"
        "sc stop OGKAgent >nul 2>&1\r\n"
        "OGKAgent.exe --uninstall\r\n"
        "taskkill /F /IM OGKAgent.exe >nul 2>&1\r\n"
        "echo [3/4] [########--] 75%% - Removing Windows startup entries (Registry/Task)...\r\n"
        'reg delete "HKLM\\Software\\Microsoft\\Windows\\CurrentVersion\\Run" '
        "/v OpenGuardKidsTray /f >nul 2>&1\r\n"
        'schtasks /Delete /TN "OpenGuardKids_Tray" /F >nul 2>&1\r\n'
        'schtasks /Delete /TN "OpenGuardKids_Runtime" /F >nul 2>&1\r\n'
        "echo [4/4] [##########] 100%% - Uninstalled Windows Service OGKAgent and Tray UI!\r\n"
        "pause\r\n"
    )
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

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("agent_bootstrap.json", bootstrap_json)
        zf.writestr("setup.bat", setup_bat)
        zf.writestr("start_hidden.bat", start_hidden_bat)
        zf.writestr("uninstall.bat", uninstall_bat)
        zf.writestr("run_hidden.vbs", run_hidden_vbs)
        zf.writestr("README_INSTALL.txt", readme_txt)
        if agent_exe_path.is_file():
            zf.write(agent_exe_path, arcname="OGKAgent.exe")
        if tray_exe_path.is_file():
            zf.write(tray_exe_path, arcname="OGKAgentTray.exe")
        if ca_path.is_file():
            zf.write(ca_path, arcname="certs/ca.crt")
        if srv_cert_path.is_file():
            zf.write(srv_cert_path, arcname="certs/server.crt")

    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="OpenGuardKids-Agent-Setup.zip"'},
    )
