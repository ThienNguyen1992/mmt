# Phân vùng 1 — Đăng nhập: Happy Cases & Demo Báo cáo Đồ án (`AUTH-LOGIN-01`..`08`)

> **Phân vùng:** **Bắt buộc chạy khi Demo / Quay clip Báo cáo Đồ án** · **Số lượng:** `8 / 10` test case tối đa  
> **Bộ test case cùng phân hệ Authentication:** [Đăng nhập — Edge Cases](./tc_login_02_edge_cases.md) · [Đổi mật khẩu lần đầu (Force Password Change)](./tc_change_password.md) · [Authenticator 2FA (Setup/Disable)](./tc_authenticator_2fa.md) · [Phiên, Đăng xuất & Mã Trẻ em](./tc_session_logout.md)  
> **URL giao diện:** `http://localhost:5173` · **API Backend:** `https://localhost:8443`

## Tài khoản kiểm thử mẫu (đã sẵn sàng trong DB)

| Vai trò | Email (User) | Mật khẩu (Password) | Ghi chú |
| --- | --- | --- | --- |
| Phụ huynh (mẫu) | `phuhuynh.demo@example.com` | `DemoPassword123!` | Tạo bởi `seed_demo_data.py` (`must_change_password=False`) |
| Quản trị viên (Admin) | `admin.demo@example.com` | `AdminDemo123!` | Mặc định trong `app/config.py` (hoặc theo `.env`) |
| Phụ huynh kiểm thử khóa | `lock.test@example.com` | `DemoPassword123!` | Hiện đang set sẵn **khóa 15p** để demo Admin mở khóa (`ADMIN-DEMO-04`); nếu test `AUTH-LOGIN-04` từ đầu cần mở khóa trước hoặc chờ hết 15p |
| Phụ huynh mới (Admin tạo) | `phuhuynh.moi@example.com` | `ParentPass123!` (tạm) | Bị ép đổi mật khẩu lần đầu (`must_change_password=True`), xem [tc_change_password.md](./tc_change_password.md) |
| Trẻ em (`child-view`) | *(Không dùng email)* | Mã 8 ký tự (hạn 10 phút) | Tạo bởi Phụ huynh qua nút **Mã Trẻ em** (`POST /auth/child-view-code`) |

---

