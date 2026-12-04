# Hướng dẫn Chạy Demo — OpenGuard Kids (OGK-088)

Tài liệu hướng dẫn khởi tạo chứng chỉ TLS, seed dữ liệu mẫu đầy đủ cho Dashboard và chạy Server + Agent + Tray UI cục bộ hoặc trong mạng LAN.

---

## 1. Chuẩn bị Chứng chỉ TLS cho Server (`8443`)

```powershell
cd openguard-server
.\.venv\Scripts\python.exe scripts\generate_lab_certs.py
```

Kết quả sinh ra `certs/ca.crt`, `certs/server.crt`, `certs/server.key`.

---

## 2. Seed Dữ liệu Mẫu 7 Ngày (Idempotent)

```powershell
cd openguard-server
.\.venv\Scripts\python.exe scripts\seed_demo_data.py
```

Script tạo sẵn:
- **Phụ huynh demo:** `phuhuynh.demo@openguard.local` / `DemoPassword123!`
- **2 hồ sơ trẻ (AES-GCM):** `Bé An` (`6-11`), `Bé Minh` (`12-15`)
- **2 thiết bị & Policy ký Ed25519**
- **Lịch sử 7 ngày `Event`** (`app_start`, `app_stop`, `domain_query`, `blocked_app`, `blocked_domain`, `quota_warning`, `unlock_request`, `override_granted`)
- **2 bản ghi `AuditLog`** & **1 `ChildRequest` chờ duyệt (`vio.edu.vn`)**

---

## 3. Chạy Server HTTPS + WebSocket

**Cách A — Trực tiếp bằng Uvicorn TLS:**
```powershell
cd openguard-server
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8443 --ssl-certfile certs\server.crt --ssl-keyfile certs\server.key
```

**Cách B — Docker Compose (non-root container `openguard`):**
```powershell
cd openguard-server
docker compose -f deploy\docker-compose.yml up --build -d
```

Truy cập Dashboard tại: `https://localhost:8443/dashboard/login`

---

## 4. Chạy Agent & Tray UI (Windows Admin Console)

```powershell
cd openguard-agent
.\.venv\Scripts\python.exe -m agent.service.windows_service console
```

Trong cửa sổ terminal phiên người dùng khác, chạy Tray UI:
```powershell
cd openguard-agent
.\.venv\Scripts\python.exe -m agent.tray.tray_app
```
