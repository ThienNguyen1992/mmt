# 00 — Cấu trúc Thư mục & Ý nghĩa Từng Tệp (`OpenGuard Kids`)

Tài liệu tổng hợp cấu trúc thư mục toàn dự án **OpenGuard Kids** và giải thích vai trò của từng tệp nguồn trong **Server (`openguard-server`)**, **Agent (`openguard-agent`)**, và **Web (`openguard-web`)**.

> Xem thêm bản chi tiết riêng từng phân hệ tại:
> - [openguard-server/FOLDER_STRUCTURE.md](../openguard-server/FOLDER_STRUCTURE.md)
> - [openguard-agent/FOLDER_STRUCTURE.md](../openguard-agent/FOLDER_STRUCTURE.md)

---

## 1. Cấu trúc tổng quan `openguard-kids/`

```text
openguard-kids/
├── docs/              # Tài liệu thiết kế, API contract, quy định bảo mật, checklist
├── guide/             # Bộ hướng dẫn sử dụng (cấu trúc thư mục, cách chạy, mô tả chức năng, test)
│   ├── 00_cau_truc_thu_muc.md
│   ├── 01_huong_dan_chay_du_an.md
│   ├── 02_tong_hop_tinh_nang_va_flow.md
│   └── 03_huong_dan_test_tinh_nang.md
├── postman/           # Postman Collection & hướng dẫn test API
├── openguard-shared/  # Thư viện dùng chung giữa Server và Agent (lịch 7x48, HTTP/WS/DNS utils, backoff)
├── openguard-server/  # Backend API (FastAPI + SQLite WAL + TLS 1.2+ + WebSocket + Ed25519)
├── openguard-web/     # Frontend React SPA (Vite) cho Phụ huynh & chế độ Trẻ em
├── openguard-agent/   # Windows Agent (Service/Runtime + DNS Proxy 127.0.0.1:53 + Firewall + Tray UI)
└── network-labs/      # Các bài lab & script đo kiểm mạng máy tính (E10–E12)
```

---

## 2. Cấu trúc `openguard-server/` (Backend API)

```text
openguard-server/
├── .env.example / .env            # Cấu hình môi trường (DB, TLS, khóa bí mật, UNLOCK_DEFAULT_EXTRA_MINUTES)
├── conftest.py / pyproject.toml   # Fixture pytest & cấu hình lint (black/ruff line-length=100)
├── requirements.txt               # Thư viện Python cho Backend Server
├── app/
│   ├── config.py                  # Đọc & xác thực cấu hình `.env` qua Pydantic Settings
│   ├── database.py                # Khởi tạo SQLAlchemy engine, SessionLocal, Base & PRAGMA WAL
│   ├── main.py                    # Điểm khởi chạy FastAPI, rate-limit, router & retention loop
│   ├── core/
│   │   ├── crypto.py              # AES-256-GCM, SHA-256 device secret & chữ ký Ed25519
│   │   ├── csrf.py                # Sinh & kiểm tra CSRF token gắn với phiên đăng nhập
│   │   ├── dashboard_auth.py      # Helper xác thực cookie `ogk_session` & CSRF cho Dashboard API
│   │   ├── deps.py                # FastAPI dependencies xác thực `parent`, `child-view` và `Device` JWT
│   │   ├── rate_limit.py          # Bộ giới hạn tần suất request theo IP (`slowapi.Limiter`)
│   │   ├── security.py            # Argon2id password, JWT thiết bị & ký Policy Ed25519
│   │   └── ws_manager.py          # Quản lý kết nối WebSocket & hàng đợi lệnh khi Agent offline
│   ├── models/
│   │   ├── audit.py               # Bảng `audit_logs` lưu nhật ký thao tác nhạy cảm (append-only)
│   │   ├── child.py               # Bảng `children` lưu hồ sơ trẻ (tên mã hóa AES-256-GCM)
│   │   ├── child_request.py       # Bảng `child_requests` lưu yêu cầu xin thêm giờ / báo chặn nhầm
│   │   ├── device.py              # Bảng `devices` lưu thiết bị Agent (fingerprint mã hóa AES-256-GCM)
│   │   ├── device_alert.py        # Bảng `device_alerts` ghi cảnh báo tắt dịch vụ / ngắt kết nối
│   │   ├── enrollment.py          # Bảng `enrollment_codes` lưu mã ghép đôi 8 ký tự & đồng thuận
│   │   ├── event.py               # Bảng `events` & enum `EventType` (telemetry NT2)
│   │   ├── misc.py                # Bảng `sessions` (Web) và `refresh_tokens` (Agent)
│   │   ├── parent.py              # Bảng `parents` lưu tài khoản phụ huynh
│   │   └── policy.py              # Bảng `policies` lưu các phiên bản Policy JSON + chữ ký Ed25519
│   ├── routers/
│   │   ├── audit.py               # `GET /audit` — xem nhật ký kiểm toán chỉ đọc
│   │   ├── auth.py                # `/auth/register`, `/login`, `/logout`, `/child-view`
│   │   ├── commands.py            # `WS /commands/ws/{device_id}` & `POST /commands/send/{device_id}`
│   │   ├── dashboard.py           # `/auth/me`, `/children/overview`, `/children`, `/devices/alerts`, policy JSON
│   │   ├── enroll.py              # `/enroll/create-code`, `/device`, `/refresh`, `/revoke`, `/agent-bundle`
│   │   ├── events.py              # `POST /events/batch` — nhận lô sự kiện idempotent & tạo ChildRequest
│   │   ├── policy.py              # `/policy/{device_id}`, `/heartbeat/{device_id}`, `/disconnect/{device_id}`
│   │   ├── privacy.py             # `POST /privacy/{child_id}/delete-all` & export minh bạch JSON
│   │   ├── reports.py             # `/reports/{child_id}/daily|weekly|top-apps|top-domains|blocked`
│   │   └── requests.py            # `GET /requests/api`, `POST /requests/{request_id}/respond`
│   ├── schemas/                   # Schema Pydantic kiểm tra dữ liệu vào/ra (`auth`, `enroll`, `event`, `heartbeat`, `policy`)
│   └── services/
│       ├── audit_service.py       # Ghi & truy vấn `AuditLog` theo quyền phụ huynh / `child-view`
│       ├── policy_service.py      # Chuẩn hóa JSON tất định, ký Ed25519 & tăng version Policy
│       ├── report_service.py      # Tổng hợp thống kê ngày/tuần, top app/domain & lượt chặn
│       └── retention_service.py   # Tác vụ nền 24h dọn dữ liệu quá hạn 90 ngày
├── certs/                         # Chứng chỉ TLS Lab (`ca.*`, `server.*`) & cặp khóa Ed25519
├── data/                          # `domain_categories.csv` (6 nhóm lọc DNS) & `test_domains_50.csv`
├── deploy/                        # `Dockerfile`, `docker-compose.yml`, `openguard-server.service`
└── scripts/
    ├── generate_lab_certs.py      # Sinh Root CA & Server TLS cert (hỗ trợ `--ip` & SKI/AKI)
    ├── seed_demo_data.py          # Seed dữ liệu mẫu hoặc `--fresh-minimal` (1 Parent + 1 Bé An)
    └── validate_domain_categories.py # Kiểm tra tính hợp lệ file phân loại tên miền CSV
```

---

## 3. Cấu trúc `openguard-agent/` (Windows Agent)

```text
openguard-agent/
├── build_agent.spec / OGKAgent.spec # Cấu hình PyInstaller build `OGKAgent.exe` & `OGKAgentTray.exe`
├── requirements-agent.txt / -dev.txt # Thư viện runtime đóng gói & thư viện dev/test
├── agent/
│   ├── main.py                    # Điểm vào CLI (`--enroll`, `--runtime`, `--tray`, `--install`, `--uninstall`, `--setup-acl`)
│   ├── core/
│   │   ├── acl_hardening.py       # Siết NTFS DACL cho `DATA_DIR` (Admin/SYSTEM) & `IPC_DIR` (Users=RX)
│   │   ├── app_controller.py      # Quét tiến trình, băm SHA-256 & đóng app vi phạm / hết quota nhóm
│   │   ├── cert_pinning.py        # Ép TLS 1.2+ & ghim SHA-256 chứng chỉ Server chống MITM
│   │   ├── clock_guard.py         # Chống tua đồng hồ Windows bằng đối chiếu `GetTickCount64()`
│   │   ├── command_listener.py    # WebSocket nhận lệnh khẩn (`lock_now`, `unlock`, `add_minutes`, `wipe_local_cache`)
│   │   ├── config.py              # Đọc/ghi `agent_config.json`, DPAPI token & `ensure_app_data_dir()`
│   │   ├── event_queue.py         # Hàng đợi `pending_events` trong SQLite kèm `idempotency_key`
│   │   ├── fail_mode.py           # Siết Fail-Closed sau 3 ngày offline (giảm 50% quota, giữ giáo dục + NT6)
│   │   ├── foreground_app.py      # Đọc cửa sổ tiền cảnh Windows & phát cặp event `app_start`/`app_stop`
│   │   ├── idle_detector.py       # Phát hiện không thao tác > 300s (5 phút) qua `GetLastInputInfo`
│   │   ├── ipc_server.py          # HTTP loopback server `127.0.0.1:17321` giao tiếp với Tray UI
│   │   ├── ipc_token.py           # Sinh, đọc & so sánh `X-IPC-Token` bảo vệ IPC
│   │   ├── local_store.py         # Kết nối SQLite WAL `ogk_agent.db`, `init_schema()` 1 lần & `agent_state`
│   │   ├── logger.py              # Ghi log xoay vòng ra console và `logs/agent.log`
│   │   ├── network_diag.py        # Chẩn đoán mạng L2/L3/L4 (ARP, ping, TCP port server)
│   │   ├── notifier.py            # Hàng đợi thông báo minh bạch NT1/NT4
│   │   ├── offline_tracker.py     # Theo dõi số lần mất mạng liên tiếp & mốc `offline_since_iso`
│   │   ├── policy_enforcer.py     # Xác minh Ed25519 Public Key & chống rollback version Policy
│   │   ├── screen_time.py         # Đếm quota ngày/nhóm, lịch 7×48, cảnh báo 10/5/1p & ân hạn 60s
│   │   ├── secure_storage.py      # Mã hóa/giải mã secret bằng Windows DPAPI (`CRYPTPROTECT_LOCAL_MACHINE`)
│   │   ├── session_lock_monitor.py # Phát hiện khóa phiên `Win + L` (`OpenInputDesktop` / WTS) để dừng trừ giờ
│   │   ├── sync_client.py         # HTTPS enroll, refresh JWT, heartbeat 60s, báo disconnect & sync batch
│   │   ├── tray_watchdog.py       # Giám sát heartbeat Tray UI (NT1/F5): Tray tắt thì dừng enforcement
│   │   ├── dns_proxy/             # DNS Proxy `127.0.0.1:53` (RFC 1035, SafeSearch, sinkhole NXDOMAIN, DoH upstream, netsh)
│   │   └── firewall/              # Chống lách luật (`OpenGuardKids_*`, chặn DoT 853/DoH, bảo vệ `hosts`, phát hiện VPN)
│   ├── service/
│   │   ├── agent_runtime.py       # Điều phối trung tâm `AgentRuntime` (IPC, mạng, workers, unlock/policy reset)
│   │   ├── install_service.py     # Cài đặt, cấu hình recovery SCM & gỡ Windows Service `OGKAgent`
│   │   └── windows_service.py     # Windows Service `OGKAgent` (`SvcDoRun`, `SvcStop` báo disconnect, console mode)
│   └── tray/
│       ├── ipc_client.py          # Client HTTP loopback gọi từ User Session sang Service
│       ├── notification_poller.py # Thăm dò `/notifications` mỗi 3s hiển thị cảnh báo NT4
│       ├── popup_ui.py            # Toast popup NT4, báo chặn nhầm, chẩn đoán mạng & Mini Dashboard
│       └── tray_app.py            # Icon khay hệ thống `pystray`, telemetry 5s (`Win+L`) & `LockWorkStation()`
├── deploy/                        # Script Inno Setup (`openguard_kids_setup.iss`)
├── flow/                          # Ghi chú quy trình build & vận hành (`01.md`)
└── scripts/                       # `generate_tray_icon.py` tạo `icon.ico`
```

