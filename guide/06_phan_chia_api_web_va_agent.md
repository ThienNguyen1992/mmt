# 06 — Phân Chia API Giữa Web Dashboard & Windows Agent

> **Điều hướng nhanh:** [00 Cấu trúc](./00_cau_truc_thu_muc.md) · [01 Khởi chạy](./01_huong_dan_chay_du_an.md) · [02 Tính năng & Flow](./02_tong_hop_tinh_nang_va_flow.md) · [03 Kiểm thử](./03_huong_dan_test_tinh_nang.md) · [04 Chứng chỉ TLS & Ed25519](./04_cert.md) · [05 Test Alert](./05_test_alert.md) · **06 Phân chia API** · [07 Mindmap & Sequence](./07_mindmap_luong_tinh_nang.md) · [08 Đối chiếu đề bài](./08_mo_ta_do_an_va_doi_chieu.md) · [09 Quay clip Demo](./09_huong_dan_quay_clip_demo.md) · [Chi tiết từng module](./cau_truc_thu_muc/giai_thich_chi_tiet_tung_module.md)

Tài liệu tổng hợp toàn bộ **52 endpoint** của **OpenGuard Kids Server** (`FastAPI`: 51 HTTP route + 1 WebSocket), phân tách rõ API nào do **Web Dashboard** (Admin / Phụ huynh / Chế độ Trẻ em) gọi và API nào do **Windows Agent** (máy trẻ em) gọi.

---

## 🧭 Tổng Quan Kiến Trúc Giao Tiếp

```mermaid
flowchart LR
    Admin["🛡️ Web Dashboard (Admin)"]
    Parent["👨‍👩‍👧 Web Dashboard (Phụ huynh)"]
    Child["🧒 Web Dashboard (child-view)"]
    Agent["💻 Windows Agent (Máy trẻ)"]
    Server["⚙️ OpenGuard Kids Server (HTTPS :8443)"]

    Admin -->|"Session Cookie + X-CSRF-Token"| Server
    Parent -->|"Session Cookie + X-CSRF-Token"| Server
    Child -->|"Session Cookie (child-view) + X-CSRF-Token"| Server
    Agent -->|"Bearer JWT + Refresh Token"| Server
    Server <-->|"WSS /commands/ws/{device_id}"| Agent
```

| Nhóm gọi API | Cơ chế xác thực | Số lượng endpoint | Router chính |
| :--- | :--- | :---: | :--- |
| **Web (Admin)** | Session Cookie (`role="admin"`) + `X-CSRF-Token` | 4 | `admin.py` |
| **Web (Phụ huynh & `child-view`)** | Session Cookie (`parent` / `child-view`) + `X-CSRF-Token` | 37 | `auth.py`, `dashboard.py`, `enroll.py`, `policy.py`, `commands.py`, `reports.py`, `requests.py`, `rewards.py`, `audit.py`, `privacy.py` |
| **Agent (Máy trẻ)** | Pairing Code / `Bearer JWT` (Access + Refresh) | 10 (9 HTTP + 1 WS) | `enroll.py`, `policy.py`, `events.py`, `rewards.py`, `commands.py` |
| **Hệ thống** | Không yêu cầu đăng nhập | 1 | `main.py` |

> **Ghi chú hiệu năng & chống IDOR:**
> - Toàn bộ kiểm tra quyền sở hữu dùng chung helper `get_owned_child()` / `get_owned_device()` trong `app/core/helpers.py`.
> - Các endpoint nặng như `GET /children/overview`, `GET /admin/parents`, `POST /events/batch`, `GET /reports/{child_id}/daily` và `GET /dashboard/transparency/{child_id}/export.json` đều đã gộp truy vấn (tránh N+1 query).

---

## 🖥️ 1. API Dành Cho Web — Admin

Chỉ tài khoản có `role="admin"` mới được phép gọi nhóm API này (`get_current_admin`).

| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `GET` | `/admin/parents` | Cookie (Admin) | Lấy danh sách phụ huynh (phân trang) kèm hồ sơ trẻ và số thiết bị | `app/routers/admin.py` |
| `POST` | `/admin/parents` | Cookie + CSRF (Admin) | Tạo tài khoản phụ huynh mới | `app/routers/admin.py` |
| `POST` | `/admin/parents/{parent_id}/unlock` | Cookie + CSRF (Admin) | Mở khóa tài khoản phụ huynh bị khóa do đăng nhập sai nhiều lần | `app/routers/admin.py` |
| `POST` | `/admin/children` | Cookie + CSRF (Admin) | Tạo hồ sơ trẻ mới cho một phụ huynh | `app/routers/admin.py` |

---

## 🌐 2. API Dành Cho Web — Phụ Huynh & Chế độ Trẻ em

### 🔐 Xác thực, TOTP 2FA & Phiên `child-view`
| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `POST` | `/auth/login` | Public (Rate limit) | Đăng nhập Admin / Phụ huynh; cấp Cookie + `csrf_token` hoặc trả `requires_totp` nếu bật 2FA | `app/routers/auth.py` |
| `POST` | `/auth/login/totp` | Challenge Token (Rate limit) | Bước 2 đăng nhập 2FA: xác thực OTP 6 số hoặc backup code dùng 1 lần | `app/routers/auth.py` |
| `GET` | `/auth/totp/status` | Cookie (`parent`) | Kiểm tra trạng thái bật/tắt TOTP 2FA | `app/routers/auth.py` |
| `POST` | `/auth/totp/setup` | Cookie + CSRF (`parent`) | Sinh secret Base32 (mã hóa AES-256-GCM) và QR SVG | `app/routers/auth.py` |
| `POST` | `/auth/totp/enable` | Cookie + CSRF (`parent`) | Xác nhận mã OTP 6 số đầu tiên để bật 2FA và cấp 8 backup codes | `app/routers/auth.py` |
| `POST` | `/auth/totp/disable` | Cookie + CSRF (`parent`) | Tắt 2FA sau khi kiểm tra mật khẩu + OTP/backup code | `app/routers/auth.py` |
| `POST` | `/auth/child-view-code` | Cookie + CSRF (`parent`) | Phụ huynh tạo mã 8 ký tự (hạn 10 phút, dùng 1 lần) cho trẻ vào chế độ `child-view` | `app/routers/auth.py` |
| `POST` | `/auth/child-login` | Child-view Code (Rate limit) | Đổi mã 8 ký tự lấy Cookie phiên thực `role="child-view"` gắn chặt `child_id` | `app/routers/auth.py` |
| `POST` | `/auth/logout` | Cookie + CSRF | Thu hồi session hiện tại (`revoked=True`) và xóa cookie | `app/routers/auth.py` |
| `GET` | `/auth/me` | Cookie (`admin`, `parent`, `child-view`) | Lấy thông tin phiên hiện tại (`parent_id`, `email`, `role`, `child_id`, `totp_enabled`, `csrf_token`) | `app/routers/dashboard.py` |

### 🏠 Tổng quan, Hồ sơ trẻ & Cảnh báo
| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `GET` | `/children/overview` | Cookie (`parent`, `child-view`) | Tổng quan trẻ, thiết bị active (`is_online`), yêu cầu chờ duyệt & cảnh báo (`child-view` chỉ thấy chính mình) | `app/routers/dashboard.py` |
| `POST` | `/children` | Cookie + CSRF (`parent`) | Tạo hồ sơ trẻ mới (kiểm tra trùng tên, mã hóa tên AES-256-GCM) | `app/routers/dashboard.py` |
| `GET` | `/devices/alerts` | Cookie (`parent`, `child-view`) | Lấy danh sách cảnh báo thiết bị chưa đọc (tối đa 20; `child-view` nhận mảng rỗng) | `app/routers/dashboard.py` |
| `POST` | `/devices/alerts/{alert_id}/ack` | Cookie + CSRF (`parent`) | Đánh dấu cảnh báo thiết bị đã đọc (`acknowledged = True`) | `app/routers/dashboard.py` |
| `GET` | `/devices/{device_id}/policy` | Cookie (`parent`) | Xem phiên bản policy mới nhất của thiết bị trên Web | `app/routers/dashboard.py` |

### 🔗 Ghép đôi, Gỡ máy & Tải bộ cài Agent
| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `POST` | `/enroll/create-code` | Cookie + CSRF (`parent`) | Tạo (hoặc trả lại) mã ghép đôi 8 ký tự còn hạn, kèm xác nhận Nghị định 13/2023 | `app/routers/enroll.py` |
| `POST` | `/enroll/revoke/{device_id}` | Cookie + CSRF (`parent`) | Xóa/gỡ thiết bị (`is_active = False`), thu hồi toàn bộ refresh token | `app/routers/enroll.py` |
| `GET` | `/enroll/agent-bundle` | Cookie (`parent`) | Đóng gói và tải về `OpenGuardKids-Agent-Setup.zip` (EXE + certs công khai + script cài đặt) | `app/routers/enroll.py` |

