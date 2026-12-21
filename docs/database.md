# Thiết kế Cơ sở dữ liệu & ERD — OpenGuard Kids (OGK-007)

Tài liệu đặc tả lược đồ cơ sở dữ liệu cho `openguard-server` (SQLite + SQLAlchemy), tuân thủ mô hình sở hữu **`1 parent : n child : m device`**, nguyên tắc tối thiểu dữ liệu (**NT2**), minh bạch hai chiều (**NT5**) và bảo vệ quyền riêng tư (**F5**).

---

## 1. Quy ước chung & Cấu hình SQLite

| Hạng mục | Quy ước chuẩn |
|---|---|
| **Khóa chính (PK) & Khóa ngoại (FK)** | Thống nhất dùng `str` UUIDv4 (`gen_uuid()`) trên toàn bộ 14 bảng |
| **Dấu thời gian** | `DateTime(timezone=True)`, mặc định UTC (`datetime.now(timezone.utc)`) |
| **SQLite Pragmas (`app/database.py`)** | `PRAGMA journal_mode=WAL;`<br>`PRAGMA synchronous=NORMAL;`<br>`PRAGMA foreign_keys=ON;`<br>`PRAGMA busy_timeout=5000;` |
| **Mã hóa & Toàn vẹn (F5)** | - `parents.password_hash`: Argon2id (`passlib`)<br>- `children.name_enc`, `devices.fingerprint_enc`: AES-256-GCM (`base64(nonce_12B + ciphertext_tag)`)<br>- `devices.device_secret_hash`, `refresh_tokens.token_hash`: SHA-256<br>- `policies.signature`: Ed25519 (base64 trên canonical JSON) |
| **Lưu trữ & Tự động xóa (F3)** | `retention_service` xóa bản ghi cũ hơn **90 ngày** của `events`, `audit_logs`, `child_requests`, `device_alerts`, `reward_tasks` |
| **Nâng cấp DB cũ** | `app/main.py` khi khởi động tự `ALTER TABLE ... ADD COLUMN` các cột thêm sau (`parents.totp_*`, `must_change_password`, `devices.enrolled_at`, `child_requests.requested_date`, `reward_tasks.deleted_at`, `device_alerts.occurrences/last_occurred_at/reconnected_at/detail_json`) nên không phải xóa DB khi cập nhật |

---

## 2. Sơ đồ quan hệ thực thể (ERD)

### 2.1. Tổng quan quan hệ sở hữu

```text
parents (1) ──< (n) children (1) ──< (m) devices
   │                   │                    ├──< (k) policies        (lưu lịch sử theo version)
   │                   │                    ├──< (k) events          (cùng FK child_id)
   │                   │                    ├──< (k) refresh_tokens
   │                   │                    ├──< (k) child_requests  (cùng FK child_id)
   │                   │                    ├──< (k) device_alerts   (cùng FK child_id)
   │                   │                    └──< (k) app_display_names (cùng FK child_id)
   │                   ├──< (k) events
   │                   ├──< (k) child_requests
   │                   ├──< (k) reward_tasks
   │                   ├──< (k) child_view_codes
   │                   ├──< (k) audit_logs  (child_id SET NULL khi xóa trẻ)
   │                   ├──< (k) sessions    (child_id cho role="child-view")
   │                   └──< (k) enrollment_codes
   ├──< (k) audit_logs                      (append-only; trẻ xem chỉ đọc qua child-view)
   ├──< (k) sessions
   ├──< (k) reward_tasks                    (phụ huynh giao nhiệm vụ)
   ├──< (k) child_view_codes                (mã cho trẻ đăng nhập Web chỉ đọc)
   └──< (k) enrollment_codes                (ghi nhận đồng ý Nghị định 13/2023)
```

### 2.2. Sơ đồ Mermaid ERD

