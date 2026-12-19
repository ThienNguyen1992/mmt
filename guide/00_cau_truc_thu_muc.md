# 00 — Cấu trúc Thư mục & Vai trò Chi tiết Từng Tệp (`OpenGuard Kids`)

> **Điều hướng nhanh:** **00 Cấu trúc** · [01 Khởi chạy](./01_huong_dan_chay_du_an.md) · [02 Tính năng & Flow](./02_tong_hop_tinh_nang_va_flow.md) · [03 Kiểm thử](./03_huong_dan_test_tinh_nang.md) · [04 Chứng chỉ TLS & Ed25519](./04_cert.md) · [05 Test Alert](./05_test_alert.md) · [06 Phân chia API](./06_phan_chia_api_web_va_agent.md) · [07 Mindmap & Sequence](./07_mindmap_luong_tinh_nang.md) · [08 Đối chiếu đề bài](./08_mo_ta_do_an_va_doi_chieu.md) · [09 Quay clip Demo](./09_huong_dan_quay_clip_demo.md) · [Chi tiết từng module](./cau_truc_thu_muc/giai_thich_chi_tiet_tung_module.md)

Tài liệu tổng hợp cây thư mục toàn dự án **OpenGuard Kids** và mô tả **nhiệm vụ chính, việc phụ/hỗ trợ và ví dụ minh họa (sample)** của từng tệp trong **2 mã nguồn Python độc lập — Server (`openguard-server`) & Agent (`openguard-agent`)**, gói cài đặt **Setup Bundle**, và **Web (`openguard-web`)**.

> Xem thêm bản chi tiết riêng từng phân hệ tại:
> - [openguard-server/FOLDER_STRUCTURE.md](../openguard-server/FOLDER_STRUCTURE.md)
> - [openguard-agent/FOLDER_STRUCTURE.md](../openguard-agent/FOLDER_STRUCTURE.md)

---

## 1. Cấu trúc tổng quan `openguard-kids/`

```text
openguard-kids/
├── docs/              # Tài liệu thiết kế, API contract, firewall zones, checklist & báo cáo
├── guide/             # Bộ tài liệu hướng dẫn (cấu trúc, khởi chạy, kiểm thử, demo)
│   ├── 00_cau_truc_thu_muc.md
│   ├── 01_huong_dan_chay_du_an.md
│   ├── 02_tong_hop_tinh_nang_va_flow.md
│   ├── 03_huong_dan_test_tinh_nang.md
│   ├── 04_cert.md
│   ├── 05_test_alert.md
│   ├── 06_phan_chia_api_web_va_agent.md
│   ├── 07_mindmap_luong_tinh_nang.md
│   ├── 08_mo_ta_do_an_va_doi_chieu.md
│   ├── 09_huong_dan_quay_clip_demo.md
│   └── cau_truc_thu_muc/  # Tài liệu giải thích chi tiết & ví dụ từng module cho file `00`
│       └── giai_thich_chi_tiet_tung_module.md
├── postman/           # Postman Collection (OpenGuard_Kids.postman_collection.json) & README test API
├── openguard-server/  # Backend API (FastAPI + SQLite WAL + TLS 1.2+ + WebSocket + Ed25519)
├── openguard-web/     # Frontend React 19 SPA (Vite 6) cho Admin, Phụ huynh & Chế độ Trẻ em
├── openguard-agent/   # Windows Agent (Service/Runtime + DNS Proxy 127.0.0.1:53 + Firewall + Tray UI)
├── PRIVACY.md         # Cam kết bảo vệ dữ liệu cá nhân theo Nghị định 13/2023/NĐ-CP
├── README.md          # Giới thiệu tổng quan kiến trúc & hướng dẫn nhanh
├── README_DEMO.md     # Ghi chú nhanh kịch bản demo
├── conftest.py        # Cấu hình fixture pytest cấp gốc
└── pytest.ini         # Cấu hình mặc định pytest cho toàn monorepo
```

---

## 2. Cấu trúc & Nhiệm vụ từng tệp `openguard-server/` (Backend API)