### 📜 Quản lý Luật (Policy) & Lệnh điều khiển tức thì
| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `POST` | `/policy/{device_id}` | Cookie + CSRF (`parent`) | Cập nhật luật/lịch, ký **Ed25519**, tăng version & ghi `AuditLog` | `app/routers/policy.py` |
| `GET` | `/policy/{device_id}/history` | Cookie (`parent`) | Xem lịch sử thay đổi luật tóm tắt (phân trang) | `app/routers/policy.py` |
| `POST` | `/commands/send/{device_id}` | Cookie + CSRF (`parent`) | Gửi lệnh khẩn cấp (`lock_now`, `unlock`, `add_minutes`, `wipe_local_cache`) tới máy trẻ | `app/routers/commands.py` |

### 📊 Báo cáo, Yêu cầu của trẻ, Nhiệm vụ thưởng giờ, Audit & Quyền riêng tư
| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `GET` | `/reports/{child_id}/daily` | Cookie (`parent`, `child-view`) | Báo cáo sử dụng theo ngày (tổng phút, top app/domain, số lần bị chặn) | `app/routers/reports.py` |
| `GET` | `/reports/{child_id}/weekly` | Cookie (`parent`, `child-view`) | Báo cáo tổng hợp 7 ngày gần nhất | `app/routers/reports.py` |
| `GET` | `/reports/{child_id}/top-apps` | Cookie (`parent`, `child-view`) | Top ứng dụng trẻ dùng nhiều nhất | `app/routers/reports.py` |
| `GET` | `/reports/{child_id}/top-domains` | Cookie (`parent`, `child-view`) | Top tên miền cấp hai (`eTLD+1`) truy cập nhiều nhất | `app/routers/reports.py` |
| `GET` | `/reports/{child_id}/blocked` | Cookie (`parent`, `child-view`) | Danh sách app/domain bị chặn gần đây | `app/routers/reports.py` |
| `GET` | `/reports/{child_id}/activity-slots` | Cookie (`parent`, `child-view`) | Ma trận khung giờ hoạt động theo ô 15 phút | `app/routers/reports.py` |
| `GET` | `/requests/api` | Cookie (`parent`) | Danh sách yêu cầu của trẻ (`extra_time` / `wrong_block`), tự đánh dấu `expired` qua ngày | `app/routers/requests.py` |
| `POST` | `/requests/{request_id}/respond` | Cookie + CSRF (`parent`) | Duyệt (`approve`) hoặc từ chối (`reject`) yêu cầu của trẻ; tự cộng phút hoặc mở khóa domain | `app/routers/requests.py` |
| `GET` | `/rewards` | Cookie (`parent`, `child-view`) | Liệt kê nhiệm vụ thưởng giờ (`child-view` bị khóa đúng `child_id`) | `app/routers/rewards.py` |
| `POST` | `/rewards` | Cookie + CSRF (`parent`) | Phụ huynh giao nhiệm vụ thưởng giờ mới cho trẻ | `app/routers/rewards.py` |
| `POST` | `/rewards/{task_id}/submit` | Cookie + CSRF (`child-view`, `parent`) | Trẻ báo đã hoàn thành nhiệm vụ kèm ghi chú ngắn | `app/routers/rewards.py` |
| `POST` | `/rewards/{task_id}/review` | Cookie + CSRF (`parent`) | Phụ huynh duyệt/từ chối; khi duyệt tự đẩy `add_minutes` xuống Agent | `app/routers/rewards.py` |
| `DELETE` | `/rewards/{task_id}` | Cookie + CSRF (`parent`) | Phụ huynh xóa nhiệm vụ thưởng giờ | `app/routers/rewards.py` |
| `GET` | `/audit` | Cookie (`parent`, `child-view`) | Xem nhật ký audit chỉ đọc (có `old_value` & `new_value`; `child-view` lọc đúng `child_id`) | `app/routers/audit.py` |
| `POST` | `/privacy/{child_id}/delete-all` | Cookie + CSRF (`parent`) | Xóa toàn bộ dữ liệu lịch sử của trẻ trên Server và gửi `wipe_local_cache` xuống Agent | `app/routers/privacy.py` |
| `GET` | `/dashboard/transparency/{child_id}/export.json` | Cookie (`parent`, `child-view`) | Xuất dữ liệu minh bạch & audit log của trẻ ra file JSON | `app/routers/privacy.py` |

---

## 💻 3. API Dành Cho Windows Agent

Nhóm API này chạy ngầm từ máy trẻ (`OGKAgent.exe`) qua HTTPS/WSS với TLS Certificate Pinning.

| Method | Endpoint | Xác thực | Tần suất / Thời điểm gọi | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/enroll/device` | Mã ghép đôi 8 ký tự | Lúc cài đặt (`--enroll`) | Xác thực mã ghép đôi, tạo/tái sử dụng `Device`, cấp `access_token` + `refresh_token` + Public Key **Ed25519** | `app/routers/enroll.py` |
| `POST` | `/enroll/refresh` | `refresh_token` | Khi JWT trả `401` | Cấp lại `access_token` (JWT 15 phút) mới; trả `X-Device-Revoked: 1` nếu máy đã bị xóa | `app/routers/enroll.py` |
| `GET` | `/policy/{device_id}` | `Bearer JWT` | Lúc khởi động hoặc khi heartbeat báo lệch version | Tải bản policy mới nhất kèm chữ ký **Ed25519** để Agent xác minh và áp dụng | `app/routers/policy.py` |
| `POST` | `/policy/heartbeat/{device_id}` | `Bearer JWT` | Định kỳ mỗi **20 giây** | Cập nhật `last_seen_at`, gửi `security_flags` (`child_account_is_admin`, `clock_tamper_detected`), kiểm tra version policy & nhận `pending_commands` | `app/routers/policy.py` |
| `POST` | `/policy/disconnect/{device_id}` | `Bearer JWT` | Khi service bị tắt / vượt giới hạn restart | Báo ngắt kết nối tức thì để server tạo `DeviceAlert` cho phụ huynh | `app/routers/policy.py` |
| `POST` | `/events/batch` | `Bearer JWT` | Định kỳ mỗi **30 giây** (lô tối đa 50 event) | Đồng bộ nhật ký sử dụng app, domain, sự kiện bị chặn và `unlock_request` (chống trùng bằng `idempotency_key`) | `app/routers/events.py` |
| `POST` | `/events/app-names` | `Bearer JWT` | Khi phát hiện app mới | Đồng bộ bảng ánh xạ `process_name` → `display_name` thân thiện cho báo cáo Web | `app/routers/events.py` |
| `GET` | `/rewards/device` | `Bearer JWT` | Khi Agent/Tray cần xem nhiệm vụ | Lấy danh sách nhiệm vụ thưởng giờ của trẻ gắn với thiết bị | `app/routers/rewards.py` |
| `POST` | `/rewards/device/{task_id}/submit` | `Bearer JWT` | Khi trẻ báo hoàn thành từ máy trẻ | Đánh dấu nhiệm vụ `completed_pending` để phụ huynh duyệt | `app/routers/rewards.py` |
| `WS` | `/commands/ws/{device_id}` | `Bearer JWT` (header) | Kết nối liên tục (WSS) | Nhận lệnh real-time từ Server (`lock_now`, `unlock`, `add_minutes`, `wipe_local_cache`) | `app/routers/commands.py` |

> [!NOTE]
> Khi phụ huynh bấm **Xóa máy** trên Web (`POST /enroll/revoke/{device_id}`), lần gọi `POST /policy/heartbeat/{device_id}` hoặc `POST /enroll/refresh` tiếp theo từ máy trẻ sẽ nhận `401` kèm header `X-Device-Revoked: 1`. Agent lập tức mở khóa (nếu đang khóa), dừng thực thi, xóa dữ liệu cục bộ và tự gỡ cài đặt Windows Service.

---

## 🩺 4. Endpoint Hệ Thống

| Method | Endpoint | Xác thực | Chức năng | File nguồn |
| :---: | :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Kiểm tra trạng thái sống của server API (`{"status": "ok"}`) | `app/main.py` |

---

> **Xem thêm:** Đặc tả request/response chi tiết tại [docs/api_contract.md](../docs/api_contract.md) và bộ test Postman tại [postman/README.md](../postman/README.md).