```mermaid
erDiagram
    PARENTS ||--o{ CHILDREN : "owns (1:n)"
    CHILDREN ||--o{ DEVICES : "uses (1:m)"
    DEVICES ||--o{ POLICIES : "has versions (1:k)"
    DEVICES ||--o{ EVENTS : "emits (1:k)"
    CHILDREN ||--o{ EVENTS : "accumulates (1:k)"
    PARENTS ||--o{ AUDIT_LOGS : "records (1:k)"
    CHILDREN |o--o{ AUDIT_LOGS : "scoped to (optional)"
    CHILDREN ||--o{ CHILD_REQUESTS : "submits (1:k)"
    DEVICES ||--o{ CHILD_REQUESTS : "originates (1:k)"
    PARENTS ||--o{ SESSIONS : "authenticates (1:k)"
    CHILDREN |o--o{ SESSIONS : "child-view scope"
    DEVICES ||--o{ REFRESH_TOKENS : "holds (1:k)"
    PARENTS ||--o{ ENROLLMENT_CODES : "issues (1:k)"
    CHILDREN ||--o{ ENROLLMENT_CODES : "enrolls (1:k)"
    PARENTS ||--o{ REWARD_TASKS : "assigns (1:k)"
    CHILDREN ||--o{ REWARD_TASKS : "receives (1:k)"
    DEVICES ||--o{ DEVICE_ALERTS : "raises (1:k)"
    CHILDREN ||--o{ DEVICE_ALERTS : "scoped to (1:k)"
    PARENTS ||--o{ CHILD_VIEW_CODES : "issues (1:k)"
    CHILDREN ||--o{ CHILD_VIEW_CODES : "logs in with (1:k)"
    DEVICES ||--o{ APP_DISPLAY_NAMES : "reports (1:k)"
    CHILDREN ||--o{ APP_DISPLAY_NAMES : "scoped to (1:k)"

    PARENTS {
        string id PK "UUID4"
        string email UK "index"
        string password_hash "Argon2id"
        string role "parent | admin"
        int failed_login_count "default 0"
        datetime locked_until "nullable"
        datetime created_at "UTC"
    }

    CHILDREN {
        string id PK "UUID4"
        string parent_id FK "-> parents.id (CASCADE)"
        string name_enc "AES-256-GCM"
        int birth_year "nullable"
        string age_group "default 6-11"
        datetime created_at "UTC"
    }

    DEVICES {
        string id PK "UUID4"
        string child_id FK "-> children.id (CASCADE)"
        string fingerprint_enc "AES-256-GCM"
        string device_secret_hash "SHA-256, nullable"
        string name "default Thiet bi Windows"
        bool is_active "default true"
        datetime last_seen_at "nullable"
        datetime created_at "UTC"
    }

    POLICIES {
        string id PK "UUID4"
        string device_id FK "-> devices.id (CASCADE)"
        int version "monotonic per device"
        text content_json "PolicyContent JSON"
        string signature "Ed25519 base64"
        datetime created_at "UTC"
    }

    EVENTS {
        string id PK "UUID4"
        string idempotency_key UK "UUID4 chống trùng"
        datetime ts "UTC, index"
        string device_id FK "-> devices.id (CASCADE)"
        string child_id FK "-> children.id (CASCADE)"
        enum type "9 EventType values"
        string subject "app name or eTLD+1, nullable"
        int duration_sec "default 0"
        string policy_id "nullable"
    }

    AUDIT_LOGS {
        string id PK "UUID4"
        string parent_id FK "-> parents.id (CASCADE)"
        string child_id FK "-> children.id (SET NULL)"
        string actor_role "default parent"
        string action "index"
        string ip_address "request.client.host"
        text old_value "nullable"
        text new_value "nullable"
        datetime created_at "UTC, index"
    }

    CHILD_REQUESTS {
        string id PK "UUID4"
        string child_id FK "-> children.id (CASCADE)"
        string device_id FK "-> devices.id (CASCADE)"
        string request_type "extra_time | wrong_block"
        string subject "vd extra_time_15min | domain"
        int requested_minutes "nullable"
        string status "pending | approved | rejected"
        text parent_note "nullable"
        datetime created_at "UTC"
        datetime responded_at "nullable"
    }

    SESSIONS {
        string id PK "UUID4"
        string parent_id FK "-> parents.id (CASCADE)"
        string child_id FK "-> children.id (CASCADE), nullable"
        string role "parent | child-view | admin"
        string session_token UK "index"
        datetime expires_at "UTC (+12h)"
        bool revoked "default false"
        datetime created_at "UTC"
    }

    REFRESH_TOKENS {
        string id PK "UUID4"
        string device_id FK "-> devices.id (CASCADE)"
        string token_hash UK "SHA-256, index"
        datetime expires_at "UTC"
        bool revoked "default false"
        datetime created_at "UTC"
    }

    ENROLLMENT_CODES {
        string id PK "UUID4"
        string code UK "8 chars, index"
        string parent_id FK "-> parents.id (CASCADE)"
        string child_id FK "-> children.id (CASCADE)"
        bool consent_confirmed "default true"
        string consent_ip "nullable"
        datetime created_at "UTC"
        datetime expires_at "UTC (+10m)"
        bool used "default false"
        datetime used_at "nullable"
    }
```

---

## 3. Đặc tả chi tiết 14 bảng

### 3.1. `parents` — Tài khoản phụ huynh / quản trị (`app/models/parent.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `email` | `String` | `UNIQUE`, `NOT NULL`, `INDEX` | Email đăng nhập phụ huynh |
| `password_hash` | `String` | `NOT NULL` | Mật khẩu băm Argon2id (tối thiểu 10 ký tự khi đăng ký) |
| `role` | `String` | `NOT NULL`, default `"parent"` | `"parent"` \| `"admin"` |
| `failed_login_count` | `Integer` | `NOT NULL`, default `0` | Đếm số lần sai mật khẩu liên tiếp (khóa 15 phút khi ≥ 5) |
| `locked_until` | `DateTime(tz)` | `NULL` | Mốc hết hạn khóa tạm tài khoản (UTC) |
| `totp_secret_enc` | `Text` | `NULL` | Secret TOTP 2FA mã hóa AES-256-GCM |
| `totp_enabled` | `Boolean` | `NOT NULL`, default `False` | Đã bật xác thực hai yếu tố |
| `totp_backup_hashes_json` | `Text` | `NULL` | Danh sách mã dự phòng 2FA đã băm (JSON) |
| `must_change_password` | `Boolean` | `NOT NULL`, default `False` | `True` với tài khoản do admin tạo: bắt đổi mật khẩu ở lần đăng nhập đầu |
| `created_at` | `DateTime(tz)` | `NOT NULL` | Thời điểm tạo tài khoản (UTC) |

### 3.2. `children` — Hồ sơ trẻ (`app/models/child.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `parent_id` | `String` | `FK -> parents.id (CASCADE)`, `NOT NULL`, `INDEX` | Phụ huynh sở hữu hồ sơ |
| `name_enc` | `String` | `NOT NULL` | Tên trẻ đã mã hóa AES-256-GCM (truy cập qua property `name`) |
| `birth_year` | `Integer` | `NULL` | Năm sinh (tùy chọn) |
| `age_group` | `String` | `NOT NULL`, default `"6-11"` | Nhóm tuổi áp dụng preset chính sách mặc định |
| `created_at` | `DateTime(tz)` | `NOT NULL` | Thời điểm tạo hồ sơ (UTC) |

### 3.3. `devices` — Thiết bị Windows của trẻ (`app/models/device.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `child_id` | `String` | `FK -> children.id (CASCADE)`, `NOT NULL`, `INDEX` | Hồ sơ trẻ gắn với thiết bị |
| `fingerprint_enc` | `String` | `NOT NULL` | Hardware fingerprint mã hóa AES-256-GCM (property `fingerprint`) |
| `device_secret_hash` | `String` | `NULL` | Băm SHA-256 bí mật thiết bị |
| `name` | `String` | `NOT NULL`, default `"Thiết bị Windows"` | Tên gợi nhớ thiết bị |
| `is_active` | `Boolean` | `NOT NULL`, default `True` | `False` khi phụ huynh gỡ/thu hồi thiết bị |
| `is_locked` | `Boolean` | `NOT NULL`, default `False` | Máy đang bị khóa (Agent báo qua heartbeat) |
| `last_seen_at` | `DateTime(tz)` | `NULL` | Lần heartbeat gần nhất từ Agent (UTC); `NULL` ngay khi Agent báo bị tắt |
| `created_at` | `DateTime(tz)` | `NOT NULL` | Thời điểm tạo bản ghi thiết bị (UTC) |
| `enrolled_at` | `DateTime(tz)` | `NULL` | Thời điểm ghép đôi; báo cáo chỉ tính dữ liệu từ lúc này (đếm từ khi cài) |

