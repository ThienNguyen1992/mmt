# API Contract — OpenGuard Kids (OGK-012)

Tài liệu chuẩn hóa toàn bộ giao tiếp HTTP/HTTPS và WebSocket của `openguard-server`.

---

## 1. Quy ước chung & 10 nhóm Prefix chuẩn

- **Base URL (Lab TLS):** `https://<server-host>:8443` (hoặc `http://127.0.0.1:8000` khi chạy dev cục bộ)
- **Swagger / OpenAPI:** `GET /docs`, `GET /openapi.json`
- **Quy tắc Prefix:** Toàn dự án **KHÔNG** chèn `/api/` vào bất kỳ route nào. Toàn bộ API và Dashboard sử dụng thống nhất đúng **10 nhóm prefix** (kèm `GET /health`):
  1. `/auth` — Đăng ký, đăng nhập, đăng xuất, chuyển phiên `child-view`
  2. `/enroll` — Tạo mã ghép đôi (Nghị định 13/2023), enroll thiết bị, refresh & revoke token
  3. `/policy` — Phát hành/tải chính sách ký Ed25519 và heartbeat 60s
  4. `/events` — Tiếp nhận lô sự kiện chuẩn 7 trường từ Agent
  5. `/commands` — Kênh WebSocket lệnh khẩn (< 5s) và endpoint gửi lệnh từ phụ huynh
  6. `/reports` — API thống kê ngày/tuần, Top 10 app/domain, số lần bị chặn
  7. `/audit` — Nhật ký kiểm toán append-only (phụ huynh & trẻ `child-view` đọc)
  8. `/requests` — Luồng yêu cầu NT3 (*Xin thêm giờ*, *Báo chặn nhầm*)
  9. `/privacy` — Xóa toàn bộ dữ liệu trẻ (Server DB + lệnh `wipe_local_cache` Agent)
  10. `/dashboard` — Giao diện web responsive mobile cho phụ huynh & trẻ

### Chuẩn xác thực & bảo mật (F5)

| Cơ chế | Đối tượng áp dụng | Chi tiết |
|---|---|---|
| **Session Cookie (`ogk_session`)** | `parent`, `admin`, `child-view` | Cookie `HttpOnly`, `Secure`, `SameSite=Lax`, hạn `12h` (`43200s`), lưu trạng thái `revoked` phía server |
| **CSRF Protection** | Mọi `POST/PUT/PATCH/DELETE` từ trình duyệt | API JSON dùng header `X-CSRF-Token`; HTML Form Dashboard dùng hidden field `csrf_token` (`validate_csrf_value`) |
| **Device Bearer JWT** | Agent (`device_id`) | Header `Authorization: Bearer <access_token>` (hạn `15m`, payload `sub=device_id`, `type="access"`). Làm mới qua `/enroll/refresh` |
| **WebSocket Auth** | Agent (`/commands/ws/{device_id}`) | Header `Authorization: Bearer <access_token>` (TLS 1.2+ + Certificate Pinning); đóng code `4401` nếu token hết hạn/không hợp lệ |
| **Rate Limit** | `/auth/*`, `/enroll/*` | `slowapi` theo IP nguồn (`HTTP 429` khi vượt ngưỡng) |
| **Chống IDOR** | Mọi route có `child_id` / `device_id` / `request_id` | Kiểm tra `Child.parent_id == current_parent.id` (hoặc `session.child_id == child_id` với `child-view`) ở tầng truy vấn SQLAlchemy |

---

## 2. System Health

### `GET /health`
- **Trạng thái:** Đã triển khai (`app/main.py`)
- **Auth:** Không yêu cầu
- **Response `200 OK`:**
```json
{"status": "ok"}
```

---

## 3. Nhóm `/auth` — Xác thực & Phiên làm việc

| Method | Path | Auth | CSRF | Rate Limit | Mô tả & Trạng thái |
|---|---|---|---|---|---|
| `POST` | `/auth/login` | Public | Không | `10/minute` | Đăng nhập tạo cookie `ogk_session` 12h + khóa 15p sau 5 lần sai (`423`), hoặc trả `requires_totp` nếu bật 2FA |
| `POST` | `/auth/login/totp` | Public (Challenge Token) | Không | `10/minute` | Bước 2 xác thực OTP 6 số hoặc backup code để nhận cookie `ogk_session` |
| `GET` | `/auth/totp/status` | Cookie (`parent`) | Không | — | Kiểm tra trạng thái bật/tắt 2FA TOTP |
| `POST` | `/auth/totp/setup` | Cookie (`parent`) | Có | — | Sinh TOTP secret (mã hóa AES-GCM) và QR SVG |
| `POST` | `/auth/totp/enable` | Cookie (`parent`) | Có | — | Xác nhận OTP 6 số đầu tiên để bật 2FA và cấp 8 backup codes |
| `POST` | `/auth/totp/disable` | Cookie (`parent`) | Có | — | Tắt 2FA sau khi kiểm tra mật khẩu và OTP/backup code |
| `POST` | `/auth/logout` | Cookie | Có | — | Đánh dấu `Session.revoked = True` & xóa cookie `ogk_session` |
| `POST` | `/auth/change-password` | Cookie (`parent`, `admin`) | Có | `10/minute` | Đổi mật khẩu (cần mật khẩu hiện tại, mới ≥ 10 ký tự và khác cũ). Bắt buộc ở lần đăng nhập đầu của phụ huynh do admin tạo; thu hồi các phiên khác |
| `POST` | `/auth/child-view-code` | Cookie (`parent`) | Có | `10/minute` | Phụ huynh tạo mã 8 ký tự (hạn 10 phút, dùng 1 lần) cho trẻ vào phiên `child-view` |
| `POST` | `/auth/child-login` | Public (Child-view Code) | Không | `10/minute` | Đổi mã 8 ký tự lấy cookie `ogk_session` thực (`role="child-view"`, gắn `child_id`) |

### Chi tiết Schema `/auth`
- **`POST /auth/login`** (`200 OK`):
  - Request (`LoginRequest`): `{"email": "...", "password": "..."}`
  - Response: `{"message": "...", "parent_id": "<uuid>", "role": "parent|admin", "must_change_password": false, "csrf_token": "<token>"}` + `Set-Cookie: ogk_session=...; HttpOnly; Secure; SameSite=Lax; Max-Age=43200`.
  - Lỗi: `401` (sai thông tin), `423` (khóa tạm 15 phút sau 5 lần sai), `429`.
  - `must_change_password=true` khi tài khoản do admin tạo và chưa đổi mật khẩu tạm: mọi API nghiệp vụ của phụ huynh trả `403` (header `X-Password-Change-Required: 1`) cho tới khi gọi `POST /auth/change-password`. `/auth/me`, `/auth/logout` và `/auth/change-password` vẫn dùng được.
- **`POST /auth/change-password`** (`200 OK`):
  - Request (`ChangePasswordRequest`): `{"current_password": "...", "new_password": "..."}`
  - Response: `{"message": "Đã đổi mật khẩu", "must_change_password": false}`
  - Lỗi: `401` (sai mật khẩu hiện tại), `422` (mật khẩu mới < 10 ký tự hoặc trùng mật khẩu cũ), `423` (đang bị khóa tạm), `403` (thiếu CSRF hoặc phiên `child-view`).

---

## 4. Nhóm `/enroll` — Ghép đôi & Token Thiết bị

| Method | Path | Auth | CSRF | Rate Limit | Mô tả |
|---|---|---|---|---|---|
| `POST` | `/enroll/create-code` | Cookie (`parent`) | Có | `10/minute` | Sinh mã ghép đôi 8 ký tự (bỏ `0/O/1/I`), hạn 10 phút, bắt buộc `consent_confirmed=True` |
| `POST` | `/enroll/device` | Public (Enrollment Code) | Không | `10/minute` | Agent đổi mã + hardware fingerprint lấy `device_id`, `child_id`, JWT, refresh token, `policy_public_key_pem` |
| `POST` | `/enroll/refresh` | Refresh Token | Không | `20/minute` | Đổi `refresh_token` lấy `access_token` mới (15 phút) |
| `POST` | `/enroll/revoke/{device_id}` | Cookie (`parent`) | Có | — | Gỡ thiết bị (`is_active=False`), thu hồi mọi `RefreshToken`, ghi `AuditLog` |

### Chi tiết Schema `/enroll`
- **`POST /enroll/create-code`**:
  - Request: `{"child_id": "<uuid>", "consent_confirmed": true}` (`False` → `422`)
  - Response: `{"code": "AB23CD45", "expires_at": "<iso-utc>"}`
- **`POST /enroll/device`**:
  - Request: `{"code": "AB23CD45", "fingerprint": "<sha256-hw>", "device_name": "Laptop Windows"}`
  - Response: `{"device_id": "<uuid>", "child_id": "<uuid>", "access_token": "<jwt>", "refresh_token": "<raw>", "policy_public_key_pem": "-----BEGIN PUBLIC KEY-----..."}`
  - Lỗi: `404` (sai mã), `410` (mã đã dùng hoặc hết hạn).
  - **Policy ban đầu:** nếu thiết bị chưa có policy, server tạo ngay **policy v1 đã ký Ed25519** gắn với trẻ: chép policy mới nhất từ máy khác đang hoạt động của cùng trẻ; nếu không có thì dùng mặc định `quota_weekday_min = 90`, `quota_weekend_min = 120` và nhóm chặn theo độ tuổi (`6-11`: `social_media`, `inappropriate`; `12-15`: `inappropriate`). Ghi `AuditLog` `create_initial_policy` (`actor_role = agent`). Cài lại cùng máy (cùng fingerprint) giữ nguyên policy cũ.
- **`POST /enroll/refresh`**:
  - Request: `{"refresh_token": "<raw>"}`
  - Response: `{"access_token": "<jwt>"}` (`401` nếu token revoked/hết hạn hoặc thiết bị đã bị gỡ).

---

## 5. Nhóm `/policy` — Chính sách Ed25519 & Heartbeat

| Method | Path | Auth | CSRF | Mô tả |
|---|---|---|---|---|
| `POST` | `/policy/{device_id}` | Cookie (`parent`) | Có | Tạo version mới (`PolicyContent`), ký Ed25519 bằng Private Key, ghi `AuditLog` với IP thực |
| `GET` | `/policy/{device_id}` | Device Bearer JWT | Không | Agent tải policy mới nhất kèm chữ ký `signature` Ed25519 (chỉ phủ `content`, giữ cho tương thích) và `bound_signature` (phủ cả `device_id` + `version` + `content`; Agent mới BẮT BUỘC dùng chữ ký này và từ chối phiên bản thấp hơn bản đang áp dụng để chống phát lại) (`device.id == device_id`) |
| `GET` | `/policy/{device_id}/history` | Cookie (`parent`) | Không | Phụ huynh xem lịch sử thay đổi policy tóm tắt (10 mục/trang, mới nhất trước) |
| `POST` | `/policy/heartbeat/{device_id}` | Device Bearer JWT | Không | Agent báo cáo trạng thái mỗi 60s, Server cập nhật `last_seen_at` & báo có bản policy mới hay không |
| `POST` | `/policy/disconnect/{device_id}` | Device Bearer JWT | Không | Agent báo ngắt kết nối tức thì (vd bị tắt Windows Service) và ghi cảnh báo `DeviceAlert` |

### Chi tiết Schema `/policy`
- **`POST /policy/{device_id}` & `GET /policy/{device_id}`** → `PolicyResponse`:
  - `{"policy_id": "<uuid>", "device_id": "<uuid>", "version": 2, "content": {PolicyContent}, "signature": "<base64-ed25519>", "bound_signature": "<base64-ed25519>", "created_at": "<iso-utc>"}`
- **`POST /policy/heartbeat/{device_id}`**:
  - Request (`HeartbeatRequest`): `{"policy_version": 1, "quota_used_min": 35, "is_locked": false, "offline_since_iso": null, "security_flags": []}`
  - `offline_since_iso` + `offline_used_sec` (chỉ ở heartbeat đầu tiên sau khi có mạng lại): mốc bắt đầu mất kết nối và số giây trẻ thực sự dùng máy trong lúc đó. Từ **10 phút** trở lên Server tạo `DeviceAlert` `offline_while_using` (gộp vào thẻ chưa đọc); số giây bị giới hạn bằng thời gian mất kết nối.
  - `security_flags` (tùy chọn, tối đa 8 mã): cờ an ninh Agent phát hiện: `child_account_is_admin` — tài khoản Windows đang đăng nhập thuộc nhóm Administrators (kiểm tra SID `S-1-5-32-544` trong token của Tray); `clock_tamper_detected`; `tray_stopped` / `tray_resumed` (Tray bị End task / chạy lại); `agent_unexpected_exit` (Service bị tắt đột ngột). Server tạo `DeviceAlert` cùng loại nếu chưa có cảnh báo chưa đọc; mã lạ bị bỏ qua. Chỉ gửi mã, không gửi tên tài khoản.
  - Response (`HeartbeatResponse`): `{"server_policy_version": 2, "policy_update_available": true, "server_utc": "<iso-utc>", "pending_commands": []}`

---

## 6. Nhóm `/events` — Thu thập Sự kiện Tối thiểu (NT2 / F3)

| Method | Path | Auth | CSRF | Mô tả & Trạng thái |
|---|---|---|---|---|
| `POST` | `/events/batch` | Device Bearer JWT | Không | Nhận tối đa 200 event/lô, chống trùng `idempotency_key` — **Đã triển khai** |
| `POST` | `/events/app-names` | Device Bearer JWT | Không | Agent báo danh bạ tên hiển thị app (đọc từ file `.exe` trên máy trẻ) để web hiện "Apex Legends" thay vì `r5apex.exe` — **Đã triển khai** |

### Chi tiết Schema `POST /events/batch`
- **Request (`EventBatchRequest`):**
  - `events`: danh sách tối đa `200` `EventItem` (`extra="forbid"`):
    - `idempotency_key`: `str` (`1..128` ký tự, UUIDv4)
    - 7 trường nghiệp vụ bắt buộc: `ts` (`datetime`), `device_id` (`str`), `child_id` (`str`), `type` (`EventType` 9 giá trị), `subject` (`str | null`, ≤ 255 ký tự, cấm `://`, `/`, `?`, `=`, `#`), `duration_sec` (`int >= 0`), `policy_id` (`str | null`).
- **Response `200 OK` (`EventBatchResponse`):**
  - `{"inserted": 2, "skipped_duplicates": 0}`
- **Hành vi đặc biệt (NT3):** Event `type == "unlock_request"` tự tạo bản ghi `ChildRequest` (`extra_time` hoặc `wrong_block:<domain>`).
- **Lỗi:** `401` (thiếu/sai JWT hoặc thiết bị bị gỡ), `403` (`device_id`/`child_id` không khớp token), `422` (`type` lạ, thừa trường, hoặc `subject` chứa URL đầy đủ/path/query).

### Chi tiết Schema `POST /events/app-names`
- **Request (`AppNamesRequest`):** `names`: tối đa `100` `AppNameItem` (`extra="forbid"`):
  - `process_name`: `str` (`1..255`, chuẩn hóa chữ thường, chỉ là tên file, cấm `/`, `\`, `:`, `?`, `=`, `#`)
  - `display_name`: `str` (`1..120`, bỏ ký tự điều khiển, cấm `<`, `>`, `://`)
- **Response `200 OK`:** `{"saved": 1, "updated": 0, "skipped": 0}` (`skipped` = vượt giới hạn 500 tên/thiết bị).
- **Quyền riêng tư:** chỉ là metadata phần mềm (tên sản phẩm trong file `.exe`), không phải dữ liệu hoạt động. Bị xóa cùng thiết bị và khi phụ huynh bấm "Xóa toàn bộ dữ liệu".
- **Thứ tự tra tên trong báo cáo:** bảng chuẩn `APP_DISPLAY_NAMES` → danh bạ thiết bị báo → tên file viết lại. Danh bạ không bao giờ ghi đè bảng chuẩn.

---

## 7. Nhóm `/commands` — Lệnh khẩn WebSocket (< 5 giây)

| Protocol / Method | Path | Auth | CSRF | Mô tả |
|---|---|---|---|---|
| `WS` / `WSS` | `/commands/ws/{device_id}` | Header `Authorization: Bearer <jwt>` | Không | Kênh push lệnh khẩn + `ping`/`pong` keep-alive (đóng `4401` khi unauthorized) |
| `POST` | `/commands/send/{device_id}` | Cookie (`parent`) | Có | Đẩy lệnh `lock_now`, `unlock`, `add_minutes`, `wipe_local_cache` tới thiết bị và ghi `AuditLog` |

### Chi tiết Schema `/commands`
- **`POST /commands/send/{device_id}`**:
  - Request: `{"type": "lock_now|unlock|add_minutes|wipe_local_cache", ...}` (vd `{"type": "add_minutes", "minutes": 15}`)
  - Response: `{"delivered": true, "command": {...}}` (`422` nếu `type` ngoài 4 lệnh cho phép, `404` nếu thiết bị không thuộc phụ huynh).

---

## 8. Nhóm `/reports` — Thống kê Hoạt động (Phụ huynh & Trẻ)

| Method | Path | Auth | Mô tả |
|---|---|---|---|
| `GET` | `/reports/{child_id}/daily` | Cookie (`parent`, `child-view`) | Tóm tắt một ngày: `date`, `total_minutes`, `total_seconds` (chính xác đến giây, trang của trẻ hiện giờ:phút:giây như Tray), `blocked_count`, `apps` (`duration_sec` + phút theo app), `hourly` (24 giờ). Query: `target_date`, `tz_offset_min` (mặc định 0 = UTC; web gửi múi giờ trình duyệt, vd 420) |
| `GET` | `/reports/{child_id}/weekly` | Cookie (`parent`, `child-view`) | `trend`: phút sử dụng mỗi ngày trong `num_days` ngày gần nhất (mặc định 7). Query: `num_days`, `tz_offset_min` |
| `GET` | `/reports/{child_id}/top-apps` | Cookie (`parent`, `child-view`) | Top 10 ứng dụng sử dụng nhiều nhất (từ `app_stop`) |
| `GET` | `/reports/{child_id}/top-domains` | Cookie (`parent`, `child-view`) | Top 10 tên miền cấp hai eTLD+1 truy cập nhiều nhất (từ `domain_query`) |
| `GET` | `/reports/{child_id}/blocked` | Cookie (`parent`, `child-view`) | Thống kê số lần bị chặn app/domain |
| `GET` | `/reports/{child_id}/activity-slots` | Cookie (`parent`, `child-view`) | Ma trận khung giờ hoạt động (mặc định 4 ngày × 96 ô 15 phút) kèm tên app thân thiện mỗi ô. Query: `days` (1–14, mặc định 4), `slot_min` (5–60, mặc định 15), `tz_offset_min` (−720–840, mặc định 420 = UTC+7) |
| `GET` | `/reports/{child_id}/current-policy` | Cookie (`parent`, `child-view`) | Trả về chính sách hiện tại đang áp dụng (hoặc mặc định ban đầu) của trẻ để hiển thị minh bạch NT5 |

- **Kiểm tra quyền (IDOR/RBAC):** `child-view` chỉ được phép truy vấn đúng `session.child_id == child_id` (khác → `403`); `parent` phải là chủ sở hữu `Child.parent_id == parent.id` (khác → `404`).

---

## 9. Nhóm `/audit` — Nhật ký Kiểm toán Minh bạch (NT5)

| Method | Path | Auth | Mô tả |
|---|---|---|---|
| `GET` | `/audit` | Cookie (`parent`, `child-view`) | Lấy danh sách `AuditLog` chỉ đọc (lọc theo `?child_id=...`); `child-view` chỉ xem được log của chính mình |

---

## 10. Nhóm `/requests` — Yêu cầu của Trẻ (NT3)

| Method | Path | Auth | CSRF | Mô tả |
|---|---|---|---|---|
| `GET` | `/requests` | Cookie (`parent`, `child-view`) | Không | Danh sách yêu cầu *Xin thêm giờ* / *Báo chặn nhầm* (`child-view` chỉ xem của mình) |
| `GET` | `/requests/api` | Cookie (`parent`) | Không | Danh sách JSON yêu cầu của trẻ thuộc phụ huynh |
| `POST` | `/requests/{request_id}/respond` | Cookie (`parent`) | Có | Phụ huynh Duyệt/Từ chối (`approved`/`rejected`), tự đẩy WS `add_minutes` hoặc mở `custom_allowed_domains` (ký Ed25519) + ghi event `override_granted` |

---

## 11. Nhóm `/privacy` — Retention 90 ngày & Xóa toàn bộ dữ liệu (F3)

| Method | Path | Auth | CSRF | Mô tả |
|---|---|---|---|---|
| `POST` | `/privacy/{child_id}/delete-all` | Cookie (`parent`) | Có | Xóa toàn bộ `Event` và `ChildRequest` của trẻ trên Server DB + gửi lệnh `wipe_local_cache` xóa `ogk_agent.db` trên Agent |

---

## 11b. Nhóm `/admin` — Quản trị tài khoản (vai trò `admin`)

Tối thiểu quyền: admin chỉ quản lý tài khoản. Mọi API báo cáo, policy, lệnh, thiết bị, yêu cầu, nhật ký và xóa dữ liệu trả `403` cho admin. Thao tác của admin được ghi vào `AuditLog` của chính gia đình bị tác động (`actor_role="admin"`).

| Method | Path | Auth | CSRF | Mô tả |
|---|---|---|---|---|
| `GET` | `/admin/parents` | Cookie (`admin`) | Không | Danh sách phụ huynh: `email`, `created_at`, `locked`, `failed_login_count`, các bé (`name`, `age_group`, `device_count`). Không có dữ liệu hoạt động |
| `POST` | `/admin/parents` | Cookie (`admin`) | Có | Tạo tài khoản phụ huynh (`email`, `password` ≥ 10 ký tự) |
| `POST` | `/admin/parents/{parent_id}/unlock` | Cookie (`admin`) | Có | Mở khóa tài khoản bị khóa 15 phút do sai mật khẩu 5 lần |
| `POST` | `/admin/children` | Cookie (`admin`) | Có | Tạo hồ sơ trẻ cho phụ huynh (`parent_id`, `name`, `age_group`) |

---

## 12. Nhóm API cho React Frontend (`openguard-web`)

*(Giao diện HTML cũ trong `openguard-server/dashboard/` đã được tách hoàn toàn sang React `openguard-web/`.)*

| Method | Path | Auth | CSRF | Mô tả |
|---|---|---|---|---|
| `GET` | `/dashboard/transparency/{child_id}/export.json` | Cookie (`parent`, `child-view`) | Không | Xuất dữ liệu sử dụng & audit log của trẻ dạng JSON |
| `GET` | `/auth/me` | Cookie (`parent`, `admin`, `child-view`) | Không | Trả về thông tin phiên hiện tại (`parent_id`, `email`, `role`, `child_id`, `csrf_token`) cho React SPA |
| `GET` | `/children/overview` | Cookie (`parent`, `child-view`) | Không | Trả về JSON danh sách trẻ, thiết bị (`is_online`), và số yêu cầu chờ duyệt cho React SPA |
| `POST` | `/children` | Cookie (`parent`) | Header `X-CSRF-Token` | Tạo hồ sơ trẻ mới bằng JSON (`name`, `age_group`) |
| `GET` | `/devices/{device_id}/policy` | Cookie (`parent`) | Không | Lấy JSON Policy hiện hành của thiết bị cho trang React Policy Editor |
| `GET` | `/devices/alerts` | Cookie (`parent`, `child-view`) | Không | Lấy danh sách cảnh báo chưa xác nhận của thiết bị: ngắt kết nối và cảnh báo an ninh (`alert_type="child_account_is_admin"`) |
| `POST` | `/devices/alerts/{alert_id}/ack` | Cookie (`parent`) | Header `X-CSRF-Token` | Đánh dấu cảnh báo ngắt kết nối là đã đọc/xác nhận |

---

## 13. Tổng hợp Toàn bộ 37 Endpoint trên Server `:8443` (36 HTTP + 1 WebSocket)

| STT | Method | Endpoint | Nhóm | Ý nghĩa |
|---|---|---|---|---|
| 1 | `GET` | `/health` | System | Kiểm tra trạng thái sống của Server (`{"status":"ok"}`) |
| 2 | `POST` | `/auth/register` | Auth | Đăng ký tài khoản phụ huynh mới (Argon2id, mật khẩu ≥ 10 ký tự) |
| 3 | `POST` | `/auth/login` | Auth | Đăng nhập phụ huynh, cấp cookie `ogk_session` 12h + `csrf_token` |
| 4a | `POST` | `/auth/child-view-code` | Auth | Phụ huynh tạo mã 8 ký tự (hạn 10p) để trẻ mở phiên `child-view` |
| 4b | `POST` | `/auth/child-login` | Auth | Đổi mã 8 ký tự lấy phiên cookie thực (`role=child-view`) |
| 5 | `POST` | `/auth/logout` | Auth | Thu hồi session phía server & xóa cookie đăng nhập |
| 6 | `GET` | `/auth/me` | Auth / SPA | Lấy thông tin người dùng & `csrf_token` của phiên hiện tại cho React |
| 7 | `POST` | `/enroll/create-code` | Enroll | Tạo mã ghép đôi 8 ký tự (bắt buộc tick đồng ý Nghị định 13/2023) |
| 8 | `POST` | `/enroll/device` | Enroll | Agent đổi mã 8 ký tự lấy `device_id`, JWT, refresh token & public key Ed25519 |
| 9 | `POST` | `/enroll/refresh` | Enroll | Agent làm mới `access_token` khi gần hết hạn / gặp WS `4401` |
| 10 | `POST` | `/enroll/revoke/{device_id}` | Enroll | Phụ huynh thu hồi quyền truy cập của thiết bị |
| 10b | `GET` | `/enroll/agent-bundle` | Enroll | Tải gói cài đặt `.zip` (certs TLS + `agent_bootstrap.json` + `install_and_enroll.ps1`) cho máy trẻ |
| 11 | `POST` | `/policy/{device_id}` | Policy | Phụ huynh lưu Policy mới → Server ký Ed25519 & ghi `AuditLog` |
| 12 | `GET` | `/policy/{device_id}` | Policy | Agent tải Policy mới nhất kèm chữ ký Ed25519 |
| 13 | `POST` | `/policy/heartbeat/{device_id}` | Policy | Agent báo sống mỗi 60s, gửi trạng thái & nhận lệnh/version mới nhất |
| 13b | `POST` | `/policy/disconnect/{device_id}` | Policy | Agent báo ngắt kết nối tức thì và lưu `DeviceAlert` cảnh báo phụ huynh |
| 14 | `POST` | `/events/batch` | Events | Agent đẩy lô sự kiện telemetry (idempotent theo `event_id`) |
| 14b | `POST` | `/events/app-names` | Events | Agent báo danh bạ tên hiển thị app đọc từ file `.exe` (xem mục 6) |
| 15 | `WS` | `/commands/ws/{device_id}` | Commands | Kênh WebSocket đẩy lệnh khẩn `< 5s` (`lock_now`, `unlock`, `add_minutes`, `wipe_local_cache`) |
| 16 | `POST` | `/commands/send/{device_id}` | Commands | Phụ huynh bấm nút gửi lệnh khẩn tới Agent qua WebSocket |
| 17 | `GET` | `/reports/{child_id}/daily` | Reports | Thống kê tổng thời lượng & số lần chặn trong ngày |
| 18 | `GET` | `/reports/{child_id}/weekly` | Reports | Thống kê sử dụng 7 ngày gần nhất |
| 19 | `GET` | `/reports/{child_id}/top-apps` | Reports | Top ứng dụng dùng nhiều nhất |
| 20 | `GET` | `/reports/{child_id}/top-domains` | Reports | Top tên miền cấp hai (eTLD+1) truy cập nhiều nhất |
| 21 | `GET` | `/reports/{child_id}/blocked` | Reports | Thống kê app/domain bị chặn |
| 21b | `GET` | `/reports/{child_id}/activity-slots` | Reports | Ma trận khung giờ hoạt động theo ô 15 phút cho heatmap trang Báo cáo |
| 22 | `GET` | `/requests/api` | Requests | API JSON lấy danh sách yêu cầu NT3 cho React UI |
| 23 | `POST` | `/requests/{request_id}/respond` | Requests | Phụ huynh Duyệt / Từ chối yêu cầu NT3 (tự đẩy WS/cập nhật Policy) |
| 24 | `GET` | `/audit` | Audit | Nhật ký thay đổi luật chỉ đọc (JSON) |
| 25 | `POST` | `/privacy/{child_id}/delete-all` | Privacy | Xóa toàn bộ `Event` & `ChildRequest` trên Server + gửi `wipe_local_cache` xuống Agent |
| 26 | `GET` | `/children/overview` | SPA JSON | Lấy JSON danh sách trẻ, thiết bị (`is_online`), số yêu cầu chờ duyệt cho React |
| 27 | `POST` | `/children` | SPA JSON | Tạo hồ sơ trẻ mới từ React UI |
| 28 | `GET` | `/devices/{device_id}/policy` | SPA JSON | Lấy JSON Policy hiện hành của thiết bị cho trang React Policy Editor |
| 29 | `GET` | `/dashboard/transparency/{child_id}/export.json` | Export JSON | Xuất toàn bộ dữ liệu minh bạch của trẻ ra file JSON |
| 30 | `GET` | `/devices/alerts` | SPA JSON | Lấy danh sách cảnh báo ngắt kết nối thiết bị chưa xác nhận |
| 31 | `POST` | `/devices/alerts/{alert_id}/ack` | SPA JSON | Phụ huynh xác nhận đã đọc cảnh báo ngắt kết nối thiết bị |
| 32 | `GET` | `/admin/parents` | Admin | Danh sách phụ huynh & hồ sơ trẻ (không có dữ liệu hoạt động) |
| 33 | `POST` | `/admin/parents` | Admin | Tạo tài khoản phụ huynh |
| 34 | `POST` | `/admin/parents/{parent_id}/unlock` | Admin | Mở khóa tài khoản phụ huynh bị khóa do sai mật khẩu |
| 35 | `POST` | `/admin/children` | Admin | Tạo hồ sơ trẻ cho phụ huynh |
| 36 | `POST` | `/auth/login/totp` | Auth | Xác thực OTP 6 số / backup code bước 2 khi bật 2FA |
| 37 | `GET` | `/auth/totp/status` | Auth | Kiểm tra trạng thái TOTP 2FA của phụ huynh |
| 38 | `POST` | `/auth/totp/setup` | Auth | Sinh secret TOTP + QR SVG chuẩn bị bật 2FA |
| 39 | `POST` | `/auth/totp/enable` | Auth | Xác nhận OTP để bật TOTP 2FA & nhận backup codes |
| 40 | `POST` | `/auth/totp/disable` | Auth | Tắt TOTP 2FA khi nhập đúng mật khẩu + OTP |
| 41 | `GET` | `/rewards` | Rewards | Danh sách nhiệm vụ thưởng giờ (`parent` hoặc `child-view`) |
| 42 | `POST` | `/rewards` | Rewards | Phụ huynh giao nhiệm vụ thưởng giờ mới cho trẻ |
| 43 | `POST` | `/rewards/{task_id}/submit` | Rewards | Trẻ đánh dấu đã hoàn thành nhiệm vụ trên Web |
| 44 | `POST` | `/rewards/{task_id}/review` | Rewards | Phụ huynh duyệt/không duyệt nhiệm vụ đang `completed_pending`; tùy chọn `reward_minutes` (1–240) thay số phút thưởng, rồi tự đẩy `add_minutes` xuống Agent |
| 45 | `DELETE` | `/rewards/{task_id}` | Rewards | Phụ huynh xóa mềm (`deleted_at`, `assigned` → `cancelled`) chỉ khi trẻ chưa bấm gì; mọi trạng thái khác (kể cả `declined`) trả 409 để lưu vết |
| 46 | `GET` | `/rewards/device` | Rewards (Agent) | Agent lấy danh sách nhiệm vụ của trẻ |
| 47 | `POST` | `/rewards/device/{task_id}/submit` | Rewards (Agent) | Agent báo hoàn thành nhiệm vụ thay mặt trẻ (đường cũ, giữ để tương thích) |
| 47a | `POST` | `/rewards/device/{task_id}/action` | Rewards (Agent) | Tray của trẻ gửi `action`: `accept` (assigned→in_progress), `decline` (assigned→declined), `skip` (in_progress→declined), `complete` (in_progress→completed_pending) |
| 47b | `POST` | `/rewards/{task_id}/child-action` | Rewards | Như 47a nhưng từ Web chế độ trẻ em (`child-view`, CSRF) |
| 48 | `POST` | `/auth/change-password` | Auth | Đổi mật khẩu; bắt buộc ở lần đăng nhập đầu của phụ huynh do admin tạo |
| 49 | `GET` | `/reports/{child_id}/current-policy` | Reports (NT5) | Lấy tóm tắt chính sách hiện tại (hoặc mặc định) áp dụng cho hồ sơ trẻ |

Khi phụ huynh giao nhiệm vụ, Server gửi lệnh WebSocket `{"type": "reward_task_new", "task_id", "title", "reward_minutes"}`; khi xóa nhiệm vụ chưa nhận làm, gửi `{"type": "reward_task_cancelled", ...}`. Agent nhận lệnh thì hỏi lại `GET /rewards/device` ngay (ngoài ra tự hỏi mỗi 30 giây) và Tray hiện thông báo.

*(Ngoài 29 API + 1 WebSocket trên còn có `GET /docs`, `GET /openapi.json` của FastAPI Swagger.)*