```text
openguard-server/
├── .env.example / .env            # Cấu hình môi trường (DB, TLS, khóa bí mật, quota/offline thresholds)
├── conftest.py / pyproject.toml   # Fixture pytest & cấu hình lint (`line-length=100`, `target-version=py311`)
├── dev.bat                        # Script Windows gọi nhanh `python -m app.main`
├── requirements.txt               # Thư viện Python cho Backend Server
├── app/
│   ├── config.py                  # Đọc & xác thực cấu hình `.env` qua Pydantic Settings
│   ├── database.py                # Khởi tạo SQLAlchemy engine, `SessionLocal`, `Base` & PRAGMA WAL
│   ├── main.py                    # Điểm khởi chạy FastAPI, lifespan, 12 routers, `/health` & retention loop
│   ├── core/
│   │   ├── crypto.py              # Mã hóa AES-256-GCM, băm SHA-256 & ký/xác minh Ed25519 (có cache)
│   │   ├── csrf.py                # Sinh & xác thực token chống giả mạo CSRF gắn theo session
│   │   ├── dashboard_auth.py      # Helper đọc cookie phiên, xác thực viewer/parent cho Dashboard
│   │   ├── deps.py                # Dependencies FastAPI phân quyền `admin`, `parent` & `Device` JWT
│   │   ├── helpers.py             # Tiện ích dùng chung: chuẩn hóa UTC, lấy IP & kiểm tra sở hữu chống IDOR
│   │   ├── rate_limit.py          # Bộ giới hạn tần suất request theo địa chỉ IP (`slowapi.Limiter`)
│   │   ├── security.py            # Argon2id password, JWT thiết bị, TOTP 2FA & ký Policy Ed25519
│   │   └── ws_manager.py          # Quản lý kết nối WebSocket & hàng đợi lệnh offline an toàn luồng
│   ├── models/
│   │   ├── app_name.py            # Bảng `app_display_names` (ánh xạ tiến trình → tên app thân thiện)
│   │   ├── audit.py               # Bảng `audit_logs` (nhật ký kiểm toán chỉ thêm)
│   │   ├── child.py               # Bảng `children` (hồ sơ trẻ, mã hóa tên AES-256-GCM)
│   │   ├── child_request.py       # Bảng `child_requests` (xin thêm giờ / báo chặn nhầm NT3)
│   │   ├── device.py              # Bảng `devices` (trạng thái thiết bị & fingerprint mã hóa)
│   │   ├── device_alert.py        # Bảng `device_alerts` (cảnh báo tắt dịch vụ / an ninh)
│   │   ├── enrollment.py          # Bảng `enrollment_codes` (mã ghép đôi & bằng chứng đồng thuận)
│   │   ├── event.py               # Bảng `events` & enum `EventType` (9 loại sự kiện NT2)
│   │   ├── misc.py                # Bảng `sessions`, `refresh_tokens` & `child_view_codes`
│   │   ├── parent.py              # Bảng `parents` (tài khoản, lockout, cấu hình TOTP 2FA)
│   │   ├── policy.py              # Bảng `policies` (các phiên bản luật JSON + chữ ký Ed25519)
│   │   └── reward_task.py         # Bảng `reward_tasks` (nhiệm vụ thưởng giờ F1)
│   ├── routers/
│   │   ├── admin.py               # `/admin/*` (quản trị phụ huynh, mở khóa, tạo trẻ)
│   │   ├── audit.py               # `GET /audit` (nhật ký kiểm toán chỉ đọc)
│   │   ├── auth.py                # `/auth/*` (đăng nhập, TOTP 2FA, `child-view`, đăng xuất)
│   │   ├── commands.py            # `WS /commands/ws/{device_id}` & `POST /commands/send/{device_id}`
│   │   ├── dashboard.py           # `/auth/me`, `/children/overview`, `/children`, `/devices/alerts`, `/devices/{id}/policy`
│   │   ├── enroll.py              # `/enroll/*` (tạo mã, enroll, refresh, revoke, tải `.zip`)
│   │   ├── events.py              # `POST /events/batch` & `POST /events/app-names`
│   │   ├── policy.py              # `/policy/{device_id}`, `/history`, `/heartbeat/{id}`, `/disconnect/{id}`
│   │   ├── privacy.py             # `POST /privacy/{child_id}/delete-all` & `/dashboard/transparency/{id}/export.json`
│   │   ├── reports.py             # `/reports/{child_id}/daily|weekly|top-apps|top-domains|blocked|activity-slots`
│   │   ├── requests.py            # `GET /requests/api` & `POST /requests/{request_id}/respond`
│   │   └── rewards.py             # `/rewards/*` (quản lý & duyệt nhiệm vụ thưởng giờ)
│   ├── schemas/
│   │   ├── auth.py                # Schema đăng ký, đăng nhập, TOTP 2FA & `child-view`
│   │   ├── enroll.py              # Schema tạo mã ghép đôi, enroll thiết bị & refresh JWT
│   │   ├── event.py               # Schema lô sự kiện NT2 (cấm URL đầy đủ) & bảng tên app
│   │   ├── heartbeat.py           # Schema heartbeat định kỳ & báo ngắt kết nối Agent
│   │   ├── policy.py              # Schema luật app/domain, lịch 7×48, lịch sử đổi Policy
│   │   └── reward.py              # Schema tạo, nộp hoàn thành & duyệt nhiệm vụ thưởng giờ
│   ├── services/
│   │   ├── audit_service.py       # Ghi & truy vấn `AuditLog` theo phạm vi quyền
│   │   ├── policy_service.py      # Chuẩn hóa JSON tất định, tăng version & ký Ed25519
│   │   ├── report_service.py      # Tổng hợp thống kê (ngày, tuần, 24h, heatmap 15p, export)
│   │   └── retention_service.py   # Tác vụ nền định kỳ xóa dữ liệu quá hạn 90 ngày
│   └── shared_utils/              # 4 tiện ích dùng chung đồng bộ bản sao với Agent (`test_cleanup_regressions.py`)
│       ├── app_names.py           # Chuẩn hóa tên `.exe` → tên hiển thị thân thiện
│       ├── policy_history.py      # So sánh 2 phiên bản Policy → câu tiếng Việt dễ hiểu
│       ├── request_limits.py      # Quy tắc giới hạn số lần xin thêm giờ theo khung giờ
│       └── schedule_utils.py      # Đọc ma trận lịch tuần 7×48 ô 30 phút
├── certs/                         # Chứng chỉ TLS Lab (`ca.*`, `server.*`) & khóa Ed25519
├── data/                          # `domain_categories.csv` (219 domain / 6 nhóm) & `test_domains_50.csv`
├── deploy/                        # `Dockerfile`, `docker-compose.yml`, `openguard-server.service`
├── scripts/
│   ├── generate_lab_certs.py      # Sinh Root CA & Server TLS cert (`--ip`, `--dns`, SAN, SKI/AKI)
│   ├── seed_demo_data.py          # Seed dữ liệu mẫu hoặc `--fresh-minimal`
│   └── validate_domain_categories.py # Kiểm tra CSV phân loại tên miền đủ chuẩn
└── tests/                         # Unit tests (`test_app_names`, `test_schedule_utils`), `acceptance/`, `integration/`, `security/` & `test_cleanup_regressions.py`
```

### Chi tiết vai trò từng tệp trong `openguard-server/`

#### a) Điểm khởi chạy & Tầng lõi (`app/` & `app/core/`)

| Tệp | Nhiệm vụ chính | Việc phụ & Chi tiết xử lý | Ví dụ minh họa (Sample) |
|---|---|---|---|
| `app/config.py` | Đọc và giữ singleton cấu hình từ `.env` qua `pydantic-settings` (`Settings`, `get_settings`). | Kiểm tra khóa bí mật theo môi trường (`_validate_security_settings`), tách `CORS_ORIGINS`, quy đổi đường dẫn tương đối. | Đọc `UNLOCK_DEFAULT_EXTRA_MINUTES=5`, `RETENTION_DAYS=90`, `DEVICE_ONLINE_THRESHOLD_SEC=120`. |
| `app/database.py` | Khởi tạo SQLAlchemy engine, `SessionLocal`, lớp nền `Base` và dependency `get_db()`. | Tự động bật `PRAGMA journal_mode=WAL`, `foreign_keys=ON` và `busy_timeout` trên mọi kết nối SQLite mới. | `sqlite:///../openguard.db` cho phép Server ghi và DBeaver đọc song song không lock file. |
| `app/main.py` | Khởi chạy FastAPI (`OpenGuard Kids API`), gắn 12 router, rate limiter và endpoint `/health`. | Quản lý `lifespan`: nâng cấp cột thiếu, tạo `admin` mặc định (`ensure_default_admin`) và bật vòng lặp dọn dữ liệu 90 ngày. | Gọi `GET /health` → `{"status": "ok"}`; tự tạo tài khoản `admin.demo@example.com` khi DB trống. |
| `app/core/crypto.py` | Mã hóa/giải mã AES-256-GCM, băm `device_secret` SHA-256 và ký/xác minh Ed25519. | Cache khóa dẫn xuất + `AESGCM` (`@lru_cache`), cache đọc PEM Ed25519 theo `st_mtime_ns`; tự sinh cặp khóa nếu thiếu. | `encrypt_aes_gcm("Bé An")` → `"base64(nonce_12B + ciphertext)"`; băm secret → hex 64 ký tự. |
| `app/core/csrf.py` | Sinh và xác minh token CSRF gắn chặt với `session_token` hiện tại (`csrf_protect`). | Dùng `URLSafeTimedSerializer` kiểm tra token ở header `X-CSRF-Token` hoặc form, trả `403` nếu thiếu/sai. | Gọi `POST /policy/{id}` mà thiếu header `X-CSRF-Token` → bị chặn ngay `HTTP 403`. |
| `app/core/dashboard_auth.py` | Cung cấp các dependency xác thực cookie phiên (`ogk_session`) dùng linh hoạt cho Dashboard/Router. | Hỗ trợ phiên optional (`get_optional_session`), ép phiên hợp lệ (`get_current_viewer`) và sinh CSRF form (`get_form_csrf`). | Có cookie hợp lệ → trả `Session`; cookie hết hạn/thu hồi → trả `401 Unauthorized`. |
| `app/core/deps.py` | Dependencies chính thức phân tách 3 loại chủ thể: `admin`, `parent` và `Device` (Agent JWT). | Kiểm tra phiên chưa thu hồi/chưa hết hạn (`get_current_session`), chặn `admin` đọc dữ liệu trẻ, chặn thiết bị đã gỡ. | `admin` gọi `GET /reports/{id}/daily` → chặn `403`; thiết bị đã revoke gửi heartbeat → `401`. |
| `app/core/helpers.py` | Thư viện tiện ích dùng chung cho toàn bộ router nhằm tránh trùng code và chống IDOR/timezone. | Chuẩn hóa UTC (`as_utc`, `as_utc_optional`), lấy IP client (`get_client_ip`) và kiểm tra sở hữu (`get_owned_child`, `get_owned_device`). | Phụ huynh A truyền `device_id` của phụ huynh B → `get_owned_device()` ném `HTTP 404`. |
| `app/core/rate_limit.py` | Khởi tạo bộ giới hạn tần suất request theo địa chỉ IP (`slowapi.Limiter`). | Gắn vào `app.state.limiter` và dùng làm decorator bảo vệ các route đăng nhập chống brute-force. | Spam `POST /auth/login` quá ngưỡng từ 1 IP → bị chặn tạm thời bởi SlowAPI (`429`). |
| `app/core/security.py` | Băm Argon2id, tạo/giải mã JWT thiết bị, cấp token phiên, khóa Ed25519 và TOTP 2FA. | Sinh mã ghép đôi bỏ ký tự nhầm (`0/O`, `1/I`), JWT thử thách TOTP 5p, 8 mã backup băm SHA-256 và `sign_policy`. | `generate_enrollment_code()` → mã 8 ký tự như `"K7M9P2XQ"`; `generate_device_access_token()` → JWT 15p. |
| `app/core/ws_manager.py` | Quản lý kênh WebSocket theo `device_id` (`ConnectionManager`) để đẩy lệnh khẩn `< 5s`. | Bảo vệ hàng đợi offline bằng `threading.Lock` (`_queue_lock`, tối đa 100 lệnh/máy); tự đẩy lệnh khi nối lại (`flush_pending`). | Agent online → gửi WS `lock_now` ngay; Agent offline → xếp vào `pending_offline` chờ heartbeat lấy. |

#### b) Tầng Mô hình Dữ liệu (`app/models/`)

| Tệp | Bảng CSDL & Vai trò chính | Chi tiết lưu trữ & Hàm/Thuộc tính bổ sung | Ví dụ minh họa (Sample) |
|---|---|---|---|
| `app/models/app_name.py` | `app_display_names` — bảng ánh xạ `(tiến trình → tên thân thiện)` từ máy trẻ. | Gắn `device_id` và `child_id` để báo cáo Web hiển thị tên app gọn đẹp mà chỉ lưu metadata phần mềm. | `("r5apex.exe", "Apex Legends")` gắn với `child_id` của Bé An. |
| `app/models/audit.py` | `audit_logs` — nhật ký kiểm toán chỉ thêm (append-only) cho thao tác nhạy cảm. | Lưu `actor_role`, `action`, `ip_address`, `old_value`, `new_value`, `created_at` phục vụ đối chiếu NT5. | `action="update_policy"`, `old_value='{"quota":90}'`, `new_value='{"quota":60}'`, `ip="127.0.0.1"`. |
| `app/models/child.py` | `children` — hồ sơ trẻ em và nhóm độ tuổi áp dụng preset chính sách. | Property `name` tự mã hóa/giải mã `name_enc` bằng AES-256-GCM; hàm `has_duplicate_child_name` tránh trùng tên. | Gán `child.name = "Bé An"` → DB chỉ lưu chuỗi mã hóa `name_enc` trong bảng `children`. |
| `app/models/child_request.py` | `child_requests` — yêu cầu xin thêm giờ hoặc báo chặn nhầm từ trẻ (NT3). | Theo dõi trạng thái (`pending`/`approved`/`rejected`), `requested_date` và ghi chú phản hồi phụ huynh. | `request_type="extra_time"`, `subject="15"`, `status="pending"`, `requested_date="2026-12-18"`. |
| `app/models/device.py` | `devices` — quản lý thiết bị Windows Agent đã ghép đôi và dấu thời gian heartbeat. | Property `fingerprint` tự mã hóa/giải mã `fingerprint_enc` bằng AES-256-GCM; lưu hash `device_secret`. | `name="LAPTOP-WIN11"`, `is_active=True`, `last_seen_at` cập nhật mỗi 20s khi heartbeat. |
| `app/models/device_alert.py` | `device_alerts` — cảnh báo bất thường về an ninh hoặc mất kết nối thiết bị. | Lưu `alert_type`, nội dung cảnh báo và cờ `acknowledged` (phụ huynh bấm Đã hiểu). | `alert_type="service_manager_stop"`, `acknowledged=False` → hiện banner đỏ trên Web. |
| `app/models/enrollment.py` | `enrollment_codes` — mã ghép đôi 8 ký tự dùng 1 lần và bằng chứng đồng thuận. | Lưu thời hạn 10 phút, cờ đã dùng và thời điểm phụ huynh tick đồng thuận Nghị định 13/2023. | `code="H8N4Q3VW"`, `parent_consent_confirmed=True`, `expires_at` sau 10 phút. |
| `app/models/event.py` | `events` & `EventType` — lưu nhật ký sử dụng tối giản chuẩn riêng tư NT2. | Khóa cứng 9 loại `EventType` và cột `idempotency_key` chống ghi trùng khi Agent đồng bộ lại. | `type="blocked_domain"`, `subject="facebook.com"`, `duration_sec=0` (không lưu URL chi tiết). |
| `app/models/misc.py` | 3 bảng phiên/token: `sessions`, `refresh_tokens`, `child_view_codes`. | Quản lý cookie phiên (`revoked`), hash SHA-256 Refresh Token thiết bị và mã 8 ký tự `child-view`. | `ChildViewCode(code="A9K2M4TX", used=False)` giúp trẻ đăng nhập tab Trẻ em 1 lần. |
| `app/models/parent.py` | `parents` — tài khoản đăng nhập (`admin` / `parent`) và trạng thái bảo mật. | Chứa `failed_login_count`, `locked_until`, `totp_secret_enc`, `totp_backup_hashes_json` và `gen_uuid()`/`utc_now()`. | Sai mật khẩu 5 lần → `failed_login_count=5`, `locked_until = now + 15 phút`. |
| `app/models/policy.py` | `policies` — lưu các phiên bản luật của thiết bị kèm chữ ký Ed25519. | Lưu chuỗi JSON chuẩn hóa (`content_json`), số `version` tăng dần và `signature` Base64. | Mỗi lần lưu ở `PolicyEditorPage` tạo bản ghi mới `version=2`, `version=3` kèm chữ ký mới. |
| `app/models/reward_task.py` | `reward_tasks` — nhiệm vụ thưởng phút sử dụng máy do phụ huynh giao (F1). | Lưu tên việc, `reward_minutes`, trạng thái (`assigned` → `completed_pending` → `approved`) và ghi chú. | `title="Làm xong 5 bài Toán"`, `reward_minutes=15`, duyệt xong tự cộng +15 phút cho bé. |

#### c) Tầng Định tuyến API (`app/routers/`)

| Tệp | Nhóm API chính | Các xử lý bổ sung & Chốt bảo mật trong file | Ví dụ minh họa (Sample) |
|---|---|---|---|
| `app/routers/admin.py` | Nhóm `/admin/*`: xem phụ huynh, tạo phụ huynh, mở khóa tài khoản và tạo trẻ. | Gộp truy vấn `Child.parent_id.in_` + đếm thiết bị tránh N+1 query (`admin_list_parents`), chặn trùng email `409`. | `POST /admin/parents/p-1/unlock` → xóa khóa brute-force cho tài khoản phụ huynh `p-1`. |
| `app/routers/audit.py` | Endpoint `GET /audit` trả về nhật ký kiểm toán chỉ đọc. | Tự lọc theo `parent` (toàn gia đình hoặc theo bé) và ép chặt `child_id` khi phiên là `child-view`. | `child-view` gọi `GET /audit?child_id=be-khac` → bị ép chỉ trả nhật ký của chính mình. |
| `app/routers/auth.py` | Nhóm `/auth/*`: login/logout, TOTP 2FA (`/totp/*`, `/login/totp`) và `child-view`. | Dùng `_issue_session()` cấp cookie `HttpOnly` + CSRF token, khóa 15p khi sai 5 lần, hỗ trợ backup code 1 lần. | Phụ huynh bật 2FA gọi `POST /auth/login` → trả `{"requires_totp": true, "challenge_token": "..."}`. |
| `app/routers/commands.py` | Kênh `WS /commands/ws/{device_id}` và `POST /commands/send/{device_id}`. | Xác thực JWT khi bắt tay WS (`_authenticate_ws`), trả ping/pong, đẩy lệnh qua `ws_manager` và ghi `AuditLog`. | Phụ huynh gửi `POST /commands/send/d-1` với `{"type": "lock_now"}` → đẩy WS xuống Agent `< 5s`. |
| `app/routers/dashboard.py` | Nhóm Web UI: `/auth/me`, `/children/overview`, `/children`, `/devices/alerts`, `/devices/{id}/policy`. | Truy vấn gộp thiết bị active (`Device.child_id.in_`), tính `is_online`, ẩn cảnh báo với `child-view` và `ack`. | `GET /children/overview` trả danh sách trẻ, `is_online: true/false` và `pending_requests_count`. |
| `app/routers/enroll.py` | Nhóm `/enroll/*`: tạo mã, enroll máy, refresh JWT, revoke máy và tải gói `.zip`. | Lọc host an toàn chống chèn lệnh `cmd.exe` (`_is_safe_host`) và đóng gói động `OpenGuardKids-Agent-Setup.zip`. | `GET /enroll/agent-bundle?server_host=172.20.160.1` → trả về file `.zip` chứa `setup.bat` cấu hình sẵn IP. |
| `app/routers/events.py` | Tiếp nhận telemetry: `POST /events/batch` và `POST /events/app-names`. | Nạp trước khóa `idempotency_key` bằng 1 query `IN (...)` chống trùng, tự sinh `ChildRequest` từ `unlock_request`. | Agent đẩy 50 event lên `/events/batch` → `{"inserted": 48, "skipped_duplicates": 2}`. |
| `app/routers/policy.py` | Quản lý Policy & Sức khỏe thiết bị: `/policy/{id}`, `/history`, `/heartbeat/{id}`, `/disconnect/{id}`. | Xử lý cờ `child_account_is_admin` / `clock_tamper_detected` (`_raise_security_alert` chống trùng), phát `DeviceAlert` tức thì. | Agent gọi `POST /policy/heartbeat/d-1` báo `policy_version: 2`, Server báo có bản `3` mới → Agent tải về. |
| `app/routers/privacy.py` | Tuân thủ quyền riêng tư: `POST /privacy/{id}/delete-all` và `/dashboard/transparency/{id}/export.json`. | Xóa sạch dữ liệu trẻ trên Server, đẩy `wipe_local_cache` xuống Agent và xuất JSON minh bạch 7 ngày. | Phụ huynh bấm "Xóa toàn bộ dữ liệu" → gọi `POST /privacy/c-1/delete-all` xóa DB + cache máy con. |
| `app/routers/reports.py` | Nhóm `/reports/{child_id}/*`: daily, weekly, top-apps, top-domains, blocked, activity-slots. | Kiểm soát quyền ở tầng truy vấn (`authorize_child_report_access`: chặn `admin` `403`, sai chủ `404`) và bù múi giờ. | `GET /reports/c-1/daily?tz_offset_min=420` → trả thống kê ngày đúng theo giờ Việt Nam UTC+7. |
| `app/routers/requests.py` | Quản lý đơn từ trẻ (`/requests/api`, `/requests/{id}/respond`, NT3). | Đánh dấu hết hạn qua ngày cho `extra_time`; khi duyệt tự cộng phút (`add_minutes`) hoặc mở khóa domain trong Policy. | Duyệt đơn báo chặn nhầm `hocmai.vn` (`{"action":"approve"}`) → tự thêm vào Whitelist + ký Policy mới. |
| `app/routers/rewards.py` | Nhiệm vụ thưởng giờ (`/rewards/*` cho Web và `/rewards/device/*` cho Agent). | Phân quyền tạo/duyệt/xóa (`parent`) vs báo hoàn thành (`child-view`/Agent); duyệt tự đẩy `add_minutes`. | Phụ huynh gọi `POST /rewards/t-1/review` (`approve`) → tự đẩy `+15` phút xuống máy trẻ qua WS. |

#### d) Tầng Schema, Dịch vụ & Script Vận hành (`app/schemas/`, `app/services/`, `scripts/`, `deploy/`)

| Tệp | Nhiệm vụ chính | Việc phụ & Chi tiết xử lý | Ví dụ minh họa (Sample) |
|---|---|---|---|
| `app/schemas/auth.py` | Schema vào/ra cho đăng ký, đăng nhập, 2FA TOTP và phiên `child-view`. | Ràng buộc mật khẩu tối thiểu 10 ký tự (`RegisterRequest`) và schema xác thực OTP 2 bước. | `RegisterRequest(email="a@b.com", password="123")` → báo lỗi validation `>= 10` ký tự. |
| `app/schemas/enroll.py` | Schema ghép đôi thiết bị (`CreateEnrollmentCode*`, `EnrollDevice*`) và làm mới token. | Bắt buộc xác nhận đồng thuận phụ huynh và mô hình hóa response chứa JWT + Ed25519 public key. | `CreateEnrollmentCodeRequest(child_id="c-1", parent_consent_confirmed=True)`. |
| `app/schemas/event.py` | Schema lô sự kiện (`EventItem`, `EventBatchRequest`) và bảng tên app (`AppNameItem`). | Cấm trường dư thừa, chặn URL đầy đủ (NT2) và lọc thẻ HTML/ký tự điều khiển khỏi tên hiển thị app. | `subject="https://google.com/search?q=a"` → `forbid_full_url` từ chối; chỉ nhận `"google.com"`. |
| `app/schemas/heartbeat.py` | Schema `HeartbeatRequest/Response` và `DisconnectRequest/Response`. | Kiểm tra `policy_version`, `quota_used_min`, `is_locked`, `security_flags` và lý do ngắt kết nối `reason`. | `HeartbeatRequest(policy_version=2, quota_used_min=15, is_locked=False, security_flags=[])`. |
| `app/schemas/policy.py` | Schema toàn bộ `PolicyContent` (`app_rules`, `domain_rules`, `weekly_schedule`) & lịch sử. | Cấm trùng luật app (`match_type, value`), kiểm tra ngân sách nhóm không âm và chuỗi lịch chỉ gồm `'A'`/`'B'`. | `weekly_schedule` có ký tự `'X'` ngoài `'A'`/`'B'` → validator báo lỗi ngay `422`. |
| `app/schemas/reward.py` | Schema tạo, nộp hoàn thành và duyệt nhiệm vụ thưởng giờ. | Làm sạch tên nhiệm vụ (`clean_title`) và kiểm tra trường đầu vào hợp lệ cho `/rewards/*`. | `RewardTaskCreateRequest(child_id="c-1", title="Đọc sách 30p", reward_minutes=15)`. |
| `app/services/audit_service.py` | Đọc và ghi nhật ký kiểm toán `AuditLog` tập trung (`record_audit_log`, `list_audit_logs_for_viewer`). | Dùng chung cho các router và tự lọc nhật ký theo phạm vi trẻ/gia đình của phiên xem. | `record_audit_log(db, actor_role="parent", action="lock_now", ...)` lưu 1 dòng mới. |
| `app/services/policy_service.py` | Quản lý phiên bản Policy (`get_latest_policy`, `get_policy_history`, `create_new_policy_version`). | Chuẩn hóa JSON theo thứ tự khóa tất định (`canonical_policy_json`) trước khi ký Ed25519. | `{"b":1,"a":2}` → `'{"a":2,"b":1}'` giúp Agent và Server tính ra cùng 1 chữ ký duy nhất. |
| `app/services/report_service.py` | Tổng hợp thống kê ngày/tuần, 24h, heatmap 15p, top app/domain & xuất minh bạch. | Gộp truy vấn trong `get_daily_report()` (1 query) & `get_transparency_report()` (1 query), bù múi giờ & nạp tên app. | `get_daily_report(db, "c-1", tz_offset_min=420)` → `{summary, by_app, hourly}` chỉ sau 1 lần query Event. |
| `app/services/retention_service.py` | Tự động dọn dữ liệu quá hạn `90` ngày (`purge_expired_records`, `run_retention_loop`). | Xóa định kỳ mỗi 24h đối với `Event`, `AuditLog`, `ChildRequest`, `DeviceAlert` cũ hơn ngưỡng cấu hình. | Bản ghi `Event` cũ hơn 90 ngày tự bị xóa lúc chạy vòng lặp dọn dẹp hằng ngày. |
| `scripts/generate_lab_certs.py` | Sinh bộ chứng chỉ TLS Lab (`ca.key`, `ca.crt`, `server.key`, `server.crt`). | Hỗ trợ thêm `--ip`, `--dns` vào SAN, gắn `BasicConstraints`, `KeyUsage`, SKI/AKI và in SHA-256 fingerprint. | `python scripts/generate_lab_certs.py --ip 172.20.160.1` → sinh cert có SAN IP Hyper-V. |
| `scripts/seed_demo_data.py` | Khởi tạo tài khoản mẫu và dữ liệu thử nghiệm idempotent cho dev/test. | Hỗ trợ seed đầy đủ (2 bé, 2 máy, events) hoặc tối giản (`--fresh-minimal`: Admin + Phụ huynh + 1 Bé An trống). | `python scripts/seed_demo_data.py --fresh-minimal` → tạo sẵn `phuhuynh.demo@example.com` và `Bé An`. |
| `scripts/validate_domain_categories.py` | Kiểm tra tính hợp lệ của `data/domain_categories.csv` (`validate_csv`). | Đảm bảo `>= 200` domain, đủ 6 nhóm, không trùng lặp và chặn tuyệt đối từ khóa nhạy cảm cấm. | Chạy script → in `OK: 219 domains validated -> {'education': 48, ...}`. |
| `deploy/*` | Bộ cấu hình triển khai Server: `Dockerfile`, `docker-compose.yml`, `openguard-server.service`. | Cấu hình Python 3.12-slim / systemd, mount volume `certs/` & DB, bật `OGK_COOKIE_SECURE=true`. | `docker compose up -d` khởi chạy Server HTTPS cổng `8443` kèm healthcheck tự động. |

#### e) Tiện ích Dùng chung giữa Server & Agent (`app/shared_utils/` — đồng bộ với `agent/shared_utils/`)

> Các module dưới đây không cần package riêng (`openguard-shared`), giúp `openguard-server` và `openguard-agent` chạy hoàn toàn độc lập; test `test_shared_utils_stay_in_sync_with_agent` trong `tests/test_cleanup_regressions.py` kiểm tra tự động để hai bản sao luôn khớp nhau.

| Tệp | Nhiệm vụ chính | Việc phụ & Chi tiết xử lý | Ví dụ minh họa (Sample) |
|---|---|---|---|
| `app/shared_utils/app_names.py` | Ánh xạ tên tệp thực thi (`.exe`) sang tên hiển thị thân thiện (`resolve_app_display_name`). | Tra bảng chuẩn `APP_DISPLAY_NAMES`, ưu tiên `overrides` từ Agent (`report_service.py`), đọc PE Windows khi chạy trên Windows và làm đẹp tên fallback. | `msedge.exe` → `"Microsoft Edge"`; `r5apex.exe` (từ `AppDisplayName`) → `"Apex Legends"`; `my_custom-app.exe` → `"My Custom App"`. |
| `app/shared_utils/policy_history.py` | So sánh hai phiên bản Policy (cũ vs mới) → danh sách câu tiếng Việt (`summarize_policy_change`). | Tính chênh lệch giờ/tuần, diff luật app, ngân sách nhóm, danh sách chặn/mở tên miền và SafeSearch cho `GET /policy/{id}/history`. | Đổi `quota_weekday_min` từ `90` → `60` ⇒ `("⏰", "Ngày thường (T2–T6): đổi từ 90 phút thành 60 phút.")`. |
| `app/shared_utils/request_limits.py` | Tính số lần tối đa trong ngày trẻ được phép xin thêm 15 phút (`max_extra_time_requests_for_time`). | Tự động giảm hạn mức khi gần nửa đêm `24:00` tại `app/routers/events.py` để tránh spam đơn xin thêm giờ cuối ngày. | Lúc `23:15` được xin tối đa `3` lần (`45p`); `23:40` chỉ còn `1` lần (`15p`); `23:50` còn `0` lần. |
| `app/shared_utils/schedule_utils.py` | Kiểm tra thời điểm hiện tại thuộc khung giờ cho phép (`'A'`) hay khóa (`'B'`) trong ma trận `7×48`. | Cung cấp hằng số `WEEKLY_SLOTS = 336` cho `app/schemas/policy.py` và quy đổi `(thứ, giờ, phút)` sang chỉ số slot `0..335` (`get_current_slot_index`). | Thứ Hai `08:30` → slot `17`; nếu ký tự tại slot `17` là `'B'` → `is_allowed_now()` trả `False`. |

---

## 3. Cấu trúc & Nhiệm vụ từng tệp `openguard-agent/` (Windows Agent)

```text
openguard-agent/
├── build_agent.spec               # Cấu hình PyInstaller chính đóng gói `OGKAgent.exe` (Service) & `OGKAgentTray.exe` (Tray)
├── OGKAgent.spec                  # Cấu hình PyInstaller bản CLI hợp nhất (`agent/main.py`, console=True dùng debug)
├── requirements-agent.txt / -dev.txt # Thư viện runtime đóng gói & thư viện dev/test
├── agent/
│   ├── main.py                    # Điểm vào CLI (`--enroll`, `--runtime`, `--tray`)
│   ├── core/
│   │   ├── account_check.py       # Kiểm tra tài khoản Windows của trẻ có thuộc Administrators không
│   │   ├── acl_hardening.py       # Siết NTFS DACL cho `DATA_DIR` & `IPC_DIR` trên Windows
│   │   ├── app_controller.py      # Quét tiến trình, băm SHA-256 (LRU) & đóng app vi phạm / hết quota nhóm
│   │   ├── app_display.py         # Tra cứu tên thân thiện của app từ bảng chung hoặc file `.exe`
│   │   ├── app_name_registry.py   # Lưu hàng đợi tên app mới đọc từ `.exe` để đồng bộ lên Server
│   │   ├── backoff.py             # Tính thời gian chờ retry lũy thừa có trần + jitter dương
│   │   ├── cert_pinning.py        # Ép TLS 1.2+ & ghim SHA-256 chứng chỉ Server chống MITM
│   │   ├── clock_guard.py         # Phát hiện chỉnh lùi đồng hồ qua `GetTickCount64` & mốc DB
│   │   ├── command_listener.py    # WebSocket listener nhận lệnh khẩn (`< 5s`) & tự refresh JWT
│   │   ├── config.py              # Đọc/ghi `agent_config.json` & mã hóa token bằng DPAPI
│   │   ├── event_queue.py         # Hàng đợi `pending_events` trong SQLite kèm `idempotency_key`
│   │   ├── fail_mode.py           # Chính sách `Fail-Closed` sau 3 ngày offline & danh sách NT6
│   │   ├── foreground_app.py      # Theo dõi cửa sổ foreground (cả UWP) & phát `app_start`/`app_stop`
│   │   ├── idle_detector.py       # Đo thời gian không thao tác (`GetLastInputInfo`, xử lý tràn 32-bit)
│   │   ├── ipc_server.py          # HTTP loopback `127.0.0.1:17321` giao tiếp Service ↔ Tray & `/transparency`
│   │   ├── ipc_token.py           # Sinh, đọc & so sánh hằng thời gian `X-IPC-Token`
│   │   ├── local_store.py         # Kết nối SQLite WAL `ogk_agent.db`, tạo schema & truy vấn `agent_state`
│   │   ├── logger.py              # Cấu hình logging xoay vòng file `DATA_DIR\logs\agent.log` & console
│   │   ├── network_constants.py   # Hằng số IP/cổng dùng chung (`8443`, `53`, `17321`, DoH `94.140.14.14`)
│   │   ├── network_diag.py        # Chẩn đoán mạng L2/L3/L4 (ARP, ping Gateway/WAN, TCP port Server)
│   │   ├── notifier.py            # Hàng đợi thông báo minh bạch NT1/NT4 trong `ogk_agent.db`
│   │   ├── offline_tracker.py     # Theo dõi số lần lỗi mạng liên tiếp & số ngày offline liên tục
│   │   ├── policy_enforcer.py     # Xác minh chữ ký Ed25519 & lưu đệm an toàn `policy_cache`
│   │   ├── safety_allowlist.py    # Danh sách miễn chặn vĩnh viễn NT6 (domain & tiến trình khẩn cấp)
│   │   ├── screen_time.py         # Bộ đếm thời gian ngày/nhóm, lịch 7×48, cảnh báo 10/5/1p & ân hạn 60s
│   │   ├── secure_storage.py      # Mã hóa/giải mã bí mật bằng Windows DPAPI (`CRYPTPROTECT_LOCAL_MACHINE`)
│   │   ├── session_lock_monitor.py # Giám sát khóa màn hình `Win + L` / WTS để dừng trừ quota
│   │   ├── sync_client.py         # HTTPS client: enroll, refresh JWT, Heartbeat 20s & đồng bộ batch 30s
│   │   ├── tray_watchdog.py       # Giám sát heartbeat Tray UI (NT1/F5): mất Tray thì dừng enforcement
│   │   ├── dns_proxy/
│   │   │   ├── blocklist_loader.py    # Nạp CSV 6 nhóm domain & cấu hình nhóm chặn theo tuổi
│   │   │   ├── dns_packet.py          # Parser/builder gói tin DNS nhị phân RFC 1035
│   │   │   ├── doh_upstream.py        # Client chuyển tiếp DNS-over-HTTPS RFC 8484 (TLS 1.2+)
│   │   │   ├── domain_matcher.py      # Đánh index & đối khớp domain/subdomain, trích xuất `eTLD+1`
│   │   │   ├── netsh_config.py        # Trỏ/khôi phục DNS `127.0.0.1`, backup DNS gốc & flush cache
│   │   │   ├── policy_bridge.py       # Cầu nối lấy Policy hiệu lực, lịch, trạng thái khóa & debounce log
│   │   │   ├── safesearch.py          # Ép SafeSearch (`CNAME+A`) & chặn leak IPv6/HTTP3 (`NODATA`)
│   │   │   ├── server.py              # UDP DNS Proxy `127.0.0.1:53` thực thi thứ tự ưu tiên lọc web
│   │   │   ├── sinkhole.py            # Trả `NXDOMAIN` & đẩy thông báo chặn NT4 (debounce 15s)
│   │   │   ├── upstream_resolver.py   # Chuyển tiếp DNS/DoH kèm LRU cache & TCP/53 fallback
│   │   │   └── worker.py              # Quản lý vòng đời DNS Proxy, theo dõi đổi luật & bảo vệ DoH
│   │   └── firewall/
│   │       ├── dns_lockdown.py        # Khóa cổng 53 chiều đi & tắt DoH trình duyệt qua Registry
│   │       ├── doh_domain_hook.py     # Chặn tên miền khởi tạo DoH công cộng ngay ở tầng DNS Proxy
│   │       ├── doh_dot_block.py       # Rule Firewall chặn DoT (TCP/853) & IP DoH (TCP/UDP 443)
│   │       ├── hosts_guard.py         # Giám sát SHA-256 & phát hiện ghi đè tĩnh trong tệp Windows `hosts`
│   │       ├── rule_manager.py        # Quản lý rule Windows Firewall `OpenGuardKids_*` có rollback
│   │       └── vpn_proxy_detect.py    # Quét phát hiện card VPN/tiến trình proxy & đọc log drop Firewall
│   ├── service/
│   │   ├── agent_runtime.py       # Điều phối trung tâm toàn bộ worker, IPC, unlock, wipe & revoke
│   │   ├── install_service.py     # Cài đặt, cấu hình SCM recovery & gỡ Windows Service `OGKAgent`
│   │   └── windows_service.py     # Windows Service `OGKAgent` (`SvcDoRun`, `SvcStop`, đếm restart, CLI)
│   ├── shared_utils/              # Bản sao đồng bộ với Server (`app_names`, `policy_history`, `request_limits`, `schedule_utils`)
│   │   ├── app_names.py           # Ánh xạ tên `.exe` + đọc Windows PE `FileDescription`
│   │   ├── policy_history.py      # Tạo tóm tắt lịch sử đổi luật tiếng Việt cho `kid_text.py`
│   │   ├── request_limits.py      # Giới hạn số lượt xin thêm giờ ở `ipc_server.py`
│   │   └── schedule_utils.py      # Kiểm tra ma trận lịch tuần `7×48` mỗi `1s` trong `screen_time.py`
│   └── tray/
│       ├── ipc_client.py          # Client HTTP loopback từ User Session gọi sang Service IPC
│       ├── kid_text.py            # Render HTML `/transparency` & thông điệp NT4 thân thiện cho trẻ
│       ├── notification_poller.py # Polling `/notifications` định kỳ để bật toast NT4 kịp thời
│       ├── popup_ui.py            # Toast NT4, hộp thoại báo chặn nhầm, chẩn đoán mạng & Mini Dashboard
│       └── tray_app.py            # Icon khay hệ thống `pystray`, telemetry 1s & `LockWorkStation()`
├── deploy/                        # `openguard_kids_setup.iss` (Inno Setup đóng gói bộ cài đặt Windows)
├── flow/                          # `01.md` (ghi chú nhanh quy trình build & kiểm tra Windows Service)
├── scripts/                       # `generate_tray_icon.py` tạo `agent/tray/icon.ico` đa kích thước
└── tests/                         # Bộ test Agent, `packaging/` & `test_cleanup_regressions.py`
```

### Chi tiết vai trò từng tệp trong `openguard-agent/`

#### a) Điểm vào, Cấu hình, Bảo mật & Lưu trữ cục bộ (`agent/`, `agent/core/`)

| Tệp | Nhiệm vụ chính | Việc phụ & Chi tiết xử lý | Ví dụ minh họa (Sample) |
|---|---|---|---|
| `agent/main.py` | Điểm vào CLI thống nhất cho `OGKAgent.exe` điều phối 3 chế độ: `--enroll`, `--runtime`, `--tray`. | Tự dò và chuẩn hóa đường dẫn tuyệt đối tới `certs/ca.crt` và `certs/server.crt` (`_resolve_cert_paths`). | `OGKAgent.exe --enroll H8N4Q3VW --host 172.20.160.1 --port 8443` để ghép đôi máy trẻ. |
| `agent/core/account_check.py` | Kiểm tra tài khoản Windows của trẻ có thuộc nhóm `Administrators` hay không để cảnh báo phụ huynh. | Đọc `TokenGroups` từ token tiến trình (`token_group_sids`), so theo SID chuẩn `S-1-5-32-544` (chạy được trong User Session); trả `None` ngoài Windows/khi lỗi. | Token có SID `"S-1-5-32-544"` → trả `True`, heartbeat gắn cờ `"child_account_is_admin"`. |
| `agent/core/acl_hardening.py` | Siết quyền NTFS DACL cho thư mục dữ liệu Agent trên Windows (`harden_agent_directories`). | Tách quyền: `DATA_DIR` chỉ `SYSTEM` & `Administrators` (chặn kế thừa), `IPC_DIR` thêm `Users: Read-Only`; kiểm tra quyền admin (`is_running_as_admin`). | Standard User chạy `dir C:\ProgramData\OpenGuardKids\data` → bị `Access is denied`. |
| `agent/core/cert_pinning.py` | Ép TLS 1.2+ và ghim SHA-256 chứng chỉ Server (`PinnedHTTPSAdapter`, `build_pinned_session`) chống MITM. | Tính SHA-256 từ DER/PEM (`load_expected_fingerprint`), tạo `SSLContext` tối thiểu `TLSv1_2` và xác thực socket trực tiếp (`verify_server_certificate`). | Chứng chỉ nhận qua mạng khác SHA-256 trong `certs/server.crt` → ngắt kết nối & log `CẢNH BÁO MITM`. |
| `agent/core/clock_guard.py` | Chống gian lận chỉnh lùi đồng hồ bằng đối chiếu thời gian hệ thống với `GetTickCount64` (`ClockGuard`). | Phát hiện cả tua giờ lúc đang chạy (`check`) lẫn qua reboot qua mốc lưu SQLite, cấp thời gian an toàn (`_safe_now`) cho quota. | Lùi giờ Windows `3 giờ` (> ngưỡng `120s`) → quota giữ nguyên và phát cảnh báo `clock_tamper_detected`. |
| `agent/core/config.py` | Quản lý đọc/ghi `agent_config.json` trong `DATA_DIR` và tạo sẵn cấu trúc `DATA_DIR`/`IPC_DIR`. | Tự mã hóa `access_token`, `refresh_token` bằng DPAPI trước khi ghi (`save_config`, xóa plaintext), tự giải mã khi đọc (`load_config`). | Trong JSON lưu `"access_token_enc": "AQAAANCM..."`, không lộ chuỗi JWT thô trên ổ đĩa. |
| `agent/core/secure_storage.py` | Mã hóa/giải mã bí mật cục bộ bằng Windows DPAPI (`protect_secret`, `unprotect_secret`). | Gắn cờ `CRYPTPROTECT_UI_FORBIDDEN \| CRYPTPROTECT_LOCAL_MACHINE` để cả Service (`SYSTEM`) lẫn Admin đều giải mã được không cần UI. | `protect_secret("jwt-123")` → chuỗi Base64 `"AQAAANCMnd8..."`; `unprotect_secret(...)` → `"jwt-123"`. |
| `agent/core/local_store.py` | Quản lý kết nối SQLite `ogk_agent.db` (WAL mode), tạo schema và bảng trạng thái `agent_state`. | Đọc/ghi batch (`get_states`, `set_states`), quản lý `policy_history`, xóa event synced quá 7 ngày và xóa sạch dữ liệu F3 (`clear_all_local_data`). | `set_states({"quota_used_sec": "180", "quota_date": "2026-12-18"})` lưu 1 giao dịch WAL. |
| `agent/core/logger.py` | Cung cấp logger thống nhất cho Agent (`get_logger`), ghi ra console và tệp xoay vòng `agent.log`. | Tự tạo thư mục `DATA_DIR\logs\` nếu chưa tồn tại và giới hạn dung lượng qua `RotatingFileHandler`. | Toàn bộ log dịch vụ được ghi vào `C:\ProgramData\OpenGuardKids\data\logs\agent.log`. |
| `agent/core/ipc_token.py` | Sinh mới, đọc và xác thực hằng thời gian `X-IPC-Token` bảo vệ kênh IPC Service ↔ Tray. | Tự xoay vòng token mỗi lần Service khởi động (`rotate_ipc_token`) và so sánh bằng `hmac.compare_digest` chống timing attack. | `rotate_ipc_token()` ghi chuỗi ngẫu nhiên vào `C:\ProgramData\OpenGuardKids\ipc\ipc_token.txt`. |
| `agent/core/ipc_server.py` | Chạy HTTP loopback `127.0.0.1:17321` (`IPCServer`) phục vụ trạng thái, thông báo và gửi yêu cầu từ Tray. | Kiểm tra `Content-Length <= 65536`, drain body lỗi tránh `TCP RST` trên Windows; kết xuất trực tiếp HTML `/transparency`. | Tray gọi `GET http://127.0.0.1:17321/status` kèm `X-IPC-Token` → trả JSON `quota_remaining_min`, `is_locked`. |

#### b) Giám sát Thời gian, Ứng dụng, Ngoại tuyến & Mạng (`agent/core/`)

| Tệp | Nhiệm vụ chính | Việc phụ & Chi tiết xử lý | Ví dụ minh họa (Sample) |
|---|---|---|---|
| `agent/core/screen_time.py` | Đếm thời gian sử dụng thực (`ScreenTimeCounter`), đối chiếu hạn mức ngày & lịch tuần 7×48. | Miễn trừ app nhóm `study` khỏi tổng quota ngày, cảnh báo mốc `10/5/1` phút + ân hạn `60s`, reset qua ngày mới và cấp mở khóa tạm (`grant_unlock_window`). | Đặt `quota=3p`: qua mốc `1p` hiện cảnh báo, hết `3p` đếm ngược `60s` rồi khóa màn hình. |
| `agent/core/idle_detector.py` | Phát hiện trẻ không thao tác chuột/phím vượt ngưỡng (`300s`) để tạm dừng trừ giờ (`IdleDetector`). | Ưu tiên telemetry gửi từ Tray User Session, fallback Win32 `GetLastInputInfo` có xử lý tràn bộ đếm 32-bit (~49.7 ngày). | Trẻ rời máy `310s` (`>= 300s`) → `is_idle()` trả `True`, `ScreenTimeCounter` ngừng cộng giờ. |
| `agent/core/session_lock_monitor.py` | Giám sát khóa màn hình Windows (`Win + L`, Screen Saver) để dừng trừ giờ (`SessionLockMonitor`). | Tạo cửa sổ ẩn `HWND_MESSAGE` bắt sự kiện WTS hoặc kiểm tra desktop đầu vào (`is_workstation_locked`), ưu tiên telemetry từ Tray. | Trẻ bấm `Win + L` nghỉ `30s` → `is_locked()` trả `True`, `quota_used_sec` không tăng. |
| `agent/core/foreground_app.py` | Đọc tên tiến trình cửa sổ foreground (cả app UWP trong `ApplicationFrameHost`) & phát phiên dùng (`AppSessionTracker`). | Ánh xạ tiến trình sang nhóm (`study`/`game`/`entertainment`), tự phát cặp `app_start` / `app_stop` khi chuyển cửa sổ và chốt lúc `flush()`. | Chuyển từ `msedge.exe` sang `code.exe` → chốt `app_stop("msedge.exe", 120s)` và mở `app_start("code.exe")`. |
| `agent/core/app_controller.py` | Quét tiến trình, tính SHA-256 tệp `.exe` và đóng ứng dụng vi phạm/hết quota nhóm (`AppController`). | Ưu tiên luật `hash > path > name`, bảo vệ tiến trình Windows/OGK, LRU cache SHA-256 (1024 mục), ghi `app_name_registry` và đẩy popup NT4. | Copy `notepad.exe` thành `game.exe` → trùng SHA-256 bị chặn → Agent đóng `game.exe` & hiện popup NT4. |
| `agent/core/app_display.py` | Tra cứu tên hiển thị thân thiện của ứng dụng ngay trên máy trẻ (`resolve_local_display_name`). | Ưu tiên bảng dùng chung, rồi tìm đường dẫn `.exe` qua `psutil` (`find_exe_path`, miss cache 60s) để đọc PE `FileDescription`. | Tra `"r5apex.exe"` → tìm thấy `r5apex.exe` đang chạy → đọc ra `"Apex Legends"`. |
| `agent/core/app_name_registry.py` | Lưu hàng đợi tên app thật đọc được từ `.exe` vào SQLite (`app_names`) để đẩy lên Server (`record_app_name`). | Lọc tên rác qua `is_reportable_name`, chống kiểm tra lặp trong RAM và đánh dấu `synced=1` sau khi gửi (`mark_names_synced`). | App mới `r5apex.exe` → `"Apex Legends"` lưu `app_names(synced=0)`, gửi xong đánh dấu `synced=1`. |
| `agent/core/policy_enforcer.py` | Nạp và xác thực chữ ký **Ed25519** cho mọi bản Policy trước khi áp dụng và lưu `policy_cache` (`PolicyEnforcer`). | Từ chối policy sai chữ ký hoặc bị hạ version (anti-rollback), đồng thời lưu lịch sử thay đổi vào `policy_history`. | Sửa tay `quota_weekday_min` trong SQLite không có chữ ký hợp lệ → bị từ chối áp dụng ngay. |
| `agent/core/fail_mode.py` | Áp dụng cơ chế **Fail-Closed có giới hạn** sau `3` ngày mất mạng (`FailModeEvaluator`) & danh sách NT6. | Giảm `50%` quota ngày khi ngoại tuyến quá hạn, nhưng giữ cho phép nhóm `education` và tên miền khẩn cấp (`is_emergency_domain`). | Offline `>= 3 ngày`, quota `60p` → tự siết xuống `30p`; vẫn truy cập được `tongdai111.vn`. |
| `agent/core/safety_allowlist.py` | Lưu danh sách miễn chặn vĩnh viễn theo nguyên tắc an toàn NT6 (`is_always_allowed_domain`, `is_always_allowed_app`). | Bảo vệ cổng thông tin giáo dục/khẩn cấp và tiến trình trợ năng ngay cả khi máy đang bị khóa. | `tongdai111.vn`, `chinhphu.vn`, `azota.vn` hoặc tiến trình `osk.exe` / `lockapp.exe` luôn được phép. |
| `agent/core/offline_tracker.py` | Theo dõi số lần lỗi kết nối Server liên tiếp và mốc bắt đầu mất mạng (`offline_since_iso`) trong SQLite. | Tính số ngày ngoại tuyến liên tục (`get_offline_duration_days`) cho `FailModeEvaluator` và reset sạch khi kết nối lại. | Rớt mạng liên tiếp → ghi `offline_since_iso`, sau 72h `get_offline_duration_days()` trả `>= 3.0`. |
| `agent/core/event_queue.py` | Quản lý hàng đợi sự kiện ngoại tuyến `pending_events` trong SQLite (`enqueue_event`, `get_pending_batch`). | Gắn `idempotency_key` UUIDv4 cho từng sự kiện, tăng `retry_count` khi lỗi và cách ly sự kiện bị Server từ chối `4xx` (`quarantine_events`). | Mất mạng ghi 12 event vào `pending_events(synced=0)`; có mạng lại đẩy lên và cập nhật `synced=1`. |
| `agent/core/notifier.py` | Hàng đợi thông báo minh bạch NT1/NT4 trong `ogk_agent.db` (`push_notification`, `pop_pending_notifications`). | Truyền nội dung giải thích từ Service Session 0 sang Tray UI kèm bảo vệ chống lỗi JSON hỏng. | `push_notification("blocked_app", {"app": "game.exe", ...})` → Tray lấy ra hiện toast đỏ. |
| `agent/core/sync_client.py` | HTTPS client giao tiếp Server: `enroll`, auto-refresh JWT khi `401`, `HeartbeatWorker` (20s) và `EventSyncWorker` (30s). | Dùng TLS Pinning + Lock refresh token, tái sử dụng `requests.Session` giữ TLS keep-alive, fallback gửi từng event và xử lý `X-Device-Revoked: 1`. | Heartbeat nhận `401` + `X-Device-Revoked: 1` → mở khóa máy, xóa dữ liệu và tự gỡ Agent. |
| `agent/core/command_listener.py` | Duy trì kết nối WebSocket (`wss://.../commands/ws/{device_id}`) nhận lệnh khẩn `< 5s` (`CommandListener`). | Ép TLS 1.2+ kèm kiểm tra SHA-256 peer cert, tự refresh JWT khi close code `4401` và backoff+jitter khi rớt mạng. | Phụ huynh bấm "Mở khóa" trên Web → WS nhận `{"type": "unlock"}` và mở khóa trong ~1–2s. |
| `agent/core/backoff.py` | Tính thời gian chờ thử lại lũy thừa có giới hạn trần (`compute_backoff_with_jitter`) khi mất kết nối. | Cộng jitter ngẫu nhiên dương `[0, +ratio]` rải đều thời điểm retry của `command_listener` & `sync_client`, tránh Thundering Herd. | `base=5s`, trần `300s`, jitter `20%`: lần 1 chờ `5–6s`, lần 3 chờ `20–24s`, lần 8 chạm trần `300–360s`. |
| `agent/core/network_constants.py` | Tập trung hằng số IP/cổng thực tế (`HTTPS_API_PORT`, `DNS_PROXY_PORT`, `IPC_PORT`, `DOH_UPSTREAM_HOST`, `LOOPBACK_IP`). | Dùng trực tiếp trong `dns_proxy`, `firewall`, `ipc_server`, `network_diag`, `tray`, và khai báo `NetworkComponent`/`NetworkFlow`. | `HTTPS_API_PORT=8443`, `DNS_PROXY_PORT=53`, `IPC_PORT=17321`, `DOH_UPSTREAM_HOST="94.140.14.14"`. |
| `agent/shared_utils/*` | Bộ 4 module logic đồng bộ bản sao 100% với `app/shared_utils/` của Server. | Gồm `app_names.py` (dùng bởi `app_controller`/`app_display`), `schedule_utils.py` (`screen_time`/`policy_bridge`), `request_limits.py` (`ipc_server`) và `policy_history.py` (`kid_text`). | `schedule_utils.is_allowed_now()` khóa ngoài giờ trong `<= 5s`; `app_names` đọc PE `"Apex Legends"`. |
| `agent/core/network_diag.py` | Chẩn đoán kết nối L2/L3/L4 trên máy trẻ (`run_full_diagnostics`). | Song song kiểm tra bảng ARP (`arp -a`), Ping ICMP Gateway/WAN, mở cổng TCP Server và phân loại vùng lỗi (`classify_connectivity`). | Ping Gateway OK, Server TCP `:8443` fail → `classify_connectivity` báo lỗi kết nối tới Server. |
| `agent/core/tray_watchdog.py` | Cơ chế chống lạm dụng NT1/F5: giám sát heartbeat từ Tray UI (`TrayWatchdog`). | Nếu tiến trình Tray tắt quá `HEARTBEAT_TIMEOUT_SEC = 30s`, watchdog gọi `stop_enforcement_only()` dừng áp đặt luật. | Chạy `taskkill /F /IM OGKAgentTray.exe` và đợi `30s` → Agent ghi log `CRITICAL` rồi ngừng chặn. |

#### c) Bộ lọc Web DNS Proxy (`agent/core/dns_proxy/`) & Chống lách luật Firewall (`agent/core/firewall/`)

| Tệp | Nhiệm vụ chính | Việc phụ & Chi tiết xử lý | Ví dụ minh họa (Sample) |
|---|---|---|---|
| `dns_proxy/server.py` | UDP DNS Proxy đa luồng tại `127.0.0.1:53` (`DNSProxyServer`), lọc theo thứ tự: `NT6 → DoH → Khóa → SafeSearch → Rule → Upstream`. | Cache `DomainMatcher` theo `domain_rules`, xử lý SERVFAIL gọn không parse lại và đẩy event log về `policy_bridge`. | Truy vấn `facebook.com` lúc bị chặn → trả `NXDOMAIN` và ghi 1 event `blocked_domain`. |
| `dns_proxy/domain_matcher.py` | Phân loại và quyết định `allow > block > category` (`DomainMatcher`), hỗ trợ wildcard/subdomain. | Tự lập chỉ mục nhãn ngược tra cứu $O(\text{labels})$, chuẩn hóa luật nhập và rút gọn tên miền `eTLD+1` (`extract_registrable_domain`). | Luật chặn `facebook.com` tự khớp luôn `m.facebook.com`; `"https://sub.youtube.com/watch?v=1"` → `eTLD+1 = "youtube.com"`. |
| `dns_proxy/dns_packet.py` | Phân tích và đóng gói gói tin DNS nhị phân RFC 1035 bằng `struct` (`parse_query`, `parse_full_message`). | Chống vòng lặp con trỏ nén DNS, dựng gói `NXDOMAIN`, `SERVFAIL`, `NODATA`, `A`, `CNAME+A` và ghi đè `Transaction ID`. | Gặp truy vấn `AAAA` vào Google khi ép SafeSearch → gọi `build_nodata_response()` trả 0 Answer. |
| `dns_proxy/safesearch.py` | Ép SafeSearch ở tầng DNS cho Google, YouTube, Bing, DuckDuckGo (`build_safesearch_response`). | Trả `CNAME + A` tới VIP SafeSearch và trả `NODATA` cho `AAAA`/`HTTPS` để tránh bypass qua IPv6/HTTP3. | `nslookup www.google.com 127.0.0.1` → trả `CNAME forcesafesearch.google.com` (`216.239.38.120`). |
| `dns_proxy/sinkhole.py` | Trả `NXDOMAIN` cho tên miền bị chặn và đẩy thông báo minh bạch NT4 (`DomainSinkhole`). | Đổi mã nhóm sang mô tả tiếng Việt dễ hiểu (`_humanize_block_reason`) và debounce 15 giây chống spam popup. | Chặn `tiktok.com` (nhóm `social_media`) → trả `NXDOMAIN` và toast *"Mạng xã hội đang bị hạn chế"*. |
| `dns_proxy/upstream_resolver.py` | Chuyển tiếp truy vấn DNS hợp lệ ra upstream/DoH kèm bộ nhớ đệm LRU an toàn luồng (`UpstreamResolver`). | Khớp Transaction ID, tôn trọng TTL (giới hạn sàn/trần) và tự fallback sang `TCP/53` khi UDP bị cắt ngắn `TC=1`. | Truy vấn lặp `khanacademy.org` trong TTL → trả ngay từ LRU cache không cần hỏi mạng ngoài. |
| `dns_proxy/doh_upstream.py` | Gửi truy vấn DNS thô RFC 1035 qua HTTPS POST chuẩn RFC 8484 (`DoHUpstreamClient`). | Ép TLS 1.2+ tới máy chủ DoH tin cậy (`94.140.14.14:443`) giúp DNS Proxy không bị rule chặn cổng 53 tự khóa mình. | Chuyển tiếp gói query `edu.vn` qua `https://94.140.14.14/dns-query` để lấy IP chuẩn xác. |
| `dns_proxy/blocklist_loader.py` | Nạp `domain_categories.csv` (219 mục / 6 nhóm) thành `{domain: category}` (`load_category_map`). | Định vị CSV cả ở dev lẫn bản đóng gói PyInstaller (`resolve_default_categories_csv`) và đọc nhóm chặn theo `age_preset`. | Nhóm tuổi `6-11` mặc định chặn `["social_media", "gaming", "inappropriate"]`. |
| `dns_proxy/netsh_config.py` | Trỏ DNS card mạng Windows về `127.0.0.1` / `::1` và khôi phục DNS gốc (`set_dns_to_localhost`, `restore_dns`). | Bỏ qua card ảo (`_is_virtual_adapter`), lưu backup DNS gốc 1 lần để tự sửa sau crash và chạy `ipconfig /flushdns`. | Khi Agent khởi động: sao lưu DNS `192.168.1.1` → đặt DNS thành `127.0.0.1`; tắt Agent trả lại `192.168.1.1`. |
| `dns_proxy/policy_bridge.py` | Cầu nối cung cấp policy/trạng thái khóa cho `DNSProxyServer` (`DNSPolicyBridge`). | Áp dụng `FailModeEvaluator`, kiểm tra lịch 7×48 và debounce ghi nhận sự kiện `domain_query`/`blocked_domain`. | Trẻ mở 1 trang web kéo 20 asset → debounce chỉ ghi 1 event `domain_query` theo `eTLD+1`. |
| `dns_proxy/worker.py` | Quản lý vòng đời bật/tắt cả listener IPv4 và IPv6 của DNS Proxy (`DNSProxyWorker`). | Theo dõi đổi luật/khóa máy trong luồng nền để xóa cache DNS OS/LRU ngay lập tức và phối hợp tắt DoH trình duyệt. | Phụ huynh vừa bấm chặn `example.org` → watcher phát hiện đổi `_rules_key()` → flush cache DNS ngay. |
| `firewall/rule_manager.py` | Quản lý thêm/xóa rule Windows Firewall tiền tố `OpenGuardKids_` qua `netsh advfirewall` (`FirewallRuleManager`). | Chạy lũy đẳng (idempotent), hỗ trợ rollback nếu thêm lô rule lỗi giữa chừng và `teardown()` dọn sạch khi tắt Agent. | Thêm 5 rule trong 1 giao dịch, rule thứ 4 lỗi → tự xóa 3 rule vừa tạo để tránh hỏng mạng. |
| `firewall/dns_lockdown.py` | Khóa cổng DNS `53` chiều đi (UDP/TCP) để chống trẻ tự đổi DNS sang `8.8.8.8` (`DNSLockdown`). | Ghi Registry HKLM `DnsOverHttpsMode='off'` cho Chrome/Edge và chuyển resolver nội bộ sang DoH RFC 8484. | Sau khi bật `enable()`: chạy `nslookup google.com 8.8.8.8` bị Firewall chặn, Chrome tắt Secure DNS. |
| `firewall/doh_domain_hook.py` | Chặn tên miền khởi tạo (bootstrap) của các dịch vụ DoH công cộng ngay ở DNS Proxy (`inject_doh_domain_blocks`). | Tự chèn nhóm `"doh"` và danh sách domain DoH phổ biến vào bản sao `domain_rules`. | Trình duyệt hỏi IP của `dns.google` hay `cloudflare-dns.com` → bị DNS Proxy từ chối ngay. |
| `firewall/doh_dot_block.py` | Tạo rule Firewall chặn DNS-over-TLS (`TCP/853`) và IP các máy chủ DoH công cộng (`TCP/UDP 443`) (`DoHDoTBlocker`). | Ngăn các ứng dụng/trình duyệt kết nối thẳng tới IP DoH/DoT để vượt mặt DNS Proxy. | Kết nối trực tiếp tới `1.1.1.1:853` (DoT) hoặc `8.8.8.8:443` bị rule `OpenGuardKids_Block_*` chặn. |
| `firewall/hosts_guard.py` | Giám sát tính toàn vẹn tệp `hosts` của Windows (`HostsGuard`). | So sánh SHA-256 gốc (`compute_hosts_hash`) và phát hiện các dòng ánh xạ tĩnh ngoài `localhost` (`scan_hosts_overrides`). | Thêm dòng `"1.2.3.4 facebook.com"` vào tệp `hosts` → `check_integrity()` phát hiện override ngay. |
| `firewall/vpn_proxy_detect.py` | Quét minh bạch card mạng VPN ảo và tiến trình proxy (`VpnProxyMonitor`). | Tránh báo lặp cùng 1 phát hiện, hỗ trợ bật/đọc các dòng `DROP` cổng DNS/DoT/DoH từ `pfirewall.log`. | Bật `openvpn.exe` hoặc xuất hiện adapter `Wintun` → ghi nhận `BypassFinding` minh bạch. |

#### d) Dịch vụ Nền (`agent/service/`) & Giao diện Khay hệ thống (`agent/tray/`)

| Tệp | Nhiệm vụ chính | Việc phụ & Chi tiết xử lý | Ví dụ minh họa (Sample) |
|---|---|---|---|
| `agent/service/agent_runtime.py` | Điều phối trung tâm của Windows Service (`AgentRuntime`): bật DB, ACL, IPC, Watchdog, mạng & enforcement. | Xử lý lệnh WS/heartbeat (`lock_device`, `unlock_device`, `add_extra_minutes`, `wipe_local_data`), nhận telemetry Tray và tự gỡ khi bị thu hồi (`handle_device_removed`). | Nhận lệnh `unlock` → mở khóa, tạm cho vượt khung giờ và cập nhật snapshot `/status`. |
| `agent/service/windows_service.py` | Lớp Windows Service `OGKAgentService` (`SvcDoRun`, `SvcStop`) chạy quyền `LocalSystem` & CLI đa năng. | Đếm số lần restart bất thường (`MAX_AUTO_RESTARTS`), gửi `POST /policy/disconnect/{id}` khi dừng/quá ngưỡng và xử lý `--install`/`--setup-acl`/`run_console`. | Bấm Stop trong `services.msc` → `SvcStop` báo `"service_manager_stop"` lên Server ngay lập tức. |
| `agent/service/install_service.py` | Cài đặt, cấu hình khôi phục tự động (SCM recovery) và gỡ bỏ Windows Service `OGKAgent`. | Đặt SCM tự restart sau `10s` khi bị kill (`configure_recovery_actions`) và tách tiến trình tự xóa hoàn toàn khi bị revoke (`trigger_self_uninstall`). | Chạy `install_and_start_service()` → Service `OGKAgent` chạy ngầm và tự sống lại sau `10s` nếu bị kill. |
| `agent/tray/tray_app.py` | Chạy icon khay hệ thống `pystray` (`OpenGuardTrayApp`) luôn hiển thị và **không có nút Thoát (NT1/F5)**. | Tái sử dụng `requests.Session`, gửi telemetry mỗi giây (`Win+L`/idle/foreground), gọi `LockWorkStation()`, đổi màu icon/tooltip và mở menu 5 mục. | Còn `<= 10p` icon chuyển chấm vàng cảnh báo; hết giờ nhận `should_lock=True` → gọi `LockWorkStation()`. |
| `agent/tray/ipc_client.py` | Đóng gói các lời gọi HTTP loopback từ Tray Session sang Service `127.0.0.1:17321` (`IPCClient`). | Tự đọc token từ `IPC_DIR\ipc_token.txt` và đính kèm header `X-IPC-Token` cho `/status`, `/notifications`, `/today-usage`, `/request-extra-time`... | `client.request_extra_time(15)` gửi `POST /request-extra-time` với `{"minutes": 15}` về Service. |
| `agent/tray/notification_poller.py` | Luồng nền `tray-notif-poller` thăm dò `GET /notifications` định kỳ (`NotificationPoller`). | Lấy thông báo từ hàng đợi Service, định dạng tiếng Việt qua `popup_ui` và bật toast không chặn luồng chính. | Poll thấy 1 event `blocked_app` → lập tức bật toast *"Ứng dụng đã bị chặn..."* ở góc màn hình. |
| `agent/tray/popup_ui.py` | Hiển thị giao diện Tkinter cho trẻ: Toast NT4, báo chặn nhầm, chẩn đoán mạng và Mini Dashboard *"Hôm nay em đã dùng gì?"*. | Cửa sổ Dashboard là single-instance tự làm mới mỗi 5s; tự suy ra màu/huy hiệu cảnh báo (`_infer_style`) và bảng chẩn đoán trực quan. | Khi bị chặn web: bật toast góc phải dưới kèm nút *"Báo trang bị chặn nhầm"* cho trẻ bấm gửi đơn. |
| `agent/tray/kid_text.py` | Biến dữ liệu kỹ thuật thành câu chữ tiếng Việt nhẹ nhàng kèm emoji cho trẻ (F3/NT4). | Kết xuất trang HTML `/transparency` (`render_today_page`) có phân trang độc lập (`_pager_html`), tổng hợp phút còn lại và lịch sử đổi luật. | Mở `http://127.0.0.1:17321/transparency?token=...` → hiện trang *"Hôm nay em đã dùng gì?"* cùng emoji app. |

---

## 4. Cấu trúc Gói cài đặt OGK Setup (`OpenGuardKids-Agent-Setup.zip`)

Đây là bộ cài đặt độc lập do Server đóng gói động qua `GET /enroll/agent-bundle` (`app/routers/enroll.py`) để tải về và giải nén trực tiếp trên máy trẻ (không cần cài Python):

```text
OpenGuardKids-Agent-Setup/
├── certs/
│   ├── ca.crt                  # Chứng chỉ Root CA của Server dùng xác thực chuỗi TLS
│   └── server.crt              # Chứng chỉ TLS công khai của Server dùng cho Certificate Pinning (SHA-256)
├── agent_bootstrap.json        # Cấu hình địa chỉ kết nối ban đầu (`server_host`, `server_port`)
├── OGKAgent.exe                # Chương trình chính (`--enroll`, `--setup-acl`, `--install`, `--uninstall` và Windows Service)
├── OGKAgentTray.exe            # Ứng dụng System Tray UI chạy trong User Session, nhận thông báo NT4 & thực thi khóa màn hình
├── README_INSTALL.txt          # Hướng dẫn nhanh các bước giải nén, chạy `setup.bat` và gỡ cài đặt
├── run_hidden.vbs              # Script VBScript khởi chạy ngầm `OGKAgent.exe` (fallback khi không dùng Service)
├── setup.bat                   # Script cài đặt chính (Run as administrator): dọn bản cũ → nhập mã 8 ký tự → siết ACL → cài Service + mở Tray
├── start_hidden.bat            # Script khởi chạy lại nhanh `sc start OGKAgent` & `OGKAgentTray.exe` (không cần ghép đôi lại)
└── uninstall.bat               # Script gỡ cài đặt sạch (Run as administrator): tắt Tray, gỡ Service & xóa cấu hình tự khởi động
```

---

## 5. Cấu trúc & Nhiệm vụ từng tệp `openguard-web/` (Frontend React SPA)

```text
openguard-web/
├── index.html / vite.config.js     # HTML gốc & cấu hình Vite proxy API/WebSocket tới Server `:8443`
├── package.json                    # Dependencies React 19 / Vite 6 (`npm.cmd run build`)
└── src/
    ├── main.jsx                    # Điểm mount React App kèm `I18nProvider`
    ├── App.jsx                     # Shell ứng dụng, điều hướng 3 vai trò & polling cảnh báo thiết bị 5s
    ├── i18n.jsx                    # Kho chuỗi tiếng Việt chuẩn hóa toàn giao diện Web (`VI_TEXT`)
    ├── icons.jsx / styles.css      # Bộ icon SVG nội tuyến và hệ thống giao diện Dark Theme
    ├── KidTodayCard.jsx            # Thẻ "Hôm nay em đã dùng gì?" thân thiện cho trẻ
    ├── KidRulesCard.jsx            # Thẻ "Bố mẹ đã đổi luật gì?" diễn giải lịch sử thay đổi luật
    ├── UsageBarChart.jsx           # Biểu đồ cột SVG thống kê thời lượng dùng máy theo ngày / tuần
    ├── api/
    │   └── client.js               # Fetch wrapper tự gắn cookie `credentials: include` & `X-CSRF-Token`
    ├── components/
    │   └── TotpCard.jsx            # Thẻ bật/tắt bảo mật 2 lớp TOTP 2FA (QR SVG & 8 mã khôi phục)
    └── pages/
        ├── AdminPage.jsx           # Giao diện Quản trị viên (`admin`)
        ├── AuditPage.jsx           # Giao diện Nhật ký Kiểm toán (`parent` & `child-view`)
        ├── LoginPage.jsx           # Trang Đăng nhập Phụ huynh/Admin (+ bước 2FA) & Trẻ em
        ├── OverviewPage.jsx        # Trang Tổng quan Gia đình & Điều khiển thiết bị
        ├── PolicyEditorPage.jsx    # Trang Soạn Luật, Lịch tuần 7×48, Lọc App/Web & Lịch sử đổi luật
        ├── ReportsPage.jsx         # Trang Báo cáo sử dụng, Heatmap 15p & Xóa dữ liệu riêng tư F3
        ├── RequestsPage.jsx        # Trang Duyệt yêu cầu xin thêm giờ / báo chặn nhầm NT3
        └── RewardsPage.jsx         # Trang Giao & Duyệt nhiệm vụ thưởng giờ F1
```

### Chi tiết vai trò từng tệp trong `openguard-web/`

| Tệp | Nhiệm vụ chính | Việc phụ & Chi tiết xử lý | Ví dụ minh họa (Sample) |
|---|---|---|---|
| `vite.config.js` | Cấu hình dev server Vite (`:5173`) và reverse proxy API/WS sang Backend `:8443`. | Gỡ thuộc tính `; Secure` khỏi `Set-Cookie` khi proxy dev để Hyper-V VM truy cập HTTP (`http://<HOST_VETH_IP>:5173`) vẫn lưu được cookie. | Browser gọi `/auth/login` ở `:5173` → Vite tự chuyển tiếp tới `https://localhost:8443/auth/login`. |
| `src/api/client.js` | Cung cấp `apiRequest()` và đối tượng `api` gom toàn bộ endpoint gọi Backend. | Tự lưu/gắn `X-CSRF-Token` từ `sessionStorage` cho `POST`/`DELETE`, gửi `credentials: "include"` và chuẩn hóa thông báo lỗi HTTP. | `api.updateDevicePolicy(id, content)` tự động đính kèm cookie phiên + `X-CSRF-Token`. |
| `src/App.jsx` | Khung ứng dụng chính kiểm tra `/auth/me`, phân luồng 3 vai trò (`admin`/`parent`/`child-view`) & sidebar. | Poll `GET /devices/alerts` mỗi `5s` hiển thị banner cảnh báo đỏ, hỗ trợ bấm *Đã hiểu* (`ack`) và bật chế độ *Xem thử như Trẻ*. | Khi nhận alert `service_manager_stop` → hiện banner đỏ trên đầu trang cho đến khi bấm *Đã hiểu*. |
| `src/i18n.jsx` | Cung cấp `I18nProvider` & `useI18n` (`t(key, vars)`) chứa từ điển tiếng Việt chuẩn hóa (`VI_TEXT`). | Hỗ trợ chèn biến động (`{device}`, `{n}`, `{name}`) cho thông báo cảnh báo an ninh, thẻ trẻ em và nhãn UI. | `t("kidBlocked", { n: 2 })` → `"Hôm nay có 2 lần trang web hoặc ứng dụng bị chặn..."`. |
| `src/icons.jsx` & `src/styles.css` | Cung cấp icon SVG thuần (`IconShield`, `IconGrid`, `IconInbox`...) và stylesheet Dark Theme responsive. | Tự dựng icon nội tuyến nhẹ, không phụ thuộc thư viện icon hay CDN ngoài khi chạy mạng nội bộ/lab. | Dùng `<IconShield size={20} />` ở thanh bên và hệ thống class `.card`, `.badge-deny` trong CSS. |
| `src/components/TotpCard.jsx` | Thẻ quản lý bảo mật 2 lớp **TOTP 2FA** nhúng trong trang Tổng quan phụ huynh. | Kiểm tra trạng thái (`/auth/totp/status`), hiện QR SVG để quét Authenticator, cấp 8 backup code và cho phép tắt 2FA khi nhập lại mật khẩu + OTP. | Bấm *Kích hoạt TOTP 2FA* → quét QR → nhập `123456` → hiện 8 mã dự phòng dùng 1 lần. |
| `src/pages/LoginPage.jsx` | Trang đăng nhập hợp nhất cho **Phụ huynh / Admin** và tab **Trẻ em (Chỉ đọc)** (`child-view`). | Tự chuyển sang bước 2 nhập OTP / backup code khi nhận `requires_totp` và hỗ trợ trẻ nhập mã 8 ký tự. | Nhập đúng email/mật khẩu có 2FA → form chuyển sang ô nhập 6 số OTP gọi `/auth/login/totp`. |
| `src/pages/AdminPage.jsx` | Màn hình dành riêng cho vai trò `admin` quản trị tài khoản gia đình. | Liệt kê phụ huynh phân trang (10/trang) kèm số bé/thiết bị, kiểm tra mật khẩu `>= 10` ký tự, mở khóa brute-force và tạo hồ sơ trẻ. | Tài khoản phụ huynh bị khóa sau 5 lần sai → Admin bấm *Mở khóa* để đặt lại trạng thái. |
| `src/pages/OverviewPage.jsx` | Trang Tổng quan phụ huynh: quản lý trẻ, trạng thái máy online/offline và điều khiển nhanh. | Tạo bé mới, sinh mã ghép đôi 8 ký tự + countdown + tick đồng thuận Nghị định 13/2023, tải `.zip`, tạo mã trẻ em, gửi lệnh WS và xóa máy. | Bấm *Khóa ngay* trên thẻ thiết bị → gọi `POST /commands/send/{id}` và hiện toast xác nhận. |
| `src/pages/PolicyEditorPage.jsx` | Trình soạn thảo Policy đầy đủ cho từng thiết bị và xem lịch sử các phiên bản luật. | Chỉnh hạn mức ngày/cuối tuần, lưới lịch `7×48`, chế độ app `Blacklist`/`Whitelist` (tên/path/SHA-256), ngân sách nhóm, lọc web + SafeSearch và lịch sử. | Dán SHA-256 của `notepad.exe` vào luật chặn + chọn ô `21:00–21:30` khóa (`B`) → bấm *Lưu & Áp dụng*. |
| `src/pages/ReportsPage.jsx` | Trang báo cáo hoạt động theo múi giờ người xem và nút xóa toàn bộ dữ liệu F3. | Hiển thị số liệu ngày, biểu đồ 7 ngày, heatmap 15p (4 ngày), Top App/Domain, lượt chặn, nhúng thẻ trẻ em và gọi `wipeChildData`. | Mở báo cáo của Bé An → hiện cột `Google Chrome: 45p`, `youtube.com: 12 lượt` + nút đỏ xóa dữ liệu. |
| `src/pages/RequestsPage.jsx` | Tiếp nhận và xử lý đơn **Xin thêm giờ** / **Báo chặn nhầm** do trẻ gửi từ Tray (NT3). | Làm sạch tên miền (`formatRequestSubject`), tách trạng thái chờ/duyệt/từ chối/hết hạn và gửi quyết định trực tiếp. | Đơn báo chặn nhầm `hocmai.vn` → bấm *Duyệt* → tự mở khóa trang đó cho bé. |
| `src/pages/RewardsPage.jsx` | Quản lý **Nhiệm vụ thưởng giờ (F1)** cho cả `parent` và `child-view`. | Phụ huynh giao mới, duyệt/từ chối hoặc xóa; trẻ (`child-view`) nhập ghi chú ngắn và bấm *Con đã làm xong*. | Giao việc *"Rửa chén +15p"* → bé nộp *"Con xong rồi"* → phụ huynh duyệt để Agent cộng `+15p`. |
| `src/pages/AuditPage.jsx` | Hiển thị bảng Nhật ký Kiểm toán chỉ đọc minh bạch cho cả phụ huynh và trẻ (NT5). | Tự format JSON `old_value` & `new_value` dễ đọc (`prettyValue`) và cho phụ huynh lọc theo từng bé. | Dòng `Cập nhật Luật` hiển thị rõ `Giá trị cũ: 90p` và `Giá trị mới: 60p` kèm IP nguồn. |
| `src/KidTodayCard.jsx`, `src/KidRulesCard.jsx` & `src/UsageBarChart.jsx` | Bộ thẻ minh bạch ngôn ngữ trẻ em (NT5) và biểu đồ cột SVG tái sử dụng. | Đổi phút sang lời văn tự nhiên, gắn emoji app, diễn giải diff lịch sử luật từ `/audit` và tự chia mốc trục biểu đồ. | `KidTodayCard` hiển thị *"Hôm nay em đã dùng máy 45 phút"* kèm `UsageBarChart` 7 ngày gần nhất. |

---

> **Bước tiếp theo:** Xem [cau_truc_thu_muc/giai_thich_chi_tiet_tung_module.md](./cau_truc_thu_muc/giai_thich_chi_tiet_tung_module.md) để đọc luồng hoạt động sâu kèm ví dụ Input/Output, hoặc xem [01 — Hướng dẫn Khởi chạy Dự án](./01_huong_dan_chay_du_an.md) để cài đặt và chạy thử.
