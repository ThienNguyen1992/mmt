# Phân vùng 2 — Admin: Case Chi tiết & Edge Cases (`ADMIN-EDGE-01`..`09`)

> **Phân vùng:** **Chi tiết / Biên sâu — Có thể Skip khi demo nhanh; chạy đối chiếu khi Thầy hỏi kỹ** · **Số lượng:** `9 / 10` test case tối đa  
> **Xem Phân vùng 1 (Happy Cases & Demo Báo cáo):** [tc_admin_01.md](./tc_admin_01.md)  
> **URL giao diện:** `http://localhost:5173` · **API Backend:** `https://localhost:8443`

## Tài khoản kiểm thử tham chiếu

| Vai trò | Email (User) | Mật khẩu (Password) | Ghi chú |
| --- | --- | --- | --- |
| Quản trị viên (Admin) | `admin.demo@example.com` | `AdminDemo123!` | Dùng cho các case test Admin |
| Phụ huynh (mẫu) | `phuhuynh.demo@example.com` | `DemoPassword123!` | Dùng test trùng email & phân quyền ngược (`403`) |

---

### ADMIN-EDGE-01 — Tạo phụ huynh thất bại khi Email đã tồn tại (`HTTP 409`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Từ chối tạo tài khoản phụ huynh mới nếu trùng email đã đăng ký |
| **Điều kiện tiên quyết** | - Đang đăng nhập Admin (`admin.demo@example.com` / `AdminDemo123!`).<br>- Tài khoản `phuhuynh.demo@example.com` đã có sẵn trong DB. |
| **Dữ liệu kiểm thử** | - **Email trùng:** `phuhuynh.demo@example.com`<br>- **Password:** `NewStrongPass123!` |
| **Các bước thực hiện** | 1. Trên `AdminPage`, tại form **Tạo tài khoản Phụ huynh**, nhập Email `phuhuynh.demo@example.com` và Mật khẩu `NewStrongPass123!`.<br>2. Bấm **Tạo Phụ huynh**. |
| **Kết quả mong đợi** | - `POST /admin/parents` trả **`HTTP 409 Conflict`**.<br>- Hiện toast lỗi `"Email đã được đăng ký"`.<br>- Không tạo bản ghi trùng và không ghi đè mật khẩu của tài khoản cũ. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### ADMIN-EDGE-02 — Validation khi tạo phụ huynh có mật khẩu < 10 ký tự hoặc Email sai định dạng

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Ràng buộc độ dài mật khẩu tối thiểu 10 ký tự (`RegisterRequest`) và định dạng email |
| **Điều kiện tiên quyết** | - Đang đăng nhập Admin (`admin.demo@example.com` / `AdminDemo123!`). |
| **Dữ liệu kiểm thử** | - **UI / API Password ngắn:** Email `short.pw@example.com`, Password `123456789` (9 ký tự)<br>- **API Email lỗi:** `{"email": "khong-hop-le", "password": "ValidPassword123!"}` |
| **Các bước thực hiện** | 1. Trên `AdminPage`, nhập Email `short.pw@example.com` và Mật khẩu `123456789` (9 ký tự) → bấm **Tạo Phụ huynh**.<br>2. Gọi trực tiếp `POST /admin/parents` qua Postman với mật khẩu `123456789` (kèm cookie + `X-CSRF-Token`). |
| **Kết quả mong đợi** | - Trên UI: thuộc tính HTML5 `minLength={10}` chặn submit và nhắc nhập từ 10 ký tự trở lên.<br>- Trên API: trả **`HTTP 422`** với thông báo `"Mật khẩu phải có ít nhất 10 ký tự"` (hoặc lỗi `EmailStr` nếu sai email). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### ADMIN-EDGE-03 — Tạo hồ sơ trẻ thất bại khi trùng tên trẻ trong cùng một Phụ huynh (`HTTP 409`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Chặn tạo 2 hồ sơ trẻ trùng tên trong cùng một gia đình dù tên trẻ lưu dạng mã hóa AES-GCM |
| **Điều kiện tiên quyết** | - Đang đăng nhập Admin (`admin.demo@example.com` / `AdminDemo123!`).<br>- Phụ huynh `phuhuynh.demo@example.com` đã có hồ sơ trẻ tên `Bé An`. |
| **Dữ liệu kiểm thử** | - **Phụ huynh đích:** `phuhuynh.demo@example.com`<br>- **Tên trẻ trùng:** `Bé An` (hoặc `  bé an  `)<br>- **Nhóm tuổi:** `6-11` |
| **Các bước thực hiện** | 1. Trên `AdminPage`, ở khung **Tạo hồ sơ Trẻ**, chọn phụ huynh `phuhuynh.demo@example.com`.<br>2. Nhập tên trẻ `Bé An` → bấm **Tạo hồ sơ Trẻ**. |
| **Kết quả mong đợi** | - Hàm `has_duplicate_child_name` giải mã kiểm tra phát hiện trùng.<br>- `POST /admin/children` trả **`HTTP 409 Conflict`** với lỗi `"Hồ sơ trẻ với tên này đã tồn tại"`.<br>- Không tạo hồ sơ trẻ trùng trong bảng `children`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### ADMIN-EDGE-04 — Tên trẻ toàn khoảng trắng (`422`) & chuẩn hóa `age_group` ngoài danh sách

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Kiểm tra xử lý tên trẻ chỉ gồm khoảng trắng và giá trị `age_group` không hợp lệ |
| **Điều kiện tiên quyết** | - Đang đăng nhập Admin (`admin.demo@example.com` / `AdminDemo123!`). |
| **Dữ liệu kiểm thử** | - **Case A (Tên rỗng/space):** `{"parent_id": "<id_parent>", "name": "   ", "age_group": "6-11"}`<br>- **Case B (`age_group` lạ):** `{"parent_id": "<id_parent>", "name": "Bé Tí", "age_group": "99-100"}` |
| **Các bước thực hiện** | 1. Trên UI nhập `"   "` vào ô Tên trẻ → bấm **Tạo hồ sơ Trẻ** (hoặc gửi trực tiếp qua Postman Case A).<br>2. Gửi API `POST /admin/children` cho Case B qua Postman (kèm cookie + `X-CSRF-Token`). |
| **Kết quả mong đợi** | - **Case A:** `POST /admin/children` trả **`HTTP 422`** (`"Tên trẻ không được rỗng"`).<br>- **Case B:** API tự chuẩn hóa `age_group` lạ về mặc định **`"6-11"`** và trả `HTTP 201`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### ADMIN-EDGE-05 — Thao tác lên `parent_id` không tồn tại hoặc trỏ tới tài khoản Admin (`HTTP 404`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Chặn tạo trẻ hoặc mở khóa nếu `parent_id` sai hoặc là ID của tài khoản `admin` |
| **Điều kiện tiên quyết** | - Đang đăng nhập Admin (`admin.demo@example.com` / `AdminDemo123!`). |
| **Dữ liệu kiểm thử** | - **`parent_id` không tồn tại:** `non-existent-parent-id`<br>- **`parent_id` là Admin:** ID của `admin.demo@example.com` |
| **Các bước thực hiện** | 1. Gọi `POST /admin/parents/non-existent-parent-id/unlock` kèm `X-CSRF-Token`.<br>2. Gọi `POST /admin/children` với `parent_id = "<admin_id>"` (hoặc `non-existent-parent-id`). |
| **Kết quả mong đợi** | - Cả hai request đều trả **`HTTP 404 Not Found`** với lỗi `"Không tìm thấy tài khoản phụ huynh"`.<br>- Không ảnh hưởng tới bất kỳ bản ghi `Parent` hoặc `Child` nào. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### ADMIN-EDGE-06 — Phân quyền ngược: Phụ huynh hoặc `child-view` gọi API `/admin/*` (`HTTP 403`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-EDGE-06` |
| **Tiêu đề / Tóm tắt** | Tài khoản Phụ huynh và phiên Trẻ em không được phép truy cập bất kỳ API quản trị `/admin/*` nào |
| **Điều kiện tiên quyết** | - Đăng nhập bằng Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`) hoặc phiên `child-view`. |
| **Dữ liệu kiểm thử** | - **Tài khoản thường:** `phuhuynh.demo@example.com` / `DemoPassword123!`<br>- **Endpoint thử:** `GET /admin/parents`, `POST /admin/parents`, `POST /admin/children` |
| **Các bước thực hiện** | 1. Đăng nhập với `phuhuynh.demo@example.com` / `DemoPassword123!`.<br>2. Dùng Postman/DevTools kèm cookie phiên Phụ huynh (và `X-CSRF-Token` nếu là `POST`) gọi `GET https://localhost:8443/admin/parents` và `POST https://localhost:8443/admin/parents`. |
| **Kết quả mong đợi** | - Dependency `get_current_admin` chặn ngay với **`HTTP 403 Forbidden`**. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### ADMIN-EDGE-07 — Chống CSRF trên các API ghi của Admin (`HTTP 403`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-EDGE-07` |
| **Tiêu đề / Tóm tắt** | Từ chối các thao tác `POST /admin/parents`, `/admin/children`, `/admin/parents/{id}/unlock` khi thiếu/sai `X-CSRF-Token` |
| **Điều kiện tiên quyết** | - Đang có cookie phiên `ogk_session` hợp lệ của Admin (`admin.demo@example.com` / `AdminDemo123!`). |
| **Dữ liệu kiểm thử** | - **Endpoint:** `POST /admin/parents`<br>- **Header `X-CSRF-Token`:** Bỏ trống hoặc truyền `"invalid-csrf-token"` |
| **Các bước thực hiện** | 1. Gọi `POST https://localhost:8443/admin/parents` với cookie phiên Admin hợp lệ nhưng **không gửi header `X-CSRF-Token`**. |
| **Kết quả mong đợi** | - `csrf_protect` chặn request ngay lập tức và trả **`HTTP 403 Forbidden`**. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### ADMIN-EDGE-08 — Phân trang danh sách Phụ huynh khi có trên 10 tài khoản

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-EDGE-08` |
| **Tiêu đề / Tóm tắt** | Kiểm tra phân trang (`page`, `page_size=10`) hiển thị đúng tổng số và nút Trước/Sau trên `AdminPage` |
| **Điều kiện tiên quyết** | - Đang đăng nhập Admin (`admin.demo@example.com` / `AdminDemo123!`).<br>- DB có tổng cộng **>= 11** tài khoản `role="parent"`. |
| **Dữ liệu kiểm thử** | - **Tham số:** `page=1&page_size=10` và `page=2&page_size=10` |
| **Các bước thực hiện** | 1. Mở `AdminPage`, quan sát cuối bảng danh sách phụ huynh.<br>2. Bấm nút **Trang sau** (`pagerNext`) để chuyển sang trang `2`, rồi bấm **Trang trước** (`pagerPrev`). |
| **Kết quả mong đợi** | - Khi `total > 10` (`pages >= 2`), thanh phân trang hiển thị `Trang 1 / 2` cùng nút Trước/Sau.<br>- Trang 1 hiển thị tối đa `10` dòng, trang 2 hiển thị các dòng còn lại; thẻ **Tổng số (`total`)** ở góc phải vẫn khớp toàn bộ DB. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### ADMIN-EDGE-09 — Mở khóa lại tài khoản không bị khóa (Idempotent) & UI khi chưa có Phụ huynh

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-EDGE-09` |
| **Tiêu đề / Tóm tắt** | Gọi API mở khóa lên tài khoản đang hoạt động vẫn an toàn (idempotent) và form Tạo trẻ tự khóa nút khi danh sách phụ huynh rỗng |
| **Điều kiện tiên quyết** | - Đang đăng nhập Admin (`admin.demo@example.com` / `AdminDemo123!`). |
| **Dữ liệu kiểm thử** | - **Case A:** ID của `phuhuynh.demo@example.com` (đang ở trạng thái `locked = False`)<br>- **Case B:** DB tạm thời có `0` tài khoản `role="parent"` |
| **Các bước thực hiện** | 1. *(Case A)* Gọi `POST /admin/parents/{id}/unlock` lên `phuhuynh.demo@example.com` kèm `X-CSRF-Token`.<br>2. *(Case B)* Trên `AdminPage` khi danh sách `parents` trống, kiểm tra ô chọn phụ huynh và nút **Tạo hồ sơ Trẻ**. |
| **Kết quả mong đợi** | - **Case A:** API vẫn trả **`HTTP 200`** (`{"id": "...", "locked": false}`), đặt lại `failed_login_count = 0` và ghi `AuditLog` (`admin_unlock_parent`).<br>- **Case B:** Dropdown hiện `"Chưa có phụ huynh nào"` và nút **Tạo hồ sơ Trẻ** bị `disabled` (không cho submit lỗi). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |
