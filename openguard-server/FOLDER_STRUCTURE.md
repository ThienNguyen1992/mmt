# Cấu trúc thư mục `openguard-server`

Tài liệu mô tả cấu trúc thư mục và vai trò từng tệp trong **OpenGuard Kids Backend Server** (`FastAPI + SQLite WAL + TLS 1.2+ + WebSocket`).

## 1. Cây thư mục tổng quan

```text
openguard-server/
├── .env.example
├── .gitignore
├── README.md
├── conftest.py
├── pyproject.toml
├── pytest.ini
├── requirements.txt
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── database.py
│   ├── main.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── crypto.py
│   │   ├── csrf.py
│   │   ├── dashboard_auth.py
│   │   ├── deps.py
│   │   ├── helpers.py
│   │   ├── rate_limit.py
│   │   ├── security.py
│   │   └── ws_manager.py
│   ├── models/
│   │   ├── __init__.py
│   │   ├── app_name.py
│   │   ├── audit.py
│   │   ├── child.py
│   │   ├── child_request.py
│   │   ├── device.py
│   │   ├── device_alert.py
│   │   ├── enrollment.py
│   │   ├── event.py
│   │   ├── misc.py
│   │   ├── parent.py
│   │   ├── policy.py
│   │   └── reward_task.py
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── admin.py
│   │   ├── audit.py
│   │   ├── auth.py
│   │   ├── commands.py
│   │   ├── dashboard.py
│   │   ├── enroll.py
│   │   ├── events.py
│   │   ├── policy.py
│   │   ├── privacy.py
│   │   ├── reports.py
│   │   ├── requests.py
│   │   └── rewards.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── enroll.py
│   │   ├── event.py
│   │   ├── heartbeat.py
│   │   ├── policy.py
│   │   └── reward.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── audit_service.py
│   │   ├── policy_service.py
│   │   ├── report_service.py
│   │   └── retention_service.py
│   └── shared_utils/
│       ├── __init__.py
│       ├── app_names.py
│       ├── policy_history.py
│       ├── request_limits.py
│       └── schedule_utils.py
├── certs/
│   ├── ca.crt / ca.key
│   ├── policy_ed25519_private.pem / policy_ed25519_public.pem
│   └── server.crt / server.key
├── data/
│   ├── domain_categories.csv
│   └── test_domains_50.csv
├── deploy/
│   ├── Dockerfile
│   ├── docker-compose.yml
│   └── openguard-server.service
├── scripts/
│   ├── __init__.py
│   ├── generate_lab_certs.py
│   ├── seed_demo_data.py
│   └── validate_domain_categories.py
└── tests/
    ├── acceptance/
    ├── integration/
    ├── security/
    └── test_*.py
```

---

## 2. Chi tiết vai trò từng tệp

### Thư mục gốc `openguard-server/`
- `.env.example`: Tệp mẫu khai báo biến môi trường (khóa bí mật, DB URL, TLS, timeout phiên, `UNLOCK_DEFAULT_EXTRA_MINUTES`).
- `.gitignore`: Loại trừ `.venv`, `*.db`, khóa TLS/PEM và cache khỏi Git.
- `README.md`: Hướng dẫn cài đặt môi trường, chạy `uvicorn` và chạy `pytest`/`ruff`/`black`.
- `conftest.py`: Cấu hình fixture pytest dùng chung (CSDL tạm, biến môi trường test) cho toàn bộ `openguard-server/tests`.
- `pyproject.toml`: Cấu hình rule kiểm tra định dạng/lint (`black`, `ruff` với `line-length = 100`) và độ phủ coverage (`>= 70%`).
- `pytest.ini`: Cấu hình mặc định khi chạy `pytest`.
- `requirements.txt`: Danh sách thư viện Python phụ thuộc của Server (FastAPI, SQLAlchemy, PyJWT, cryptography, Argon2, slowapi...).

### `app/` — Khởi tạo & cấu hình ứng dụng
- `app/__init__.py`: Đánh dấu `app` là package Python.
- `app/config.py`: Đọc, xác thực và cung cấp cấu hình môi trường, mạng, bảo mật và chính sách từ `.env` qua Pydantic `Settings`.
- `app/database.py`: Khởi tạo SQLAlchemy `engine`, `SessionLocal`, lớp `Base` và cấu hình PRAGMA (`WAL`, `foreign_keys=ON`, `busy_timeout=5000`) cho SQLite.
- `app/main.py`: Điểm khởi chạy ứng dụng FastAPI, gắn middleware rate-limit, đăng ký các API router và vòng đời tác vụ nền (`retention_service`).

### `app/core/` — Bảo mật, xác thực, WebSocket & tiện ích lõi
- `app/core/__init__.py`: Đánh dấu `app.core` là package Python.
- `app/core/crypto.py`: Cung cấp các hàm mật mã học AES-256-GCM, băm SHA-256 bí mật thiết bị và ký/xác minh chữ ký số Ed25519.
- `app/core/csrf.py`: Sinh và kiểm tra mã CSRF token gắn với phiên đăng nhập để bảo vệ các API ghi dữ liệu.
- `app/core/dashboard_auth.py`: Cung cấp helper xác thực cookie phiên (`ogk_session`), phân quyền phụ huynh/chế độ trẻ và sinh CSRF token cho Dashboard API.
- `app/core/deps.py`: Định nghĩa các FastAPI dependency xác thực phiên người dùng (`parent`/`child-view`) và thiết bị Agent qua Bearer JWT.
- `app/core/helpers.py`: Tiện ích chuẩn hóa UTC (`as_utc`), lấy IP client (`get_client_ip`) và kiểm tra quyền sở hữu chống IDOR (`get_owned_child`, `get_owned_device`).
- `app/core/rate_limit.py`: Khởi tạo bộ giới hạn tần suất gọi API (`slowapi.Limiter`) theo địa chỉ IP nguồn.
- `app/core/security.py`: Xử lý băm/kiểm tra mật khẩu Argon2, sinh/giải mã JWT thiết bị, token ghép nối và ký chính sách Ed25519.
- `app/core/ws_manager.py`: Quản lý kết nối WebSocket thời gian thực và hàng đợi lệnh chờ khi thiết bị ngoại tuyến.

### `app/models/` — Mô hình bảng SQLite / SQLAlchemy ORM
- `app/models/__init__.py`: Tập hợp và export toàn bộ ORM model để đăng ký metadata của `Base`.
- `app/models/app_name.py`: Mô hình bảng `app_display_names` lưu ánh xạ tên tiến trình sang tên hiển thị thân thiện từ máy trẻ.
- `app/models/audit.py`: Mô hình bảng `audit_logs` lưu vết các thao tác quản trị nhạy cảm của phụ huynh (append-only).
- `app/models/child.py`: Mô hình bảng `children` quản lý hồ sơ trẻ em với tên hiển thị được mã hóa AES-256-GCM.
- `app/models/child_request.py`: Mô hình bảng `child_requests` lưu yêu cầu xin thêm giờ hoặc báo chặn nhầm từ trẻ em (NT3).
- `app/models/device.py`: Mô hình bảng `devices` quản lý thiết bị Windows Agent và dấu vân tay phần cứng mã hóa AES-256-GCM.
- `app/models/device_alert.py`: Mô hình bảng `device_alerts` ghi nhận cảnh báo sự cố từ thiết bị (tắt dịch vụ, mất kết nối).
- `app/models/enrollment.py`: Mô hình bảng `enrollment_codes` quản lý mã ghép nối một lần và bằng chứng đồng thuận phụ huynh (Nghị định 13/2023).
- `app/models/event.py`: Mô hình bảng `events` và enum `EventType` lưu nhật ký sử dụng ứng dụng/tên miền chuẩn hóa NT2.
- `app/models/misc.py`: Mô hình bảng `sessions` và `refresh_tokens` phục vụ quản lý phiên Web và làm mới JWT cho Agent.
- `app/models/parent.py`: Mô hình bảng `parents` lưu tài khoản phụ huynh cùng hàm sinh UUID và thời gian UTC mặc định.
- `app/models/policy.py`: Mô hình bảng `policies` lưu các phiên bản chính sách JSON kèm chữ ký xác thực Ed25519.
- `app/models/reward_task.py`: Mô hình bảng `reward_tasks` lưu nhiệm vụ thưởng giờ F1 do phụ huynh giao và duyệt.

### `app/routers/` — Các nhóm API Endpoint
- `app/routers/__init__.py`: Đánh dấu `app.routers` là package Python.
- `app/routers/admin.py`: Quản trị tài khoản phụ huynh (`/admin/*`), mở khóa brute-force và tạo hồ sơ trẻ.
- `app/routers/audit.py`: Cung cấp endpoint JSON chỉ đọc `/audit` để phụ huynh hoặc chế độ `child-view` tra cứu nhật ký kiểm toán.
- `app/routers/auth.py`: Xử lý đăng ký, đăng nhập phụ huynh, khóa tạm khi sai mật khẩu, chuyển phiên `child-view` và đăng xuất.
- `app/routers/commands.py`: Quản lý kết nối WebSocket thời gian thực và API gửi lệnh khẩn cấp từ phụ huynh xuống thiết bị Agent.
- `app/routers/dashboard.py`: Cung cấp các JSON API phục vụ React Dashboard như `/auth/me`, tổng quan trẻ, cảnh báo thiết bị và policy.
- `app/routers/enroll.py`: Tạo mã ghép đôi 8 ký tự, xác thực ghép đôi thiết bị, làm mới/thu hồi token và đóng gói `.zip` cài đặt Agent độc lập.
- `app/routers/events.py`: Tiếp nhận hàng loạt sự kiện hoạt động từ Agent có chống trùng idempotency và tự sinh yêu cầu mở khóa (NT3).
- `app/routers/policy.py`: Cập nhật/tải chính sách bảo vệ ký Ed25519, xử lý heartbeat định kỳ và ghi nhận cảnh báo ngắt kết nối Agent.
- `app/routers/privacy.py`: Hỗ trợ phụ huynh xóa toàn bộ dữ liệu hoạt động của trẻ và xuất báo cáo minh bạch JSON (F3/NT5).
- `app/routers/reports.py`: Cung cấp các API báo cáo thống kê sử dụng theo ngày, tuần, top app/domain và mục bị chặn có kiểm tra quyền chống IDOR.
- `app/routers/requests.py`: Liệt kê và xử lý phê duyệt/từ chối yêu cầu xin thêm thời gian hoặc báo chặn nhầm từ trẻ (NT3).
- `app/routers/rewards.py`: Quản lý và duyệt nhiệm vụ thưởng giờ (`/rewards/*`) tự động cộng phút qua WebSocket.

### `app/schemas/` — Kiểm tra & chuẩn hóa dữ liệu Pydantic
- `app/schemas/__init__.py`: Đánh dấu `app.schemas` là package Python.
- `app/schemas/auth.py`: Schema Pydantic kiểm tra dữ liệu đăng ký, đăng nhập phụ huynh và chuyển chế độ `child-view`.
- `app/schemas/enroll.py`: Schema Pydantic cho quy trình sinh mã ghép nối thiết bị, đăng ký Agent và làm mới Access Token.
- `app/schemas/event.py`: Schema Pydantic cho đồng bộ lô sự kiện từ Agent, chặn URL đầy đủ trong `subject` theo quy tắc NT2.
- `app/schemas/heartbeat.py`: Schema Pydantic cho gói tin nhịp tim định kỳ (Heartbeat) và báo cáo ngắt dịch vụ Agent.
- `app/schemas/policy.py`: Schema Pydantic định nghĩa và kiểm tra hợp lệ hạn mức, lịch tuần 7×48, luật ứng dụng và tên miền trong Policy.
- `app/schemas/reward.py`: Schema Pydantic kiểm tra đầu vào cho quy trình giao, nộp và duyệt nhiệm vụ thưởng giờ.

### `app/services/` — Tầng xử lý nghiệp vụ
- `app/services/__init__.py`: Đánh dấu `app.services` là package Python.
- `app/services/audit_service.py`: Đóng gói logic ghi nhật ký kiểm toán append-only và truy vấn theo đúng phạm vi quyền phụ huynh hoặc `child-view`.
- `app/services/policy_service.py`: Chuẩn hóa JSON tất định, truy vấn lịch sử và tạo phiên bản Policy mới kèm chữ ký số Ed25519.
- `app/services/report_service.py`: Tổng hợp dữ liệu từ bảng `Event` thành thống kê thời lượng ứng dụng, khung giờ, xu hướng tuần và danh sách bị chặn.
- `app/services/retention_service.py`: Chạy tác vụ nền định kỳ mỗi 24 giờ để dọn dẹp `Event`, `AuditLog` và `ChildRequest` quá hạn lưu trữ 90 ngày.

### `app/shared_utils/` — Tiện ích dùng chung đồng bộ với Agent
- `app/shared_utils/__init__.py`: Đánh dấu package và re-export các hàm lịch tuần `schedule_utils`.
- `app/shared_utils/app_names.py`: Chuẩn hóa tên tệp thực thi `.exe` sang tên hiển thị thân thiện, ưu tiên tên ghi nhận từ Agent (`resolve_app_display_name`).
- `app/shared_utils/policy_history.py`: So sánh 2 phiên bản Policy để sinh câu tóm tắt thay đổi bằng tiếng Việt (`summarize_policy_change`).
- `app/shared_utils/request_limits.py`: Tính giới hạn số lượt xin thêm 15 phút trong ngày giảm dần trước nửa đêm (`max_extra_time_requests_for_time`).
- `app/shared_utils/schedule_utils.py`: Đọc và kiểm tra trạng thái cho phép/khóa của ma trận lịch tuần 7×48 (`WEEKLY_SLOTS = 336`).

### `certs/`, `data/`, `deploy/`, `scripts/` & `tests/`
- `certs/`: Chứa cặp Root CA (`ca.crt`, `ca.key`), Server TLS (`server.crt`, `server.key`) và khóa ký Policy Ed25519 (`policy_ed25519_*.pem`) do script sinh tự động.
- `data/domain_categories.csv`: Bộ dữ liệu phân loại tên miền theo 6 nhóm chủ đề phục vụ lọc DNS.
- `data/test_domains_50.csv`: Tập 50 tên miền mẫu dùng để kiểm thử độ chính xác phân loại/chặn tên miền.
- `deploy/Dockerfile`, `deploy/docker-compose.yml`, `deploy/openguard-server.service`: Cấu hình đóng gói container non-root và unit systemd để triển khai Server.
- `scripts/generate_lab_certs.py`: Sinh cặp chứng chỉ Root CA và Server TLS kèm SAN (`localhost`, `127.0.0.1`, IP ngoài) cho môi trường Lab.
- `scripts/seed_demo_data.py`: Khởi tạo dữ liệu mẫu idempotent (tài khoản phụ huynh, hồ sơ trẻ, thiết bị, policy Ed25519, event) hoặc chế độ `--fresh-minimal`.
- `scripts/validate_domain_categories.py`: Kiểm tra tính hợp lệ, độ phủ 6 nhóm phân loại và lọc từ khóa cấm cho tệp `data/domain_categories.csv`.
- `tests/`: Bộ kiểm thử tự động (`unit`, `integration/`, `security/`, `acceptance/`) kiểm chứng toàn bộ tính năng E0–E12.
