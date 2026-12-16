# 📡 Phân Chia API Giữa Web Dashboard & Windows Agent

Tài liệu tổng hợp toàn bộ endpoint của **OpenGuard Kids Server** (`FastAPI`), phân tách rõ API nào do **Web Dashboard** (Admin / Phụ huynh) gọi và API nào do **Windows Agent** (máy trẻ em) gọi.

---

## 🧭 Tổng Quan Kiến Trúc Giao Tiếp

```mermaid
flowchart LR
    Admin["🛡️ Web Dashboard (Admin)"]
    Parent["👨‍👩‍👧 Web Dashboard (Phụ huynh)"]
    Agent["💻 Windows Agent (Máy trẻ)"]
    Server["⚙️ OpenGuard Kids Server (HTTPS :8443)"]

    Admin -->|"Session Cookie + X-CSRF-Token"| Server
    Parent -->|"Session Cookie + X-CSRF-Token"| Server
    Agent -->|"Bearer JWT + Refresh Token"| Server
    Server <-->|"WSS /commands/ws/{device_id}"| Agent
```

| Nhóm gọi API | Cơ chế xác thực | Số lượng endpoint | Router chính |
| :--- | :--- | :---: | :--- |
| **Web (Admin)** | Session Cookie (`role="admin"`) + `X-CSRF-Token` | 4 | `admin.py` |
| **Web (Phụ huynh)** | Session Cookie (`role="parent"`) + `X-CSRF-Token` | 24 | `auth.py`, `dashboard.py`, `enroll.py`, `policy.py`, `commands.py`, `reports.py`, `requests.py`, `audit.py`, `privacy.py` |
| **Agent (Máy trẻ)** | Pairing Code / `Bearer JWT` (Access + Refresh) | 8 | `enroll.py`, `events.py`, `policy.py`, `commands.py` |
| **Hệ thống** | Không yêu cầu đăng nhập | 1 | `main.py` |

---

## 🖥️ 1. API Dành Cho Web — Admin (`# Web (Admin)`)

Chỉ tài khoản có `role="admin"` mới được phép gọi nhóm API này (`get_current_admin`).

| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `GET` | `/admin/parents` | Cookie (Admin) | Lấy danh sách phụ huynh (phân trang) kèm hồ sơ trẻ và số thiết bị | `app/routers/admin.py` |
| `POST` | `/admin/parents` | Cookie + CSRF (Admin) | Tạo tài khoản phụ huynh mới | `app/routers/admin.py` |
| `POST` | `/admin/parents/{parent_id}/unlock` | Cookie + CSRF (Admin) | Mở khóa tài khoản phụ huynh bị khóa do đăng nhập sai nhiều lần | `app/routers/admin.py` |
| `POST` | `/admin/children` | Cookie + CSRF (Admin) | Tạo hồ sơ trẻ mới cho một phụ huynh | `app/routers/admin.py` |

---

## 🌐 2. API Dành Cho Web — Phụ Huynh (`# Web`)

### 🔐 Xác thực & Phiên đăng nhập
| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `POST` | `/auth/login` | Public (Rate limit) | Đăng nhập Admin / Phụ huynh, cấp Session Cookie + `csrf_token` | `app/routers/auth.py` |
| `POST` | `/auth/logout` | Cookie + CSRF | Thu hồi session hiện tại và xóa cookie | `app/routers/auth.py` |
| `GET` | `/auth/me` | Cookie | Lấy thông tin tài khoản hiện tại (`email`, `role`, `id`) | `app/routers/dashboard.py` |

### 🏠 Tổng quan, Hồ sơ trẻ & Cảnh báo
| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `GET` | `/children/overview` | Cookie | Tổng quan trẻ, thiết bị active (`is_online`), số yêu cầu chờ duyệt & cảnh báo chưa đọc | `app/routers/dashboard.py` |
| `POST` | `/children` | Cookie + CSRF | Tạo hồ sơ trẻ mới (kiểm tra trùng tên) | `app/routers/dashboard.py` |
| `GET` | `/devices/alerts` | Cookie | Lấy danh sách cảnh báo thiết bị chưa đọc (tối đa 20) | `app/routers/dashboard.py` |
| `POST` | `/devices/alerts/{alert_id}/ack` | Cookie + CSRF | Đánh dấu cảnh báo thiết bị đã đọc (`acknowledged = True`) | `app/routers/dashboard.py` |
| `GET` | `/devices/{device_id}/policy` | Cookie | Xem phiên bản policy mới nhất của thiết bị trên Web | `app/routers/dashboard.py` |

### 🔗 Ghép đôi, Gỡ máy & Tải bộ cài Agent
| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `POST` | `/enroll/create-code` | Cookie + CSRF | Tạo (hoặc trả lại) mã ghép đôi 8 ký tự còn hạn, kèm xác nhận Nghị định 13/2023 | `app/routers/enroll.py` |
| `POST` | `/enroll/revoke/{device_id}` | Cookie + CSRF | Xóa/gỡ thiết bị (`is_active = False`), thu hồi toàn bộ refresh token | `app/routers/enroll.py` |
| `GET` | `/enroll/agent-bundle` | Cookie | Đóng gói và tải về `OpenGuardKids-Agent-Setup.zip` (EXE + script cài đặt) | `app/routers/enroll.py` |

### 📜 Quản lý Luật (Policy) & Lệnh điều khiển tức thì
| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `POST` | `/policy/{device_id}` | Cookie + CSRF | Cập nhật luật/lịch, ký RSA-PSS và đẩy `policy_update` qua WebSocket nếu online | `app/routers/policy.py` |
| `GET` | `/policy/{device_id}/history` | Cookie | Xem lịch sử thay đổi luật (phân trang) | `app/routers/policy.py` |
| `POST` | `/commands/send/{device_id}` | Cookie + CSRF | Gửi lệnh khẩn cấp (`lock_now`, `unlock`, `add_minutes`, `wipe_local_cache`) tới máy trẻ | `app/routers/commands.py` |

### 📊 Báo cáo, Yêu cầu của trẻ, Audit & Quyền riêng tư
| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `GET` | `/reports/{child_id}/daily` | Cookie | Báo cáo sử dụng theo ngày (tổng phút, top app/domain, số lần bị chặn) | `app/routers/reports.py` |
| `GET` | `/reports/{child_id}/weekly` | Cookie | Báo cáo tổng hợp 7 ngày gần nhất | `app/routers/reports.py` |
| `GET` | `/reports/{child_id}/top-apps` | Cookie | Top ứng dụng trẻ dùng nhiều nhất | `app/routers/reports.py` |
| `GET` | `/reports/{child_id}/top-domains` | Cookie | Top tên miền trẻ truy cập nhiều nhất | `app/routers/reports.py` |
| `GET` | `/reports/{child_id}/blocked` | Cookie | Danh sách app/domain bị chặn gần đây | `app/routers/reports.py` |
| `GET` | `/reports/{child_id}/activity-slots` | Cookie | Phân bổ thời lượng sử dụng theo khung giờ trong ngày | `app/routers/reports.py` |
| `GET` | `/requests/api` | Cookie | Danh sách yêu cầu của trẻ (`extra_time` / `wrong_block`), tự đánh dấu `expired` qua ngày | `app/routers/requests.py` |
| `POST` | `/requests/{request_id}/respond` | Cookie + CSRF | Duyệt (`approve`) hoặc từ chối (`deny`) yêu cầu của trẻ; tự cộng phút hoặc mở khóa domain | `app/routers/requests.py` |
| `GET` | `/audit` | Cookie | Xem nhật ký audit thao tác của phụ huynh (chỉ đọc, có lọc/phân trang) | `app/routers/audit.py` |
| `POST` | `/privacy/{child_id}/delete-all` | Cookie + CSRF | Xóa toàn bộ dữ liệu lịch sử của trẻ và gửi lệnh `wipe_local_cache` xuống máy trẻ | `app/routers/privacy.py` |
| `GET` | `/dashboard/transparency/{child_id}/export.json` | Cookie | Xuất dữ liệu minh bạch của trẻ ra file JSON | `app/routers/privacy.py` |

---

## 💻 3. API Dành Cho Windows Agent (`# Agent`)

Nhóm API này chạy ngầm từ máy trẻ (`OGKAgent.exe`) qua HTTPS/WSS.

| Method | Endpoint | Xác thực | Tần suất / Thời điểm gọi | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/enroll/device` | Mã ghép đôi 8 ký tự | Lúc cài đặt (`--enroll`) | Xác thực mã ghép đôi, tạo/tái sử dụng `Device`, cấp `access_token` + `refresh_token` + Public Key | `app/routers/enroll.py` |
| `POST` | `/enroll/refresh` | `refresh_token` | Khi JWT trả `401` | Cấp lại `access_token` (JWT) mới; trả `X-Device-Revoked: 1` nếu máy đã bị xóa | `app/routers/enroll.py` |
| `GET` | `/policy/{device_id}` | `Bearer JWT` | Lúc khởi động hoặc khi heartbeat báo lệch version | Tải bản policy mới nhất kèm chữ ký RSA-PSS để Agent xác minh và áp dụng | `app/routers/policy.py` |
| `POST` | `/policy/heartbeat/{device_id}` | `Bearer JWT` | Định kỳ mỗi **20 giây** | Cập nhật `last_seen_at`, gửi `security_flags` (ví dụ `child_account_is_admin`), kiểm tra version policy & nhận `pending_commands` | `app/routers/policy.py` |
| `POST` | `/policy/disconnect/{device_id}` | `Bearer JWT` | Khi service bị tắt / vượt giới hạn restart | Báo ngắt kết nối tức thì để server tạo `DeviceAlert` cho phụ huynh | `app/routers/policy.py` |
| `POST` | `/events/batch` | `Bearer JWT` | Định kỳ mỗi **30 giây** (lô tối đa 50 event) | Đồng bộ nhật ký sử dụng app, domain, sự kiện bị chặn và `unlock_request` (chống trùng bằng `idempotency_key`) | `app/routers/events.py` |
| `POST` | `/events/app-names` | `Bearer JWT` | Khi phát hiện app mới | Đồng bộ bảng ánh xạ `process_name` → `display_name` thân thiện cho báo cáo Web | `app/routers/events.py` |
| `WS` | `/commands/ws/{device_id}` | `Bearer JWT` (header) | Kết nối liên tục (WSS) | Nhận lệnh real-time từ Server (`policy_update`, `lock_now`, `unlock`, `add_minutes`, `wipe_local_cache`) | `app/routers/commands.py` |

> [!NOTE]
> Khi phụ huynh bấm **Xóa máy** trên Web (`POST /enroll/revoke/{device_id}`), lần gọi `POST /policy/heartbeat/{device_id}` hoặc `POST /enroll/refresh` tiếp theo từ máy trẻ sẽ nhận `401` kèm header `X-Device-Revoked: 1`. Agent lập tức mở khóa (nếu đang khóa), dừng thực thi, xóa dữ liệu cục bộ và tự gỡ cài đặt Windows Service.

---

## 🩺 4. Endpoint Hệ Thống

| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Kiểm tra trạng thái sống của server API (`{"status": "ok"}`) | `app/main.py` |