### AUTH-LOGIN-01 — Đăng nhập Phụ huynh thành công (Happy Case)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-LOGIN-01` |
| **Tiêu đề / Tóm tắt** | Đăng nhập Phụ huynh thành công với email và mật khẩu hợp lệ (chưa bật 2FA) |
| **Điều kiện tiên quyết** | - Server (`:8443`) và Web (`:5173`) đang chạy.<br>- Tài khoản `phuhuynh.demo@example.com` chưa bật TOTP 2FA.<br>- Trình duyệt chưa có phiên đăng nhập cũ. |
| **Dữ liệu kiểm thử** | - **Chế độ:** Phụ huynh<br>- **Email:** `phuhuynh.demo@example.com`<br>- **Password:** `DemoPassword123!` |
| **Các bước thực hiện** | 1. Mở trình duyệt truy cập `http://localhost:5173`.<br>2. Chọn tab **Phụ huynh**.<br>3. Nhập **Email** `phuhuynh.demo@example.com` và **Password** `DemoPassword123!`.<br>4. Bấm nút **Đăng nhập**. |
| **Kết quả mong đợi** | - `POST /auth/login` trả `HTTP 200`, `role: "parent"`, `must_change_password: false`, kèm `csrf_token`.<br>- Trình duyệt lưu cookie phiên `HttpOnly` (`ogk_session`, hạn 12 giờ).<br>- Chuyển thẳng vào trang **Tổng quan** của Phụ huynh (không bị ép đổi mật khẩu). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-LOGIN-02 — Đăng nhập Quản trị viên (Admin) thành công (Happy Case)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-LOGIN-02` |
| **Tiêu đề / Tóm tắt** | Đăng nhập thành công vào giao diện Quản trị viên (`admin`) |
| **Điều kiện tiên quyết** | - Server (`:8443`) và Web (`:5173`) đang chạy.<br>- Có tài khoản Admin mặc định trong DB. |
| **Dữ liệu kiểm thử** | - **Chế độ:** Phụ huynh / Admin<br>- **Email:** `admin.demo@example.com`<br>- **Password:** `AdminDemo123!` |
| **Các bước thực hiện** | 1. Mở `http://localhost:5173`.<br>2. Nhập **Email** `admin.demo@example.com` và **Password** `AdminDemo123!`.<br>3. Bấm **Đăng nhập**. |
| **Kết quả mong đợi** | - `POST /auth/login` trả `HTTP 200`, `role: "admin"`, kèm `csrf_token`.<br>- Điều hướng thẳng vào **Trang Quản trị (`AdminPage`)**.<br>- Chỉ hiển thị quản lý tài khoản phụ huynh/hồ sơ trẻ, không truy cập được báo cáo hoạt động chi tiết của trẻ. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-LOGIN-03 — Đăng nhập thất bại khi sai mật khẩu (Demo cơ bản)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-LOGIN-03` |
| **Tiêu đề / Tóm tắt** | Từ chối đăng nhập và báo lỗi đúng chuẩn khi nhập sai mật khẩu |
| **Điều kiện tiên quyết** | - Tài khoản `phuhuynh.demo@example.com` đang hoạt động và chưa bị khóa tạm thời. |
| **Dữ liệu kiểm thử** | - **Email:** `phuhuynh.demo@example.com`<br>- **Password:** `WrongPassword999!` |
| **Các bước thực hiện** | 1. Mở `http://localhost:5173`.<br>2. Nhập **Email** `phuhuynh.demo@example.com` và **Password** `WrongPassword999!`.<br>3. Bấm **Đăng nhập**. |
| **Kết quả mong đợi** | - `POST /auth/login` trả `HTTP 401`.<br>- Hiển thị thông báo lỗi: `"Email hoặc mật khẩu không đúng"`.<br>- Không cấp cookie phiên; `failed_login_count` tăng lên `+1`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-LOGIN-04 — Khóa tạm 15 phút sau 5 lần đăng nhập sai (Demo Brute-Force)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-LOGIN-04` |
| **Tiêu đề / Tóm tắt** | Chống dò mật khẩu: tự động khóa tài khoản 15 phút sau 5 lần nhập sai liên tiếp |
| **Điều kiện tiên quyết** | - Tài khoản `lock.test@example.com` đang có `failed_login_count = 0`, `locked_until = None`. |
| **Dữ liệu kiểm thử** | - **Email:** `lock.test@example.com`<br>- **Password sai:** `WrongPass123!` (nhập 5 lần) |
| **Các bước thực hiện** | 1. Mở `http://localhost:5173`.<br>2. Nhập **Email** `lock.test@example.com` và **Password** `WrongPass123!`.<br>3. Bấm **Đăng nhập** đủ **5 lần** liên tiếp.<br>4. Thử bấm **Đăng nhập** lần thứ 6. |
| **Kết quả mong đợi** | - 5 lần đầu trả `HTTP 401` (`"Email hoặc mật khẩu không đúng"`).<br>- Sau lần sai thứ 5, DB ghi `locked_until = now + 15 phút`.<br>- Lần thứ 6 trả `HTTP 423` với thông báo: `"Tài khoản đang bị khóa tạm thời. Thử lại sau <X> phút."`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-LOGIN-05 — Admin mở khóa tài khoản bị khóa và đăng nhập lại thành công (Demo)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-LOGIN-05` |
| **Tiêu đề / Tóm tắt** | Admin mở khóa tài khoản đang bị khóa brute-force để phụ huynh đăng nhập lại bình thường |
| **Điều kiện tiên quyết** | - Vừa chạy `AUTH-LOGIN-04`: `lock.test@example.com` đang bị khóa (`locked_until > now`). |
| **Dữ liệu kiểm thử** | - **Tài khoản Admin:** `admin.demo@example.com` / `AdminDemo123!`<br>- **Tài khoản cần mở khóa:** `lock.test@example.com` / `DemoPassword123!` |
| **Các bước thực hiện** | 1. Đăng nhập bằng tài khoản **Admin** (`admin.demo@example.com` / `AdminDemo123!`).<br>2. Tại danh sách phụ huynh trong `AdminPage`, tìm dòng `lock.test@example.com` đang hiện trạng thái **Đang khóa** → bấm nút **Mở khóa** (`POST /admin/parents/{id}/unlock`).<br>3. Đăng xuất Admin, đăng nhập lại bằng `lock.test@example.com` / `DemoPassword123!`. |
| **Kết quả mong đợi** | - `POST /admin/parents/{id}/unlock` trả `HTTP 200` (`locked: false`), reset `failed_login_count = 0`, `locked_until = None` và ghi `AuditLog` (`action="admin_unlock_parent"`).<br>- Tài khoản `lock.test@example.com` đăng nhập lại thành công (`HTTP 200`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-LOGIN-06 — Đăng nhập Phụ huynh bật TOTP 2FA thành công bằng OTP 6 số (Demo)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-LOGIN-06` |
| **Tiêu đề / Tóm tắt** | Đăng nhập 2 bước thành công bằng mã OTP 6 số từ app Authenticator |
| **Điều kiện tiên quyết** | - Tài khoản `phuhuynh.demo@example.com` đã kích hoạt **TOTP 2FA** (quét QR vào Google/Microsoft Authenticator/Authy).<br>- Đã đăng xuất khỏi phiên cũ. |
| **Dữ liệu kiểm thử** | - **Bước 1:** Email `phuhuynh.demo@example.com` / Password `DemoPassword123!`<br>- **Bước 2:** Mã OTP 6 số hiện tại trên app Authenticator (ví dụ: `482910`) |
| **Các bước thực hiện** | 1. Mở `http://localhost:5173`, nhập Email và Password ở Bước 1 → bấm **Đăng nhập**.<br>2. Giao diện chuyển sang màn hình nhập mã xác thực 2FA.<br>3. Mở app Authenticator, nhập mã OTP 6 số còn hiệu lực → bấm **Xác nhận**. |
| **Kết quả mong đợi** | - Bước 1 (`POST /auth/login`) trả `HTTP 200` với `requires_totp: true` + `challenge_token` (chưa cấp cookie phiên).<br>- Bước 2 (`POST /auth/login/totp`) trả `HTTP 200`, `role: "parent"`, cấp cookie phiên + `csrf_token` và chuyển vào **Tổng quan**. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-LOGIN-07 — Đăng nhập TOTP 2FA bằng mã khôi phục dự phòng (Demo)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-LOGIN-07` |
| **Tiêu đề / Tóm tắt** | Đăng nhập bằng 1 trong 8 mã khôi phục dự phòng khi không có điện thoại và mã bị hủy sau 1 lần dùng |
| **Điều kiện tiên quyết** | - Tài khoản `phuhuynh.demo@example.com` đã bật TOTP 2FA và có lưu danh sách 8 mã khôi phục dự phòng. |
| **Dữ liệu kiểm thử** | - **Bước 1:** Email `phuhuynh.demo@example.com` / Password `DemoPassword123!`<br>- **Bước 2:** 1 mã khôi phục chưa sử dụng (ví dụ: `ABCD-EFGH`) |
| **Các bước thực hiện** | 1. Đăng nhập Bước 1 với Email và Password đúng.<br>2. Ở Bước 2 nhập mã khôi phục dự phòng thay cho OTP 6 số → bấm **Xác nhận**.<br>3. Đăng xuất, lặp lại Bước 1 và nhập lại **chính mã khôi phục đó**. |
| **Kết quả mong đợi** | - Lần 1: `POST /auth/login/totp` trả `HTTP 200`, đăng nhập thành công và xóa mã vừa dùng khỏi DB.<br>- Lần 2 (dùng lại mã cũ): trả `HTTP 401` (`"Mã OTP 2FA không đúng"`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-LOGIN-08 — Đăng nhập Chế độ Trẻ em (`child-view`) bằng mã 8 ký tự (Happy Case)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-LOGIN-08` |
| **Tiêu đề / Tóm tắt** | Trẻ em đăng nhập phiên chỉ đọc (`child-view`) bằng mã 8 ký tự do Phụ huynh cấp |
| **Điều kiện tiên quyết** | - Phụ huynh đã đăng nhập `phuhuynh.demo@example.com` / `DemoPassword123!`.<br>- Trên thẻ của bé đã bấm **Mã Trẻ em** tạo mã 8 ký tự còn hiệu lực (hạn 10 phút). |
| **Dữ liệu kiểm thử** | - **Chế độ:** Trẻ em<br>- **Mã đăng nhập:** Mã 8 ký tự vừa tạo (ví dụ: `K7M9P2XQ`) |
| **Các bước thực hiện** | 1. Mở trình duyệt ẩn danh (hoặc sau khi đăng xuất) vào `http://localhost:5173`.<br>2. Chuyển sang tab **Trẻ em**.<br>3. Nhập mã 8 ký tự vừa cấp → bấm **Đăng nhập**. |
| **Kết quả mong đợi** | - `POST /auth/child-login` trả `HTTP 200`, `role: "child-view"`, gắn đúng `child_id` và ghi `AuditLog` (`enable_child_view`).<br>- Chỉ xem được dữ liệu của chính trẻ đó (báo cáo hôm nay, nhiệm vụ thưởng giờ, nhật ký audit), không sửa được luật. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