---

## 4. Cấu trúc Gói cài đặt OGK Setup (`OpenGuardKids-Agent-Setup.zip`)

Đây là bộ cài đặt độc lập do Server đóng gói động qua `GET /enroll/agent-bundle` để tải về và giải nén trực tiếp trên máy trẻ (không cần cài Python):

```text
OpenGuardKids-Agent-Setup/
├── certs/
│   ├── ca.crt                  # Chứng chỉ Root CA của Server dùng để xác thực chuỗi TLS
│   └── server.crt              # Chứng chỉ TLS của Server dùng cho cơ chế Certificate Pinning (SHA-256)
├── agent_bootstrap.json        # Cấu hình địa chỉ kết nối ban đầu (`server_host`, `server_port`)
├── OGKAgent.exe                # Chương trình chính (hỗ trợ `--enroll`, `--setup-acl`, `--install`, `--uninstall` và chạy Windows Service)
├── OGKAgentTray.exe            # Ứng dụng khay hệ thống (System Tray UI) chạy ở Session người dùng, nhận thông báo NT4 và thực thi khóa màn hình
├── README_INSTALL.txt          # Hướng dẫn nhanh các bước giải nén, chạy `setup.bat` và gỡ cài đặt
├── run_hidden.vbs              # Script VBScript khởi chạy ngầm `OGKAgent.exe` không hiện cửa sổ terminal (dùng khi fallback không có `OGKAgentTray.exe`)
├── setup.bat                   # Script cài đặt chính (Run as administrator): dọn bản cũ → nhập mã ghép đôi 8 ký tự → siết ACL → cài Windows Service `OGKAgent` + bật tự chạy `OGKAgentTray.exe`
├── start_hidden.bat            # Script khởi chạy lại nhanh `sc start OGKAgent` và `OGKAgentTray.exe` ở chế độ chạy ngầm (không cần ghép đôi lại)
└── uninstall.bat               # Script gỡ cài đặt sạch (Run as administrator): tắt `OGKAgentTray.exe`, gỡ Windows Service `OGKAgent` và xóa registry/task tự khởi động
```

