# Phân vùng 2 — Đăng nhập: Case Chi tiết & Edge Cases (`AUTH-EDGE-01`..`08`)

> **Phân vùng:** **Chi tiết / Biên sâu — Có thể Skip khi demo nhanh; chạy đối chiếu khi Thầy hỏi kỹ** · **Số lượng:** `8 / 10` test case tối đa  
> **Xem Phân vùng 1 (Happy Cases & Demo Báo cáo):** [tc_login_01.md](./tc_login_01.md)  
> **URL giao diện:** `http://localhost:5173` · **API Backend:** `https://localhost:8443`

## Tài khoản kiểm thử tham chiếu

| Vai trò | Email (User) | Mật khẩu (Password) | Ghi chú |
| --- | --- | --- | --- |
| Phụ huynh (mẫu) | `phuhuynh.demo@example.com` | `DemoPassword123!` | Tài khoản chính |
| Phụ huynh kiểm thử khóa | `lock.test@example.com` | `DemoPassword123!` | Tài khoản thử sai mật khẩu / khóa 15p |

---

### AUTH-EDGE-01 — Email không tồn tại (Chống dò tài khoản / User Enumeration)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Từ chối đăng nhập khi email chưa đăng ký nhưng trả thông báo giống hệt lỗi sai mật khẩu |
| **Điều kiện tiên quyết** | - Server (`:8443`) và Web (`:5173`) đang chạy.<br>- Email `khongtontai@example.com` không tồn tại trong DB. |
| **Dữ liệu kiểm thử** | - **Email:** `khongtontai@example.com`<br>- **Password:** `DemoPassword123!` |
| **Các bước thực hiện** | 1. Mở `http://localhost:5173`.<br>2. Nhập **Email** `khongtontai@example.com` và **Password** `DemoPassword123!`.<br>3. Bấm **Đăng nhập**. |
| **Kết quả mong đợi** | - `POST /auth/login` trả `HTTP 401`.<br>- Thông báo lỗi hiển thị y hệt `AUTH-LOGIN-03`: `"Email hoặc mật khẩu không đúng"` (không báo `"Email không tồn tại"` để tránh lộ danh sách user).<br>- Không cấp cookie phiên. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-EDGE-02 — Reset bộ đếm sai (`failed_login_count`) khi đăng nhập đúng trước ngưỡng khóa

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Đảm bảo bộ đếm lỗi được đặt lại về `0` nếu đăng nhập đúng ở lần tiếp theo (dưới 5 lần sai) |
| **Điều kiện tiên quyết** | - Tài khoản `lock.test@example.com` có `failed_login_count = 0`, chưa bị khóa. |
| **Dữ liệu kiểm thử** | - **Email:** `lock.test@example.com`<br>- **Password sai:** `WrongPass123!` (nhập 3 lần)<br>- **Password đúng:** `DemoPassword123!` |
| **Các bước thực hiện** | 1. Nhập `lock.test@example.com` với mật khẩu sai `WrongPass123!` **3 lần** (`failed_login_count = 3`).<br>2. Nhập lại mật khẩu đúng `DemoPassword123!` → bấm **Đăng nhập**.<br>3. Đăng xuất rồi nhập sai tiếp **3 lần** nữa (`WrongPass123!`). |
| **Kết quả mong đợi** | - Bước 2 đăng nhập thành công (`HTTP 200`), DB reset `failed_login_count = 0` và `locked_until = None`.<br>- Bước 3 chỉ tính lại từ `1 → 3`, **không bị khóa** (vì chưa đủ 5 lần sai liên tiếp mới). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-EDGE-03 — Đang bị khóa tạm 15 phút vẫn bị chặn kể cả khi nhập đúng mật khẩu

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Xác minh tài khoản đang trong thời hạn khóa `locked_until > now` không thể vượt qua bằng mật khẩu đúng |
| **Điều kiện tiên quyết** | - Vừa chạy `AUTH-LOGIN-04`: `lock.test@example.com` đang bị khóa 15 phút và chưa được Admin mở khóa. |
| **Dữ liệu kiểm thử** | - **Email:** `lock.test@example.com`<br>- **Password đúng:** `DemoPassword123!` |
| **Các bước thực hiện** | 1. Mở `http://localhost:5173`.<br>2. Nhập `lock.test@example.com` và **Password đúng** `DemoPassword123!`.<br>3. Bấm **Đăng nhập**. |
| **Kết quả mong đợi** | - `POST /auth/login` vẫn trả `HTTP 423` (kiểm tra khóa diễn ra trước khi xác minh mật khẩu).<br>- Thông báo: `"Tài khoản đang bị khóa tạm thời. Thử lại sau <X> phút."`.<br>- Không tạo cookie phiên. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-EDGE-04 — Đăng nhập TOTP 2FA thất bại khi nhập sai mã OTP 6 số

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Từ chối cấp phiên khi sai mã OTP ở bước 2 và vẫn tính vào bộ đếm khóa brute-force |
| **Điều kiện tiên quyết** | - Tài khoản `phuhuynh.demo@example.com` đã bật TOTP 2FA.<br>- Đã qua Bước 1 (`POST /auth/login` trả `requires_totp: true`). |
| **Dữ liệu kiểm thử** | - **Bước 1:** Email `phuhuynh.demo@example.com` / Password `DemoPassword123!`<br>- **Mã OTP sai:** `000000` |
| **Các bước thực hiện** | 1. Hoàn tất Bước 1 để vào màn hình nhập mã 2FA.<br>2. Nhập OTP sai `000000` → bấm **Xác nhận**. |
| **Kết quả mong đợi** | - `POST /auth/login/totp` trả `HTTP 401` (`"Mã OTP 2FA không đúng"`).<br>- Không cấp cookie phiên; `failed_login_count` tăng `+1` (nếu sai OTP 5 lần liên tiếp cũng khóa 15 phút). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-EDGE-05 — Hết hạn `challenge_token` 2FA (> 5 phút) & Nút "Quay lại đăng nhập"

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Kiểm tra token thử thách 2FA hết hạn sau 5 phút và thao tác hủy quay về form đăng nhập chính |
| **Điều kiện tiên quyết** | - Tài khoản `phuhuynh.demo@example.com` đã bật TOTP 2FA. |
| **Dữ liệu kiểm thử** | - **Email:** `phuhuynh.demo@example.com` / **Password:** `DemoPassword123!`<br>- **Thời gian chờ:** > 5 phút (hoặc token giả) |
| **Các bước thực hiện** | 1. Đăng nhập Bước 1 để vào màn hình nhập OTP.<br>2. *(Kiểm tra nút UI)* Bấm nút **Quay lại đăng nhập** (`totpBackLogin`).<br>3. Đăng nhập Bước 1 lại, giữ nguyên màn hình OTP quá **5 phút**, sau đó mới nhập OTP đúng và bấm **Xác nhận**. |
| **Kết quả mong đợi** | - Bước 2: UI xóa `totpChallenge`, `otpCode`, `error` và quay lại form nhập Email/Password bình thường.<br>- Bước 3: `POST /auth/login/totp` trả `HTTP 401` với lỗi `"Phiên xác thực 2FA đã hết hạn, vui lòng đăng nhập lại"`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-EDGE-06 — Validation đầu vào (Email sai định dạng / Bỏ trống trường bắt buộc)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-EDGE-06` |
| **Tiêu đề / Tóm tắt** | Chặn dữ liệu không hợp lệ ở cả trình duyệt lẫn Pydantic Schema (`LoginRequest`) |
| **Điều kiện tiên quyết** | - Server (`:8443`) và Web (`:5173`) đang chạy. |
| **Dữ liệu kiểm thử** | - **UI:** Email `abc-khong-hop-le`, Password rỗng `""`<br>- **API trực tiếp:** `{"email": "not-an-email", "password": "123"}` |
| **Các bước thực hiện** | 1. Trên UI `http://localhost:5173`, nhập `abc-khong-hop-le` vào ô Email (hoặc để trống Password) → bấm **Đăng nhập**.<br>2. Gọi trực tiếp `POST /auth/login` bằng curl/Postman với payload `{"email": "not-an-email", "password": "123"}`. |
| **Kết quả mong đợi** | - Trên UI: HTML5 `type="email"` + `required` chặn submit ngay tại trình duyệt và nhắc nhập đúng định dạng.<br>- Trên API: FastAPI/Pydantic (`EmailStr`) từ chối với `HTTP 422 Unprocessable Entity`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-EDGE-07 — Mã `child-view` sai, đã dùng lại hoặc hết hạn 10 phút

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-EDGE-07` |
| **Tiêu đề / Tóm tắt** | Từ chối đăng nhập Chế độ Trẻ em khi mã không tồn tại, đã dùng hoặc quá hạn 10 phút |
| **Điều kiện tiên quyết** | - Có 1 mã 8 ký tự vừa sử dụng ở `AUTH-LOGIN-08` (đã `used = True`) hoặc tạo quá 10 phút. |
| **Dữ liệu kiểm thử** | - **Mã sai:** `ZZZZ9999`<br>- **Mã đã dùng lại:** Mã vừa dùng ở `AUTH-LOGIN-08` (ví dụ `K7M9P2XQ`)<br>- **Mã rỗng:** `""` |
| **Các bước thực hiện** | 1. Mở `http://localhost:5173` → chọn tab **Trẻ em**.<br>2. Thử nhập mã sai `ZZZZ9999` → bấm **Đăng nhập**.<br>3. Đăng xuất hoặc mở tab ẩn danh khác, nhập lại mã `K7M9P2XQ` đã dùng ở `AUTH-LOGIN-08` → bấm **Đăng nhập**. |
| **Kết quả mong đợi** | - Cả hai trường hợp `POST /auth/child-login` trả `HTTP 401`.<br>- Hiển thị lỗi: `"Mã chế độ trẻ em không hợp lệ hoặc đã hết hạn"` (riêng chuỗi rỗng API trả `"Mã đăng nhập không hợp lệ"`).<br>- Không cấp session `child-view`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-EDGE-08 — Rate Limit IP chống spam request đăng nhập (`HTTP 429`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-EDGE-08` |
| **Tiêu đề / Tóm tắt** | Kiểm tra giới hạn tần suất `10 request/phút` theo IP trên các endpoint đăng nhập (`slowapi`) |
| **Điều kiện tiên quyết** | - Server đang chạy; IP kiểm thử chưa gửi request đăng nhập nào trong phút hiện tại.<br>- Khuyến nghị test bằng Postman/script trên email không tồn tại để tránh khóa tài khoản thật. |
| **Dữ liệu kiểm thử** | - **Endpoint:** `POST https://localhost:8443/auth/login`<br>- **Payload:** `{"email": "spam.check@example.com", "password": "TestPassword123!"}`<br>- **Tần suất:** Gửi liên tiếp `11` request trong vòng `< 60 giây` |
| **Các bước thực hiện** | 1. Dùng Postman Runner hoặc PowerShell/Python gửi liên tiếp `11` request `POST /auth/login` trong 1 phút.<br>2. Quan sát HTTP status từ request thứ 1 đến thứ 11. |
| **Kết quả mong đợi** | - 10 request đầu trả `HTTP 401`.<br>- Từ request thứ **11** trở đi trong cùng phút, `slowapi.Limiter` chặn ngay và trả `HTTP 429 Too Many Requests` (`Rate limit exceeded: 10 per 1 minute`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |
