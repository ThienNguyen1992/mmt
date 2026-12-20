# Authenticator (TOTP 2FA) — Test Cases (`AUTH-2FA-01`..`08`)

> **Phân hệ:** `guide/Testcase/authentication/` · **Số lượng:** `8 / 10` test case tối đa  
> **Chia 2 phân vùng:** Phần A (Happy Cases & Demo Báo cáo) · Phần B (Edge Cases — có thể Skip khi demo nhanh)  
> **URL giao diện:** `http://localhost:5173` (cuối trang **Tổng quan**) · **API:** `/auth/totp/*`

## Tài khoản kiểm thử mẫu

| Vai trò | Email (User) | Mật khẩu (Password) | Ghi chú |
| --- | --- | --- | --- |
| Phụ huynh (mẫu) | `phuhuynh.demo@example.com` | `DemoPassword123!` | Tài khoản chính bật/tắt 2FA |
| Quản trị viên (Admin) | `admin.demo@example.com` | `AdminDemo123!` | Dùng kiểm tra chặn bật 2FA (`403`) ở Edge Case |

---

## Phân vùng 1 — Happy Cases & Case Demo Báo cáo Đồ án (`Bắt buộc chạy`)

### AUTH-2FA-DEMO-01 — Khởi tạo & Kích hoạt TOTP 2FA bằng QR Authenticator + Nhận 8 Backup Codes

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-2FA-DEMO-01` |
| **Tiêu đề / Tóm tắt** | Phụ huynh bấm kích hoạt 2FA, quét QR vào app Authenticator, nhập OTP 6 số và nhận 8 mã khôi phục |
| **Điều kiện tiên quyết** | - Đang đăng nhập bằng Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`).<br>- Tài khoản đang ở trạng thái **Chưa bật 2FA**. |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!`<br>- **Ứng dụng:** Google Authenticator / Microsoft Authenticator / Authy |
| **Các bước thực hiện** | 1. Tại trang **Tổng quan**, cuộn xuống thẻ **Bảo mật 2 lớp (TOTP 2FA)**.<br>2. Bấm **Kích hoạt TOTP 2FA** (`POST /auth/totp/setup`).<br>3. Mở app Authenticator trên điện thoại quét ảnh QR (hoặc nhập tay chuỗi `secret` Base32 hiện bên cạnh).<br>4. Nhập mã OTP 6 số hiện trên app vào ô xác nhận → bấm **Xác nhận bật 2FA** (`POST /auth/totp/enable`). |
| **Kết quả mong đợi** | - `POST /auth/totp/setup` trả `HTTP 200` gồm `secret`, `otpauth_uri` (`issuer=OpenGuard Kids`) và ảnh QR SVG (`qr_data_url`).<br>- `POST /auth/totp/enable` trả `HTTP 200` (`totp_enabled: true`, `backup_codes` gồm **8 mã dự phòng**), badge chuyển sang **Đã bật 2FA** và ghi `AuditLog` (`action="enable_totp"`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-2FA-DEMO-02 — Tắt TOTP 2FA thành công bằng Mật khẩu + OTP 6 số

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-2FA-DEMO-02` |
| **Tiêu đề / Tóm tắt** | Phụ huynh tắt bảo mật 2 lớp khi xác thực đúng cả mật khẩu hiện tại và mã OTP 6 số |
| **Điều kiện tiên quyết** | - Tài khoản `phuhuynh.demo@example.com` đang bật TOTP 2FA (sau `AUTH-2FA-DEMO-01`). |
| **Dữ liệu kiểm thử** | - **Password:** `DemoPassword123!`<br>- **OTP:** Mã 6 số hiện tại trên app Authenticator |
| **Các bước thực hiện** | 1. Tại thẻ **Bảo mật 2 lớp (TOTP 2FA)** trên trang **Tổng quan**, nhập mật khẩu `DemoPassword123!` vào ô **Mật khẩu**.<br>2. Nhập mã OTP 6 số hợp lệ từ app Authenticator → bấm nút **Tắt 2FA**.<br>3. Đăng xuất và đăng nhập lại bằng `phuhuynh.demo@example.com` / `DemoPassword123!`. |
| **Kết quả mong đợi** | - `POST /auth/totp/disable` trả `HTTP 200` (`totp_enabled: false`), xóa `totp_secret_enc` và `totp_backup_hashes_json` trong DB, ghi `AuditLog` (`action="disable_totp"`).<br>- Badge trở về **Chưa bật 2FA**.<br>- Bước 3 đăng nhập thẳng 1 bước, không hỏi OTP nữa. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-2FA-DEMO-03 — Kiểm tra tính nhất quán Audit Log khi Bật / Tắt 2FA

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-2FA-DEMO-03` |
| **Tiêu đề / Tóm tắt** | Kiểm tra Nhật ký Audit ghi nhận đầy đủ lịch sử bật/tắt 2FA để phụ huynh theo dõi bảo mật |
| **Điều kiện tiên quyết** | - Đã chạy `AUTH-2FA-DEMO-01` và/hoặc `AUTH-2FA-DEMO-02`. |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!` |
| **Các bước thực hiện** | 1. Mở tab **Nhật ký Audit** (`AuditPage`).<br>2. Kiểm tra các dòng mới nhất trên cùng. |
| **Kết quả mong đợi** | - Hiển thị dòng `Kích hoạt TOTP 2FA` (`old_value="totp_enabled=false"`, `new_value="totp_enabled=true"`) và `Tắt TOTP 2FA` (`old_value="totp_enabled=true"`, `new_value="totp_enabled=false"`) kèm IP và thời gian. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

## Phân vùng 2 — Case Chi tiết & Edge Cases (`Có thể Skip — chạy khi Thầy hỏi sâu`)

### AUTH-2FA-EDGE-01 — Kích hoạt 2FA thất bại khi nhập sai mã OTP 6 số (hoặc chưa quét/chưa setup)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-2FA-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Từ chối bật 2FA nếu nhập sai mã OTP xác nhận lần đầu (`HTTP 400`) |
| **Điều kiện tiên quyết** | - Tài khoản `phuhuynh.demo@example.com` đã bấm **Kích hoạt TOTP 2FA** (`setup` xong) và đang hiện form nhập OTP. |
| **Dữ liệu kiểm thử** | - **OTP sai:** `000000` (hoặc chuỗi 5 chữ số `12345`) |
| **Các bước thực hiện** | 1. Ở bước xác nhận bật 2FA, nhập `000000` → bấm **Xác nhận bật 2FA**.<br>2. *(Kiểm tra API)* Nếu chưa gọi `/totp/setup` mà gọi thẳng `POST /auth/totp/enable` sẽ ra lỗi chưa khởi tạo. |
| **Kết quả mong đợi** | - `POST /auth/totp/enable` trả **`HTTP 400`** với lỗi `"Mã OTP 6 số không đúng"` (chưa bật `totp_enabled`, chưa sinh `backup_codes`).<br>- API gọi thẳng khi chưa setup trả `HTTP 400` (`"Chưa khởi tạo thiết lập TOTP"`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-2FA-EDGE-02 — Gọi lại `setup` hoặc `enable` khi 2FA đã được bật (`HTTP 409`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-2FA-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Không cho phép ghi đè khóa bí mật TOTP nếu tài khoản đã bật 2FA trước đó |
| **Điều kiện tiên quyết** | - Tài khoản `phuhuynh.demo@example.com` đang bật 2FA (`totp_enabled = True`). |
| **Dữ liệu kiểm thử** | - **Cookie phiên Phụ huynh + `X-CSRF-Token`** |
| **Các bước thực hiện** | 1. Trên UI: kiểm tra không còn nút **Kích hoạt TOTP 2FA**, chỉ hiện form **Tắt 2FA**.<br>2. Dùng Postman/DevTools gọi `POST /auth/totp/setup` hoặc `POST /auth/totp/enable`. |
| **Kết quả mong đợi** | - Server trả **`HTTP 409 Conflict`**: `"TOTP 2FA đã được kích hoạt trước đó"` (hoặc `"TOTP 2FA đã được kích hoạt"`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-2FA-EDGE-03 — Tắt 2FA thất bại khi sai Mật khẩu hoặc sai OTP (`HTTP 401`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-2FA-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Chặn tắt 2FA nếu kẻ gian có phiên đăng nhập nhưng nhập sai mật khẩu hoặc sai OTP |
| **Điều kiện tiên quyết** | - Tài khoản `phuhuynh.demo@example.com` đang bật 2FA. |
| **Dữ liệu kiểm thử** | - **Case A:** Password sai `WrongPass123!` + OTP đúng<br>- **Case B:** Password đúng `DemoPassword123!` + OTP sai `000000` |
| **Các bước thực hiện** | 1. Tại form **Tắt bảo mật 2 lớp (2FA)**, thử Case A → bấm **Tắt 2FA**.<br>2. Thử tiếp Case B → bấm **Tắt 2FA**. |
| **Kết quả mong đợi** | - **Case A:** Trả **`HTTP 401`** (`"Mật khẩu không đúng"`).<br>- **Case B:** Trả **`HTTP 401`** (`"Mã OTP 2FA không đúng"`).<br>- Tài khoản vẫn giữ nguyên trạng thái `Đã bật 2FA`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-2FA-EDGE-04 — Tắt 2FA thành công bằng Mã khôi phục dự phòng (Backup Code)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-2FA-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Cho phép phụ huynh dùng 1 trong 8 backup code để tắt 2FA khi mất điện thoại |
| **Điều kiện tiên quyết** | - Tài khoản `phuhuynh.demo@example.com` đang bật 2FA và còn ít nhất 1 backup code chưa dùng. |
| **Dữ liệu kiểm thử** | - **Password:** `DemoPassword123!`<br>- **Backup code:** 1 mã chưa dùng (ví dụ `ABCD-EFGH`) |
| **Các bước thực hiện** | 1. Tại form **Tắt 2FA**, nhập `DemoPassword123!` và mã dự phòng `ABCD-EFGH` → bấm **Tắt 2FA**. |
| **Kết quả mong đợi** | - `POST /auth/totp/disable` chấp nhận backup code (`_verify_totp_or_backup`), trả `HTTP 200` (`totp_enabled: false`) và xóa toàn bộ khóa 2FA cũ. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-2FA-EDGE-05 — Phân quyền & CSRF cho API `/auth/totp/*` (`HTTP 403`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-2FA-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Chỉ vai trò `parent` kèm `X-CSRF-Token` mới được gọi API TOTP; `admin` và `child-view` bị chặn |
| **Điều kiện tiên quyết** | - Có phiên đăng nhập `admin` (`admin.demo@example.com` / `AdminDemo123!`) hoặc `child-view`. |
| **Dữ liệu kiểm thử** | - **Admin:** `admin.demo@example.com` / `AdminDemo123!`<br>- **Endpoint:** `GET /auth/totp/status`, `POST /auth/totp/setup` |
| **Các bước thực hiện** | 1. Dùng phiên Admin (hoặc `child-view`) gọi `GET /auth/totp/status` hoặc `POST /auth/totp/setup`.<br>2. Dùng phiên Phụ huynh gọi `POST /auth/totp/setup` nhưng bỏ trống `X-CSRF-Token`. |
| **Kết quả mong đợi** | - **Bước 1:** `get_current_parent` chặn trả **`HTTP 403 Forbidden`**.<br>- **Bước 2:** `csrf_protect` chặn trả **`HTTP 403 Forbidden`**. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |
