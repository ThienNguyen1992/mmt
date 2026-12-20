# Đổi mật khẩu lần đầu (Force Password Change) — Test Cases (`AUTH-PW-01`..`09`)

> **Phân hệ:** `guide/Testcase/authentication/` · **Số lượng:** `9 / 10` test case tối đa  
> **Chia 2 phân vùng:** Phần A (Happy Cases & Demo Báo cáo) · Phần B (Edge Cases — có thể Skip khi demo nhanh)  
> **URL giao diện:** `http://localhost:5173` (tự chuyển sang `ChangePasswordPage` khi `must_change_password=true`) · **API:** `POST /auth/change-password`

## Tài khoản kiểm thử mẫu

| Vai trò | Email (User) | Mật khẩu tạm (Admin đặt) | Mật khẩu mới (tự đặt) | Ghi chú |
| --- | --- | --- | --- | --- |
| Phụ huynh mới (do Admin tạo) | `phuhuynh.moi@example.com` | `ParentPass123!` | `MatKhauMoi456!` | Được tạo bởi `ADMIN-DEMO-02` (`must_change_password=True`) |
| Phụ huynh mẫu (seed sẵn) | `phuhuynh.demo@example.com` | `DemoPassword123!` | — | Có `must_change_password=False`, không bị ép đổi khi đăng nhập |
| Quản trị viên (Admin) | `admin.demo@example.com` | `AdminDemo123!` | — | Dùng để kiểm tra badge **`Chờ đổi mật khẩu`** → **`Hoạt động`** |

---

## Phân vùng 1 — Happy Cases & Case Demo Báo cáo Đồ án (`Bắt buộc chạy`)

### AUTH-PW-DEMO-01 — Phụ huynh mới bị ép đổi mật khẩu ở lần đăng nhập đầu tiên & đổi thành công

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-PW-DEMO-01` |
| **Tiêu đề / Tóm tắt** | Tài khoản do Admin tạo bị chuyển sang màn hình **Đặt mật khẩu mới**, đổi thành công rồi mới vào được Dashboard |
| **Điều kiện tiên quyết** | - Đã có tài khoản `phuhuynh.moi@example.com` do Admin tạo ở `ADMIN-DEMO-02` (`must_change_password = True`).<br>- Đã đăng xuất khỏi phiên Admin. |
| **Dữ liệu kiểm thử** | - **Email:** `phuhuynh.moi@example.com`<br>- **Mật khẩu tạm (hiện tại):** `ParentPass123!`<br>- **Mật khẩu mới:** `MatKhauMoi456!`<br>- **Nhập lại mật khẩu mới:** `MatKhauMoi456!` |
| **Các bước thực hiện** | 1. Mở `http://localhost:5173`, đăng nhập bằng `phuhuynh.moi@example.com` / `ParentPass123!`.<br>2. Quan sát giao diện không vào Dashboard mà chuyển sang màn hình **`Đặt mật khẩu mới`** (`ChangePasswordPage`).<br>3. Nhập Mật khẩu hiện tại `ParentPass123!`, Mật khẩu mới `MatKhauMoi456!`, Nhập lại `MatKhauMoi456!`.<br>4. Bấm **Đổi mật khẩu và tiếp tục** (`POST /auth/change-password`). |
| **Kết quả mong đợi** | - Bước 1: `POST /auth/login` và `GET /auth/me` đều trả `must_change_password: true`.<br>- Bước 4: `POST /auth/change-password` trả `HTTP 200` (`must_change_password: false`).<br>- UI tự chuyển vào trang **Tổng quan** của Phụ huynh và tải dữ liệu bình thường; ghi `AuditLog` (`action="change_password"`, `old_value="must_change_password=true"`, `new_value="must_change_password=false"`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-PW-DEMO-02 — Mật khẩu tạm hết hiệu lực & Đăng nhập lại bằng mật khẩu mới (Happy Case)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-PW-DEMO-02` |
| **Tiêu đề / Tóm tắt** | Sau khi đổi mật khẩu, mật khẩu tạm bị từ chối và lần đăng nhập sau bằng mật khẩu mới không bị ép đổi nữa |
| **Điều kiện tiên quyết** | - Đã hoàn tất đổi mật khẩu ở `AUTH-PW-DEMO-01`. |
| **Dữ liệu kiểm thử** | - **Email:** `phuhuynh.moi@example.com`<br>- **Mật khẩu tạm cũ (lỗi):** `ParentPass123!`<br>- **Mật khẩu mới (đúng):** `MatKhauMoi456!` |
| **Các bước thực hiện** | 1. Bấm **Đăng xuất**.<br>2. Thử đăng nhập lại bằng `phuhuynh.moi@example.com` và mật khẩu tạm cũ `ParentPass123!`.<br>3. Nhập lại mật khẩu mới `MatKhauMoi456!` → bấm **Đăng nhập**. |
| **Kết quả mong đợi** | - Bước 2: Trả **`HTTP 401`** (`"Email hoặc mật khẩu không đúng"`).<br>- Bước 3: `POST /auth/login` trả `HTTP 200` với `must_change_password: false` → vào thẳng **Tổng quan**, không hiện lại màn hình `ChangePasswordPage`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-PW-DEMO-03 — Chặn toàn bộ API nghiệp vụ khi chưa đổi mật khẩu (`HTTP 403` + Header)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-PW-DEMO-03` |
| **Tiêu đề / Tóm tắt** | Chứng minh không thể gọi thẳng API xem trẻ/audit/2FA để lách màn hình ép đổi mật khẩu |
| **Điều kiện tiên quyết** | - Có 1 tài khoản mới do Admin tạo (`must_change_password = True`) và vừa đăng nhập Bước 1 (chưa đổi mật khẩu). |
| **Dữ liệu kiểm thử** | - **Tài khoản tạm:** Email vừa tạo (ví dụ `first.login@example.com` / `ParentPass123!`)<br>- **Các API thử:** `GET /children/overview`, `GET /audit`, `GET /auth/totp/status` |
| **Các bước thực hiện** | 1. Đăng nhập tài khoản đang có `must_change_password = True` để lấy cookie phiên `ogk_session`.<br>2. Mở DevTools Console / Postman gọi thử `GET https://localhost:8443/children/overview`, `GET /audit`, `GET /auth/totp/status` trước khi đổi mật khẩu. |
| **Kết quả mong đợi** | - Hàm `ensure_password_current()` chặn tất cả với **`HTTP 403 Forbidden`**, kèm thông báo `"Bạn cần đổi mật khẩu lần đầu trước khi sử dụng hệ thống"` và header **`X-Password-Change-Required: 1`**.<br>- Chỉ `/auth/me`, `/auth/change-password`, `/auth/logout` còn hoạt động bình thường. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

## Phân vùng 2 — Case Chi tiết & Edge Cases (`Có thể Skip — chạy khi Thầy hỏi sâu`)

### AUTH-PW-EDGE-01 — Nhập sai mật khẩu hiện tại khi đổi mật khẩu (`HTTP 401`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-PW-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Từ chối đổi mật khẩu nếu nhập sai mật khẩu hiện tại và cộng dồn vào bộ đếm chống brute-force |
| **Điều kiện tiên quyết** | - Đang ở màn hình `ChangePasswordPage` của tài khoản có `must_change_password = True` (hoặc gọi API khi đã đăng nhập). |
| **Dữ liệu kiểm thử** | - **Mật khẩu hiện tại sai:** `SaiMatKhau123!`<br>- **Mật khẩu mới:** `MatKhauMoi456!` |
| **Các bước thực hiện** | 1. Trên `ChangePasswordPage`, nhập Mật khẩu hiện tại `SaiMatKhau123!`, Mật khẩu mới và Xác nhận `MatKhauMoi456!`.<br>2. Bấm **Đổi mật khẩu và tiếp tục**. |
| **Kết quả mong đợi** | - `POST /auth/change-password` trả **`HTTP 401`** với lỗi `"Mật khẩu hiện tại không đúng"`.<br>- Cờ `must_change_password` giữ nguyên `True`; `failed_login_count` tăng `+1` (sai 5 lần sẽ bị khóa 15 phút `423`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-PW-EDGE-02 — Mật khẩu mới trùng mật khẩu cũ hoặc xác nhận không khớp

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-PW-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Chặn đặt mật khẩu mới giống hệt mật khẩu tạm hoặc nhập 2 ô mật khẩu mới lệch nhau |
| **Điều kiện tiên quyết** | - Đang ở màn hình `ChangePasswordPage` của tài khoản `phuhuynh.moi@example.com` (mật khẩu tạm `ParentPass123!`). |
| **Dữ liệu kiểm thử** | - **Case A (Không khớp):** Mới `MatKhauMoi456!`, Nhập lại `KhacNhau789!`<br>- **Case B (Trùng cũ):** Hiện tại `ParentPass123!`, Mới `ParentPass123!`, Nhập lại `ParentPass123!` |
| **Các bước thực hiện** | 1. Nhập Case A trên UI → bấm **Đổi mật khẩu và tiếp tục**.<br>2. Nhập Case B trên UI (và kiểm tra tương tự qua `POST /auth/change-password`). |
| **Kết quả mong đợi** | - **Case A:** UI chặn ngay và hiện lỗi `"Hai mật khẩu mới không khớp."`.<br>- **Case B:** UI chặn hiện `"Mật khẩu mới phải khác mật khẩu hiện tại."`; nếu gọi thẳng API sẽ trả **`HTTP 422`** (`"Mật khẩu mới phải khác mật khẩu hiện tại"`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-PW-EDGE-03 — Mật khẩu mới ngắn hơn 10 ký tự (`minLength=10` / `HTTP 422`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-PW-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Kiểm tra ràng buộc độ dài tối thiểu 10 ký tự ở cả giao diện lẫn Pydantic `ChangePasswordRequest` |
| **Điều kiện tiên quyết** | - Đang có phiên hợp lệ trên màn hình `ChangePasswordPage` hoặc Postman. |
| **Dữ liệu kiểm thử** | - **Mật khẩu hiện tại:** `ParentPass123!`<br>- **Mật khẩu mới ngắn:** `ngan12345` (9 ký tự) |
| **Các bước thực hiện** | 1. Trên UI nhập `ngan12345` vào ô Mật khẩu mới → bấm submit.<br>2. Gọi trực tiếp `POST /auth/change-password` với `new_password: "ngan12345"`. |
| **Kết quả mong đợi** | - Trên UI: HTML5 `minLength={10}` chặn submit.<br>- Trên API: trả **`HTTP 422`** với thông báo `"Mật khẩu phải có ít nhất 10 ký tự"`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-PW-EDGE-04 — Đổi mật khẩu tự động đăng xuất các phiên thiết bị khác

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-PW-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Khi đổi mật khẩu trên trình duyệt A, mọi phiên đang mở trên trình duyệt/thiết bị B cùng tài khoản bị thu hồi |
| **Điều kiện tiên quyết** | - Đăng nhập cùng 1 tài khoản Phụ huynh trên **2 trình duyệt** (Chrome thường = A, Tab ẩn danh / Edge = B). |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `two.devices@example.com` / `ParentPass123!` → đổi sang `MatKhauMoi456!` |
| **Các bước thực hiện** | 1. Đăng nhập tài khoản ở cả trình duyệt A và trình duyệt B.<br>2. Trên trình duyệt A thực hiện đổi mật khẩu sang `MatKhauMoi456!`.<br>3. Quay sang trình duyệt B bấm **F5** hoặc gọi `GET /auth/me`. |
| **Kết quả mong đợi** | - Trình duyệt A vẫn giữ phiên hoạt động (`GET /auth/me` trả `200`).<br>- Trình duyệt B bị thu hồi phiên (`SessionModel.revoked = True`), `GET /auth/me` trả **`HTTP 401`** và văng về trang Đăng nhập. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-PW-EDGE-05 — Nút Đăng xuất trên `ChangePasswordPage`, Chống CSRF (`403`) & Chặn `child-view` (`403`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-PW-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Kiểm tra thoát ra được từ màn hình ép đổi mật khẩu, bảo vệ CSRF và chặn `child-view` gọi `/change-password` |
| **Điều kiện tiên quyết** | - Có phiên Phụ huynh trên `ChangePasswordPage` và 1 phiên `child-view`. |
| **Dữ liệu kiểm thử** | - **Header:** Bỏ trống `X-CSRF-Token` |
| **Các bước thực hiện** | 1. Trên `ChangePasswordPage`, bấm nút **Đăng xuất** (`onSignOut`).<br>2. Gọi `POST /auth/change-password` bằng cookie Phụ huynh nhưng **thiếu header `X-CSRF-Token`**.<br>3. Gọi `POST /auth/change-password` bằng cookie `child-view` (kèm CSRF của trẻ). |
| **Kết quả mong đợi** | - Bước 1: Đăng xuất sạch sẽ và quay về màn hình Đăng nhập.<br>- Bước 2: `csrf_protect` chặn với **`HTTP 403`**.<br>- Bước 3: Server chặn với **`HTTP 403`** (`"Không có quyền đổi mật khẩu"`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-PW-EDGE-06 — Tài khoản seed không bị ép đổi pass, Rate Limit (`429`) & Khóa tạm (`423`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-PW-EDGE-06` |
| **Tiêu đề / Tóm tắt** | Tài khoản tạo bởi `seed_demo_data` không bị ép đổi pass; tài khoản đang bị khóa hoặc spam `/change-password` bị chặn |
| **Điều kiện tiên quyết** | - Có `phuhuynh.demo@example.com` (`must_change_password=False`). |
| **Dữ liệu kiểm thử** | - **Seeded account:** `phuhuynh.demo@example.com` / `DemoPassword123!`<br>- **Spam:** Gửi `11` request `POST /auth/change-password` trong 1 phút |
| **Các bước thực hiện** | 1. Đăng nhập `phuhuynh.demo@example.com` / `DemoPassword123!` → kiểm tra `must_change_password` trong `/auth/me`.<br>2. Gửi liên tiếp `11` request `POST /auth/change-password` sai mật khẩu hiện tại trong `< 60s`. |
| **Kết quả mong đợi** | - Bước 1: `must_change_password` là `false`, vào thẳng Dashboard.<br>- Bước 2: Từ lần sai thứ 5 tài khoản bị khóa **`HTTP 423`**, và từ request thứ 11 trong phút bị `slowapi` chặn **`HTTP 429`**. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |
