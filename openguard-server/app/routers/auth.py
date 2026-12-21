"""Router xác thực phiên đăng nhập phụ huynh và chế độ xem cho trẻ (/auth)."""

import base64
import io
import json
from datetime import datetime, timedelta, timezone

import jwt
import pyotp
import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.core.crypto import decrypt_aes_gcm, encrypt_aes_gcm
from app.core.csrf import csrf_protect, generate_csrf_token
from app.core.dashboard_auth import SESSION_COOKIE_NAME
from app.core.deps import get_current_parent, get_current_session
from app.core.helpers import as_utc_optional, get_client_ip, get_owned_child
from app.core.rate_limit import limiter
from app.core.security import (
    decode_totp_challenge_token,
    generate_backup_codes,
    generate_enrollment_code,
    generate_session_token,
    generate_totp_challenge_token,
    hash_backup_code,
    hash_password,
    verify_password,
)
from app.database import get_db
from app.models.audit import AuditLog
from app.models.misc import ChildViewCode
from app.models.misc import Session as SessionModel
from app.models.parent import Parent
from app.schemas.auth import (
    ChangePasswordRequest,
    ChildLoginRequest,
    ChildViewCodeRequest,
    LoginRequest,
    TotpCodeRequest,
    TotpDisableRequest,
    TotpVerifyLoginRequest,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# Bước 1: Gắn cookie SESSION_COOKIE_NAME chứa session_token vào response với cờ httponly, secure, samesite="lax" và max_age theo cấu hình.
def _set_session_cookie(response: Response, session_token: str) -> None:
    """Gắn cookie phiên đăng nhập HttpOnly vào HTTP response.

    Ví dụ Input:
        response=Response(), session_token="tok_abc123"
    Ví dụ Output:
        None (response được gắn header Set-Cookie với SESSION_COOKIE_NAME)
    """
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.session_expire_hours * 3600,
    )


def _issue_session(
    db: Session,
    response: Response,
    *,
    parent_id: str,
    role: str,
    child_id: str | None = None,
    now: datetime | None = None,
) -> str:
    """Tạo SessionModel mới, gắn cookie HttpOnly và trả về CSRF token (chưa commit)."""
    current = now or datetime.now(timezone.utc)
    session_token = generate_session_token()
    db.add(
        SessionModel(
            parent_id=parent_id,
            child_id=child_id,
            role=role,
            session_token=session_token,
            expires_at=current + timedelta(hours=settings.session_expire_hours),
        )
    )
    _set_session_cookie(response, session_token)
    return generate_csrf_token(session_token)


# Bước 1: Tăng failed_login_count lên 1
# Bước 2: Nếu đạt ngưỡng login_max_attempts thì đặt locked_until theo login_lockout_minutes
# Bước 3: Commit thay đổi vào DB.
def _register_failed_attempt(parent: Parent, db: Session) -> None:
    """Tăng bộ đếm đăng nhập sai và khóa tạm tài khoản nếu vượt ngưỡng cho phép.

    Ví dụ Input:
        parent=Parent(id="p-1", failed_login_count=4), db=Session()
    Ví dụ Output:
        None (cập nhật failed_login_count và locked_until trong DB)
    """
    parent.failed_login_count = (parent.failed_login_count or 0) + 1
    if parent.failed_login_count >= settings.login_max_attempts:
        parent.locked_until = datetime.now(timezone.utc) + timedelta(
            minutes=settings.login_lockout_minutes
        )
    db.commit()

# Web
# Bước 1: Tìm tài khoản theo email và kiểm tra trạng thái khóa tạm thời (trả 423 nếu còn hiệu lực)
# Bước 2: Xác minh mật khẩu (nếu sai thì tăng bộ đếm lỗi và trả 401)
# Bước 3: Reset bộ đếm lỗi, tạo SessionModel mới, gắn cookie phiên và trả về csrf_token.
@router.post("/login")
@limiter.limit("10/minute")
def login(
    request: Request,
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """Xác thực thông tin đăng nhập phụ huynh, tạo session và cấp CSRF token.

    Ví dụ Input:
        payload=LoginRequest(email="parent@example.com", password="Secret123!")
    Ví dụ Output:
        {"message": "Đăng nhập thành công", "parent_id": "p-1", "role": "parent", ...}
    """
    now = datetime.now(timezone.utc)
    parent = db.query(Parent).filter(Parent.email == payload.email).first()

    locked_until = as_utc_optional(parent.locked_until) if parent else None
    if parent and locked_until and locked_until > now:
        remaining = int((locked_until - now).total_seconds() // 60) + 1
        raise HTTPException(
            status_code=423,
            detail=f"Tài khoản đang bị khóa tạm thời. Thử lại sau {remaining} phút.",
        )

    if not parent or not verify_password(payload.password, parent.password_hash):
        if parent:
            _register_failed_attempt(parent, db)
        raise HTTPException(status_code=401, detail="Email hoặc mật khẩu không đúng")

    parent.failed_login_count = 0
    parent.locked_until = None
    db.commit()

    if parent.totp_enabled and parent.totp_secret_enc:
        return {
            "requires_totp": True,
            "challenge_token": generate_totp_challenge_token(parent.id),
            "message": "Vui lòng nhập mã xác thực 2FA",
        }

    csrf_token = _issue_session(
        db, response, parent_id=parent.id, role=parent.role, now=now
    )
    db.commit()
    return {
        "message": "Đăng nhập thành công",
        "parent_id": parent.id,
        "role": parent.role,
        "must_change_password": bool(parent.must_change_password),
        "csrf_token": csrf_token,
    }


# Web
# Bước 1: Đánh dấu db_session.revoked = True và commit
# Bước 2: Xóa cookie SESSION_COOKIE_NAME khỏi response và trả thông báo đã đăng xuất.
@router.post("/logout", dependencies=[Depends(csrf_protect)])
def logout(
    response: Response,
    db: Session = Depends(get_db),
    db_session: SessionModel = Depends(get_current_session),
):
    """Thu hồi phiên hiện tại trong DB và xóa cookie phiên khỏi trình duyệt.

    Ví dụ Input:
        db_session=SessionModel(id="s-1", revoked=False)
    Ví dụ Output:
        {"message": "Đã đăng xuất"}
    """
    db_session.revoked = True
    db.commit()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return {"message": "Đã đăng xuất"}


def _verify_totp_or_backup(parent: Parent, otp_code: str, db: Session) -> bool:
    """Xác minh mã TOTP 6 số hoặc tiêu thụ 1 mã khôi phục dự phòng."""
    clean = (otp_code or "").strip().replace("-", "").replace(" ", "").upper()
    if not clean or not parent.totp_secret_enc:
        return False

    secret = decrypt_aes_gcm(parent.totp_secret_enc)
    if clean.isdigit() and len(clean) == 6 and pyotp.TOTP(secret).verify(clean, valid_window=1):
        return True

    if parent.totp_backup_hashes_json:
        try:
            hashes: list[str] = json.loads(parent.totp_backup_hashes_json)
        except (TypeError, ValueError):
            hashes = []
        candidate_hash = hash_backup_code(clean)
        if candidate_hash in hashes:
            hashes.remove(candidate_hash)
            parent.totp_backup_hashes_json = json.dumps(hashes)
            db.flush()
            return True
    return False


@router.post("/login/totp")
@limiter.limit("10/minute")
def verify_totp_login(
    request: Request,
    payload: TotpVerifyLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """Bước 2 đăng nhập khi phụ huynh bật 2FA: kiểm tra mã OTP hoặc backup code."""
    try:
        parent_id = decode_totp_challenge_token(payload.challenge_token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=401, detail="Phiên xác thực 2FA đã hết hạn, vui lòng đăng nhập lại"
        ) from exc

    now = datetime.now(timezone.utc)
    parent = db.query(Parent).filter(Parent.id == parent_id).first()
    if not parent or not parent.totp_enabled:
        raise HTTPException(status_code=401, detail="Tài khoản không hợp lệ")

    locked_until = as_utc_optional(parent.locked_until)
    if locked_until and locked_until > now:
        remaining = int((locked_until - now).total_seconds() // 60) + 1
        raise HTTPException(
            status_code=423,
            detail=f"Tài khoản đang bị khóa tạm thời. Thử lại sau {remaining} phút.",
        )

    if not _verify_totp_or_backup(parent, payload.otp_code, db):
        _register_failed_attempt(parent, db)
        raise HTTPException(status_code=401, detail="Mã OTP 2FA không đúng")

    parent.failed_login_count = 0
    parent.locked_until = None
    csrf_token = _issue_session(
        db, response, parent_id=parent.id, role=parent.role, now=now
    )
    db.commit()
    return {
        "message": "Đăng nhập thành công",
        "parent_id": parent.id,
        "role": parent.role,
        "must_change_password": bool(parent.must_change_password),
        "csrf_token": csrf_token,
    }


# Web
# Bước 1: Xác định tài khoản từ phiên hiện tại (chỉ parent/admin, trẻ child-view bị từ chối 403)
# Bước 2: Kiểm tra mật khẩu hiện tại (sai thì tính vào bộ đếm khóa tạm và trả 401) và mật khẩu mới phải khác
# Bước 3: Băm mật khẩu mới, tắt cờ must_change_password, thu hồi các phiên khác, ghi AuditLog.
@router.post("/change-password", dependencies=[Depends(csrf_protect)])
@limiter.limit("10/minute")
def change_password(
    request: Request,
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    db_session: SessionModel = Depends(get_current_session),
):
    """Đổi mật khẩu cho tài khoản đang đăng nhập; bắt buộc ở lần đăng nhập đầu của phụ huynh.

    Ví dụ Input:
        payload=ChangePasswordRequest(current_password="MatKhauTam123!", new_password="MatKhauMoi456!")
    Ví dụ Output:
        {"message": "Đã đổi mật khẩu", "must_change_password": False}
    """
    if db_session.role not in ("parent", "admin"):
        raise HTTPException(status_code=403, detail="Không có quyền đổi mật khẩu")
    parent = db.query(Parent).filter(Parent.id == db_session.parent_id).first()
    if not parent:
        raise HTTPException(status_code=401, detail="Tài khoản không tồn tại")

    locked_until = as_utc_optional(parent.locked_until)
    now = datetime.now(timezone.utc)
    if locked_until and locked_until > now:
        remaining = int((locked_until - now).total_seconds() // 60) + 1
        raise HTTPException(
            status_code=423,
            detail=f"Tài khoản đang bị khóa tạm thời. Thử lại sau {remaining} phút.",
        )
    if not verify_password(payload.current_password, parent.password_hash):
        _register_failed_attempt(parent, db)
        raise HTTPException(status_code=401, detail="Mật khẩu hiện tại không đúng")
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=422, detail="Mật khẩu mới phải khác mật khẩu hiện tại")

    was_temporary = bool(parent.must_change_password)
    parent.password_hash = hash_password(payload.new_password)
    parent.must_change_password = False
    parent.failed_login_count = 0
    parent.locked_until = None
    # Đăng xuất mọi phiên khác của tài khoản này (giữ lại phiên đang dùng)
    db.query(SessionModel).filter(
        SessionModel.parent_id == parent.id,
        SessionModel.role == db_session.role,
        SessionModel.id != db_session.id,
        SessionModel.revoked == False,  # noqa: E712
    ).update({"revoked": True}, synchronize_session=False)
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=None,
            actor_role=db_session.role,
            action="change_password",
            ip_address=get_client_ip(request),
            old_value=f"must_change_password={str(was_temporary).lower()}",
            new_value="must_change_password=false",
        )
    )
    db.commit()
    return {"message": "Đã đổi mật khẩu", "must_change_password": False}


@router.get("/totp/status")
def get_totp_status(parent: Parent = Depends(get_current_parent)):
    """Trả về trạng thái bật/tắt 2FA TOTP của phụ huynh hiện tại."""
    return {"totp_enabled": bool(parent.totp_enabled)}


@router.post("/totp/setup", dependencies=[Depends(csrf_protect)])
def setup_totp(
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Sinh khóa bí mật TOTP mới (mã hóa AES-GCM) kèm QR SVG để phụ huynh quét."""
    if parent.totp_enabled:
        raise HTTPException(status_code=409, detail="TOTP 2FA đã được kích hoạt trước đó")

    secret = pyotp.random_base32()
    parent.totp_secret_enc = encrypt_aes_gcm(secret)
    db.commit()

    otpauth_uri = pyotp.TOTP(secret).provisioning_uri(
        name=parent.email,
        issuer_name="OpenGuard Kids",
    )
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(otpauth_uri)
    qr.make(fit=True)
    svg_img = qr.make_image(image_factory=qrcode.image.svg.SvgPathFillImage)
    buf = io.BytesIO()
    svg_img.save(buf)
    svg_bytes = buf.getvalue().replace(b"<path ", b'<path shape-rendering="crispEdges" ')
    qr_b64 = base64.b64encode(svg_bytes).decode("ascii")
    return {
        "secret": secret,
        "otpauth_uri": otpauth_uri,
        "qr_data_url": f"data:image/svg+xml;base64,{qr_b64}",
    }


@router.post("/totp/enable", dependencies=[Depends(csrf_protect)])
def enable_totp(
    request: Request,
    payload: TotpCodeRequest,
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Xác minh mã OTP đầu tiên để chính thức kích hoạt 2FA và cấp 8 mã khôi phục."""
    if not parent.totp_secret_enc:
        raise HTTPException(status_code=400, detail="Chưa khởi tạo thiết lập TOTP")
    if parent.totp_enabled:
        raise HTTPException(status_code=409, detail="TOTP 2FA đã được kích hoạt")

    clean_code = (payload.otp_code or "").strip().replace(" ", "")
    secret = decrypt_aes_gcm(parent.totp_secret_enc)
    if not (clean_code.isdigit() and len(clean_code) == 6 and pyotp.TOTP(secret).verify(clean_code, valid_window=1)):
        raise HTTPException(status_code=400, detail="Mã OTP 6 số không đúng")

    backup_codes = generate_backup_codes(8)
    parent.totp_enabled = True
    parent.totp_backup_hashes_json = json.dumps([hash_backup_code(c) for c in backup_codes])
    ip = get_client_ip(request)
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=None,
            actor_role=parent.role,
            action="enable_totp",
            ip_address=ip,
            old_value="totp_enabled=false",
            new_value="totp_enabled=true",
        )
    )
    db.commit()
    return {"totp_enabled": True, "backup_codes": backup_codes}


@router.post("/totp/disable", dependencies=[Depends(csrf_protect)])
def disable_totp(
    request: Request,
    payload: TotpDisableRequest,
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Tắt TOTP 2FA sau khi xác thực lại mật khẩu và mã OTP (hoặc backup code)."""
    if not parent.totp_enabled:
        raise HTTPException(status_code=400, detail="TOTP 2FA chưa được bật")
    if not verify_password(payload.password, parent.password_hash):
        raise HTTPException(status_code=401, detail="Mật khẩu không đúng")
    if not _verify_totp_or_backup(parent, payload.otp_code, db):
        raise HTTPException(status_code=401, detail="Mã OTP 2FA không đúng")

    parent.totp_enabled = False
    parent.totp_secret_enc = None
    parent.totp_backup_hashes_json = None
    ip = get_client_ip(request)
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=None,
            actor_role=parent.role,
            action="disable_totp",
            ip_address=ip,
            old_value="totp_enabled=true",
            new_value="totp_enabled=false",
        )
    )
    db.commit()
    return {"totp_enabled": False}


# Web (Parent -> Child-view code)
# Tạo mã 8 ký tự có hạn 10 phút để trẻ đăng nhập phiên Web chỉ đọc (role="child-view").
@router.post("/child-view-code", dependencies=[Depends(csrf_protect)])
@limiter.limit("10/minute")
def create_child_view_code(
    request: Request,
    payload: ChildViewCodeRequest,
    db: Session = Depends(get_db),
    parent: Parent = Depends(get_current_parent),
):
    """Phụ huynh tạo mã 8 ký tự (hạn 10 phút, dùng 1 lần) cho trẻ vào chế độ child-view."""
    child = get_owned_child(db, payload.child_id, parent.id)

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=10)
    code = generate_enrollment_code(8)
    while db.query(ChildViewCode.id).filter(ChildViewCode.code == code).first():
        code = generate_enrollment_code(8)

    db.add(
        ChildViewCode(
            code=code,
            parent_id=parent.id,
            child_id=child.id,
            expires_at=expires_at,
        )
    )
    client_ip = get_client_ip(request)
    db.add(
        AuditLog(
            parent_id=parent.id,
            child_id=child.id,
            actor_role=parent.role,
            action="create_child_view_code",
            ip_address=client_ip,
            new_value=f"expires_at={expires_at.isoformat()}",
        )
    )
    db.commit()
    return {
        "code": code,
        "child_id": child.id,
        "child_name": child.name,
        "expires_at": expires_at.isoformat(),
    }


# Web (Child-view login)
# Đổi mã 8 ký tự lấy phiên cookie thực sự mang role="child-view" và gắn chặt child_id.
@router.post("/child-login")
@limiter.limit("10/minute")
def child_login(
    request: Request,
    payload: ChildLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """Đăng nhập phiên Web chỉ đọc (role='child-view') bằng mã 8 ký tự do phụ huynh cấp."""
    clean_code = (payload.code or "").strip().upper()
    if not clean_code:
        raise HTTPException(status_code=401, detail="Mã đăng nhập không hợp lệ")

    row = db.query(ChildViewCode).filter(ChildViewCode.code == clean_code).first()
    now = datetime.now(timezone.utc)
    exp = as_utc_optional(row.expires_at) if row else None
    if not row or row.used or (exp is not None and exp < now):
        raise HTTPException(status_code=401, detail="Mã chế độ trẻ em không hợp lệ hoặc đã hết hạn")

    row.used = True
    csrf_token = _issue_session(
        db,
        response,
        parent_id=row.parent_id,
        role="child-view",
        child_id=row.child_id,
        now=now,
    )
    client_ip = get_client_ip(request)
    db.add(
        AuditLog(
            parent_id=row.parent_id,
            child_id=row.child_id,
            actor_role="child-view",
            action="enable_child_view",
            ip_address=client_ip,
            new_value="session_role=child-view",
        )
    )
    db.commit()
    return {
        "message": "Đã đăng nhập Chế độ Trẻ em",
        "parent_id": row.parent_id,
        "child_id": row.child_id,
        "role": "child-view",
        "csrf_token": csrf_token,
    }