### 3.4. `policies` — Lịch sử chính sách theo phiên bản (`app/models/policy.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `device_id` | `String` | `FK -> devices.id (CASCADE)`, `NOT NULL`, `INDEX` | Thiết bị áp dụng chính sách |
| `version` | `Integer` | `NOT NULL` | Số phiên bản tăng dần theo từng lần cập nhật (không ghi đè bản cũ) |
| `content_json` | `Text` | `NOT NULL` | Chuỗi JSON chuẩn hóa của `PolicyContent`: quota ngày thường/cuối tuần, lịch `7×48`, ngân sách nhóm ứng dụng, `app_rules` (`mode`, `rules` đang áp dụng, `blacklist_rules`, `whitelist_rules` lưu riêng từng chế độ; luật theo tên `.exe` có thể kèm `daily_limit_min` 1–1440), `domain_rules` (`blocked_categories`, `category_items` cho từng nhóm, `safesearch_enforce`) |
| `signature` | `String` | `NOT NULL` | Chữ ký số Ed25519 (base64) để Agent xác thực tính toàn vẹn |
| `created_at` | `DateTime(tz)` | `NOT NULL` | Thời điểm phát hành version (UTC) |

### 3.5. `events` — Nhật ký sự kiện tối thiểu 7 trường (`app/models/event.py` — OGK-010/011)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `idempotency_key` | `String` | `UNIQUE`, `NOT NULL`, `INDEX` | Khóa chống trùng lặp khi Agent retry batch sync |
| `ts` | `DateTime(tz)` | `NOT NULL`, `INDEX` | Thời điểm phát sinh sự kiện (UTC) |
| `device_id` | `String` | `FK -> devices.id (CASCADE)`, `NOT NULL`, `INDEX` | Thiết bị phát sinh sự kiện |
| `child_id` | `String` | `FK -> children.id (CASCADE)`, `NOT NULL`, `INDEX` | Trẻ sử dụng thiết bị |
| `type` | `Enum(EventType)` | `NOT NULL`, `INDEX` | Đúng 9 loại: `app_start`, `app_stop`, `domain_query`, `blocked_app`, `blocked_domain`, `quota_warning`, `locked`, `unlock_request`, `override_granted` |
| `subject` | `String(255)` | `NULL` | Tên tiến trình (vd `word.exe`) hoặc tên miền cấp hai eTLD+1 (vd `youtube.com`). Cấm URL đầy đủ/path/query |
| `duration_sec` | `Integer` | `NOT NULL`, default `0` | Thời lượng sử dụng tính bằng giây (không âm) |
| `policy_id` | `String` | `NULL` | ID hoặc version chính sách đang áp dụng khi sự kiện xảy ra |

### 3.6. `audit_logs` — Nhật ký kiểm toán minh bạch (`app/models/audit.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `parent_id` | `String` | `FK -> parents.id (CASCADE)`, `NOT NULL`, `INDEX` | Phụ huynh thực hiện thay đổi |
| `child_id` | `String` | `FK -> children.id (SET NULL)`, `NULL`, `INDEX` | Trẻ chịu tác động của thay đổi (giữ log khi xóa trẻ nếu cần) |
| `actor_role` | `String` | `NOT NULL`, default `"parent"` | Vai trò người thao tác |
| `action` | `String` | `NOT NULL`, `INDEX` | Tên hành động (`update_policy`, `create_enroll_code`, `revoke_device`, `lock_now`, ...) |
| `ip_address` | `String` | `NOT NULL` | Địa chỉ IP thực của client (`request.client.host`) |
| `old_value` | `Text` | `NULL` | Giá trị trước khi thay đổi |
| `new_value` | `Text` | `NULL` | Giá trị sau khi thay đổi |
| `created_at` | `DateTime(tz)` | `NOT NULL`, `INDEX` | Thời điểm ghi log (append-only, trẻ được xem chỉ đọc theo NT5) |

### 3.7. `child_requests` — Yêu cầu từ trẻ (`app/models/child_request.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `child_id` | `String` | `FK -> children.id (CASCADE)`, `NOT NULL`, `INDEX` | Trẻ gửi yêu cầu (NT3) |
| `device_id` | `String` | `FK -> devices.id (CASCADE)`, `NOT NULL` | Thiết bị phát sinh yêu cầu |
| `request_type` | `String` | `NOT NULL` | `"extra_time"` \| `"wrong_block"` |
| `subject` | `String` | `NOT NULL` | Nội dung đối tượng (vd `"extra_time_15min"` hoặc domain `"hocmai.vn"`) |
| `requested_minutes` | `Integer` | `NULL` | Số phút xin thêm (với `extra_time`) |
| `requested_date` | `String(10)` | `NULL` | Ngày (giờ địa phương, `YYYY-MM-DD`) mà lượt xin thêm giờ áp dụng; duyệt sau ngày đó thì không cộng giờ |
| `status` | `String` | `NOT NULL`, default `"pending"` | `"pending"` \| `"approved"` \| `"rejected"` |
| `parent_note` | `Text` | `NULL` | Ghi chú phản hồi của phụ huynh |
| `created_at` | `DateTime(tz)` | `NOT NULL` | Thời điểm gửi yêu cầu (UTC) |
| `responded_at` | `DateTime(tz)` | `NULL` | Thời điểm phụ huynh duyệt/từ chối (UTC) |

### 3.8. `sessions` — Phiên đăng nhập Web/Dashboard (`app/models/misc.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `parent_id` | `String` | `FK -> parents.id (CASCADE)`, `NOT NULL` | Tài khoản chủ sở hữu phiên |
| `child_id` | `String` | `FK -> children.id (CASCADE)`, `NULL` | Phạm vi trẻ khi `role="child-view"` |
| `role` | `String` | `NOT NULL`, default `"parent"` | `"parent"` \| `"child-view"` \| `"admin"` |
| `session_token` | `String` | `UNIQUE`, `NOT NULL`, `INDEX` | Token lưu trong cookie `HttpOnly`, `Secure`, `SameSite=Lax` |
| `expires_at` | `DateTime(tz)` | `NOT NULL` | Hạn phiên 12 giờ (UTC) |
| `revoked` | `Boolean` | `NOT NULL`, default `False` | `True` khi đăng xuất (hủy phiên phía server) |
| `created_at` | `DateTime(tz)` | `NOT NULL` | Thời điểm tạo phiên (UTC) |

### 3.9. `refresh_tokens` — Refresh token của Agent (`app/models/misc.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `device_id` | `String` | `FK -> devices.id (CASCADE)`, `NOT NULL`, `INDEX` | Thiết bị sở hữu token |
| `token_hash` | `String` | `UNIQUE`, `NOT NULL`, `INDEX` | SHA-256 của refresh token (không lưu plaintext) |
| `expires_at` | `DateTime(tz)` | `NOT NULL` | Thời điểm hết hạn (UTC) |
| `revoked` | `Boolean` | `NOT NULL`, default `False` | `True` khi thu hồi thiết bị |
| `created_at` | `DateTime(tz)` | `NOT NULL` | Thời điểm cấp token (UTC) |

### 3.10. `enrollment_codes` — Mã ghép đôi & Điểm đồng ý (`app/models/enrollment.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `code` | `String(8)` | `UNIQUE`, `NOT NULL`, `INDEX` | Mã ghép đôi 8 ký tự (loại bỏ `0/O/1/I`) |
| `parent_id` | `String` | `FK -> parents.id (CASCADE)`, `NOT NULL` | Phụ huynh tạo mã |
| `child_id` | `String` | `FK -> children.id (CASCADE)`, `NOT NULL` | Hồ sơ trẻ sẽ gắn thiết bị |
| `consent_confirmed` | `Boolean` | `NOT NULL`, default `True` | Xác nhận đồng ý giám sát theo Nghị định 13/2023/NĐ-CP |
| `consent_ip` | `String` | `NULL` | IP phụ huynh lúc xác nhận đồng ý |
| `created_at` | `DateTime(tz)` | `NOT NULL` | Thời điểm tạo mã (UTC) |
| `expires_at` | `DateTime(tz)` | `NOT NULL` | Hết hạn sau 10 phút (UTC) |
| `used` | `Boolean` | `NOT NULL`, default `False` | Chỉ sử dụng 1 lần duy nhất |
| `used_at` | `DateTime(tz)` | `NULL` | Thời điểm Agent ghép đôi thành công (UTC) |

### 3.11. `reward_tasks` — Nhiệm vụ thưởng giờ (`app/models/reward_task.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `parent_id` | `String` | `FK -> parents.id (CASCADE)`, `NOT NULL`, `INDEX` | Phụ huynh giao nhiệm vụ |
| `child_id` | `String` | `FK -> children.id (CASCADE)`, `NOT NULL`, `INDEX` | Trẻ nhận nhiệm vụ |
| `title` | `String(160)` | `NOT NULL` | Tên nhiệm vụ |
| `description` | `Text` | `NULL` | Mô tả (tùy chọn) |
| `reward_minutes` | `Integer` | `NOT NULL`, default `15` | Số phút thưởng (1–240); bố mẹ có thể đổi khi duyệt |
| `status` | `String(32)` | `NOT NULL`, default `"assigned"` | `assigned` → `in_progress` (trẻ bấm Làm) → `completed_pending` (trẻ bấm Hoàn thành) → `approved` \| `rejected`; `assigned`/`in_progress` → `declined` (trẻ Từ chối/Bỏ qua); `assigned` → `cancelled` (bố mẹ xóa) |
| `child_note` | `Text` | `NULL` | Ghi chú của trẻ khi báo hoàn thành |
| `parent_note` | `Text` | `NULL` | Ghi chú của phụ huynh khi duyệt |
| `created_at` | `DateTime(tz)` | `NOT NULL` | Thời điểm giao (UTC) |
| `completed_at` | `DateTime(tz)` | `NULL` | Thời điểm trẻ báo hoàn thành |
| `reviewed_at` | `DateTime(tz)` | `NULL` | Thời điểm phụ huynh duyệt / không duyệt |
| `deleted_at` | `DateTime(tz)` | `NULL` | Xóa mềm: chỉ cho phép khi `assigned`; ẩn khỏi danh sách phụ huynh, trẻ vẫn thấy "Bố mẹ đã hủy" |

### 3.12. `device_alerts` — Cảnh báo thiết bị cho phụ huynh (`app/models/device_alert.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `device_id` | `String` | `FK -> devices.id (CASCADE)`, `NOT NULL`, `INDEX` | Thiết bị phát sinh cảnh báo |
| `child_id` | `String` | `FK -> children.id (CASCADE)`, `NOT NULL`, `INDEX` | Trẻ sở hữu thiết bị |
| `alert_type` | `String(64)` | `NOT NULL`, `INDEX` | `service_manager_stop`, `max_restarts_exceeded` (ngắt kết nối); `child_account_is_admin`, `clock_tamper_detected`, `tray_stopped` (Tray bị End task), `agent_unexpected_exit` (Service bị tắt đột ngột) (an ninh); `offline_while_using` (mất kết nối mà trẻ vẫn dùng máy ≥ 10 phút, báo khi có mạng lại) |
| `message` | `String(500)` | `NOT NULL` | Nội dung tiếng Việt (Web dịch lại theo `alert_type`) |
| `acknowledged` | `Boolean` | `NOT NULL`, `INDEX`, default `False` | Phụ huynh đã bấm "Đã hiểu" |
| `created_at` | `DateTime(tz)` | `NOT NULL`, `INDEX` | Lần xảy ra đầu tiên |
| `acknowledged_at` | `DateTime(tz)` | `NULL` | Thời điểm bấm "Đã hiểu"; cảnh báo admin không báo lại trong 24 giờ sau mốc này |
| `occurrences` | `Integer` | `NOT NULL`, default `1` | Số lần sự cố lặp lại được gộp vào thẻ chưa đọc này |
| `last_occurred_at` | `DateTime(tz)` | `NULL` | Lần xảy ra gần nhất (dùng để sắp xếp) |
| `reconnected_at` | `DateTime(tz)` | `NULL` | Thẻ ngắt kết nối: lúc Agent gửi heartbeat trở lại; thẻ `tray_stopped`: lúc Tray chạy lại (`NULL` = chưa) |
| `detail_json` | `Text` | `NULL` | Chi tiết có cấu trúc để Web hiển thị theo giờ của phụ huynh; `offline_while_using`: `{"offline_since", "offline_until", "used_sec"}` |

### 3.13. `child_view_codes` — Mã đăng nhập chế độ trẻ em (`app/models/misc.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `code` | `String(16)` | `UNIQUE`, `NOT NULL`, `INDEX` | Mã 8 ký tự dùng 1 lần |
| `parent_id` | `String` | `FK -> parents.id (CASCADE)`, `NOT NULL` | Phụ huynh tạo mã |
| `child_id` | `String` | `FK -> children.id (CASCADE)`, `NOT NULL`, `INDEX` | Phiên `child-view` chỉ xem được dữ liệu của trẻ này |
| `expires_at` | `DateTime(tz)` | `NOT NULL` | Hết hạn sau 10 phút |
| `used` | `Boolean` | `NOT NULL`, default `False` | Đã dùng |
| `created_at` | `DateTime(tz)` | `NOT NULL` | Thời điểm tạo mã |

### 3.14. `app_display_names` — Tên hiển thị của ứng dụng (`app/models/app_name.py`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `String` | `PK` | UUIDv4 dạng chuỗi |
| `device_id` | `String` | `FK -> devices.id (CASCADE)`, `NOT NULL`, `INDEX` | Thiết bị gửi tên |
| `child_id` | `String` | `FK -> children.id (CASCADE)`, `NOT NULL`, `INDEX` | Trẻ sở hữu thiết bị |
| `process_name` | `String(255)` | `NOT NULL`; `UNIQUE (device_id, process_name)` | Tên tiến trình, vd `r5apex.exe` |
| `display_name` | `String(120)` | `NOT NULL` | Tên phần mềm đọc từ thuộc tính file `.exe`, vd "Apex Legends" (không phải dữ liệu hoạt động) |
| `updated_at` | `DateTime(tz)` | `NOT NULL` | Lần cập nhật gần nhất |


---

## 4. Ràng buộc sở hữu & Chống IDOR (F5)

Mọi API truy vấn dữ liệu (`policy`, `events`, `reports`, `audit`, `requests`, `enroll/revoke`, `privacy`) bắt buộc kiểm tra chuỗi sở hữu ở tầng truy vấn SQLAlchemy, không chỉ ẩn nút trên giao diện:

1. **Thao tác của `parent` / `admin`:**
   - Truy cập `Child`: bắt buộc `Child.id == child_id` **và** `Child.parent_id == current_parent.id`.
   - Truy cập `Device` / `Policy` / `Event` / `ChildRequest`: phải join qua `Child` để xác minh `Child.parent_id == current_parent.id`.
2. **Thao tác chỉ đọc của `child-view`:**
   - Chỉ được truy vấn dữ liệu gắn với đúng `session.child_id` (`Event.child_id == session.child_id`, `AuditLog.child_id == session.child_id` hoặc log thuộc `session.parent_id` liên quan tới trẻ đó).
   - Bị chặn (`HTTP 403`) đối với mọi thao tác ghi của phụ huynh.
3. **Thao tác của Agent (Device JWT):**
   - `POST /events/batch`, `GET /policy/{device_id}`, heartbeat và WebSocket bắt buộc kiểm tra `Device.is_active == True`, `payload.device_id == current_device.id`, và `payload.child_id == current_device.child_id`.
4. **Cascade xóa dữ liệu:**
   - Xóa `Parent` → xóa cascade toàn bộ `children`, `devices`, `policies`, `events`, `child_requests`, `sessions`, `refresh_tokens`, `enrollment_codes`, `audit_logs`, `reward_tasks`, `child_view_codes`, `device_alerts`, `app_display_names`.
   - Xóa `Child` → xóa cascade `devices`, `policies`, `events`, `child_requests`, `enrollment_codes`, `sessions` (scope trẻ), `reward_tasks`, `child_view_codes`, `device_alerts`, `app_display_names`; `audit_logs.child_id` chuyển thành `NULL` (`ON DELETE SET NULL`) để bảo toàn nhật ký kiểm toán của phụ huynh.
   - Nút "Xóa toàn bộ dữ liệu của con tôi" (`POST /privacy/{child_id}/delete-all`) xóa `events`, `app_display_names`, `device_alerts`, `child_requests`, `reward_tasks` của trẻ và gửi lệnh `wipe_local_cache` xuống Agent.
