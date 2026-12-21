"""Điểm khởi chạy ứng dụng FastAPI OpenGuard Kids API, gắn router và vòng đời nền."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

import app.models  # noqa: F401 (ensure models registered on Base.metadata)
from app.config import settings
from app.core.rate_limit import limiter
from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.models.parent import Parent
from app.routers import (
    admin,
    audit,
    auth,
    commands,
    dashboard,
    enroll,
    events,
    policy,
    privacy,
    reports,
    requests,
    rewards,
)
from app.services.retention_service import run_retention_loop


def ensure_default_admin() -> None:
    """Tạo tài khoản admin mặc định từ biến môi trường nếu chưa tồn tại."""
    email = (settings.admin_email or "").strip()
    password = settings.admin_password or ""
    if not email or not password:
        return
    with SessionLocal() as db:
        existing = db.query(Parent).filter(Parent.email == email).first()
        if existing is None:
            db.add(
                Parent(
                    email=email,
                    password_hash=hash_password(password),
                    role="admin",
                )
            )
            db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Quản lý vòng đời khởi tạo bảng CSDL và tác vụ nền dọn dẹp dữ liệu quá hạn.

    Ví dụ Input: app=FastAPI(title="OpenGuard Kids API")
    Ví dụ Output: AsyncContextManager chạy trong suốt thời gian server hoạt động
    """
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(child_requests)").fetchall()]
        if cols and "requested_date" not in cols:
            conn.exec_driver_sql("ALTER TABLE child_requests ADD COLUMN requested_date VARCHAR(10)")
        parent_cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(parents)").fetchall()]
        if parent_cols:
            if "totp_secret_enc" not in parent_cols:
                conn.exec_driver_sql("ALTER TABLE parents ADD COLUMN totp_secret_enc TEXT")
            if "totp_enabled" not in parent_cols:
                conn.exec_driver_sql(
                    "ALTER TABLE parents ADD COLUMN totp_enabled BOOLEAN NOT NULL DEFAULT 0"
                )
            if "totp_backup_hashes_json" not in parent_cols:
                conn.exec_driver_sql("ALTER TABLE parents ADD COLUMN totp_backup_hashes_json TEXT")
            if "must_change_password" not in parent_cols:
                conn.exec_driver_sql(
                    "ALTER TABLE parents ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT 0"
                )
        device_cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(devices)").fetchall()]
        if device_cols:
            if "enrolled_at" not in device_cols:
                conn.exec_driver_sql("ALTER TABLE devices ADD COLUMN enrolled_at DATETIME")
            if "is_locked" not in device_cols:
                conn.exec_driver_sql(
                    "ALTER TABLE devices ADD COLUMN is_locked BOOLEAN NOT NULL DEFAULT 0"
                )
        reward_cols = [
            row[1] for row in conn.exec_driver_sql("PRAGMA table_info(reward_tasks)").fetchall()
        ]
        if reward_cols and "deleted_at" not in reward_cols:
            conn.exec_driver_sql("ALTER TABLE reward_tasks ADD COLUMN deleted_at DATETIME")
        alert_cols = [
            row[1] for row in conn.exec_driver_sql("PRAGMA table_info(device_alerts)").fetchall()
        ]
        if alert_cols:
            if "occurrences" not in alert_cols:
                conn.exec_driver_sql(
                    "ALTER TABLE device_alerts ADD COLUMN occurrences INTEGER NOT NULL DEFAULT 1"
                )
            if "last_occurred_at" not in alert_cols:
                conn.exec_driver_sql("ALTER TABLE device_alerts ADD COLUMN last_occurred_at DATETIME")
            if "reconnected_at" not in alert_cols:
                conn.exec_driver_sql("ALTER TABLE device_alerts ADD COLUMN reconnected_at DATETIME")
            if "detail_json" not in alert_cols:
                conn.exec_driver_sql("ALTER TABLE device_alerts ADD COLUMN detail_json TEXT")
    ensure_default_admin()
    stop_event = asyncio.Event()
    retention_task = asyncio.create_task(run_retention_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        retention_task.cancel()
        try:
            await retention_task
        except asyncio.CancelledError:
            pass


# Khởi tạo ứng dụng FastAPI chính và cấu hình giới hạn tần suất (rate limiting)
app = FastAPI(title="OpenGuard Kids API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Authorization"],
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Đăng ký các nhóm API router nghiệp vụ của hệ thống
app.include_router(admin.router)
app.include_router(auth.router)
app.include_router(enroll.router)
app.include_router(events.router)
app.include_router(policy.router)
app.include_router(commands.router)
app.include_router(dashboard.router)
app.include_router(reports.router)
app.include_router(requests.router)
app.include_router(rewards.router)
app.include_router(audit.router)
app.include_router(privacy.router)


@app.get("/health")
def health():
    """Kiểm tra nhanh tình trạng hoạt động (healthcheck) của máy chủ API.

    Ví dụ Input: GET /health
    Ví dụ Output: {"status": "ok"}
    """
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8443,
        ssl_keyfile="certs/server.key",
        ssl_certfile="certs/server.crt",
        reload=True,
    )
