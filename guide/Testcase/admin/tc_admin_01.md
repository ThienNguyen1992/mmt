# Phân vùng 1 — Admin: Happy Cases & Demo Báo cáo Đồ án (`ADMIN-DEMO-01`..`07`)

> **Phân vùng:** **Bắt buộc chạy khi Demo / Quay clip Báo cáo Đồ án** · **Số lượng:** `7 / 10` test case tối đa  
> **Xem tiếp Phân vùng 2 (Edge Cases — Có thể Skip):** [tc_admin_02_edge_cases.md](./tc_admin_02_edge_cases.md)  
> **Liên quan (Authentication):** [Đổi mật khẩu lần đầu](./../authentication/tc_change_password.md)  
> **URL giao diện:** `http://localhost:5173` · **API Backend:** `https://localhost:8443`

## Tài khoản kiểm thử mẫu

| Vai trò | Email (User) | Mật khẩu (Password) | Ghi chú |
| --- | --- | --- | --- |
| Quản trị viên (Admin) | `admin.demo@example.com` | `AdminDemo123!` | Tài khoản chính thực hiện các thao tác quản trị |
| Phụ huynh (mẫu) | `phuhuynh.demo@example.com` | `DemoPassword123!` | Dùng để đối chiếu Audit Log & kiểm thử phân quyền |
| Phụ huynh kiểm thử khóa | `lock.test@example.com` | `DemoPassword123!` | Đã seed sẵn trạng thái **Đang khóa 15p** trong DB để demo trực tiếp `ADMIN-DEMO-04` |
| Phụ huynh tạo mới (mẫu) | `phuhuynh.moi@example.com` | `ParentPass123!` (tạm) | Tạo trong `ADMIN-DEMO-02` (`must_change_password=True`, bắt buộc đổi sang `MatKhauMoi456!` ở lần đăng nhập đầu) |

---

### ADMIN-DEMO-01 — Xem danh sách phụ huynh & thống kê tổng quan (Happy Case)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-DEMO-01` |
| **Tiêu đề / Tóm tắt** | Đăng nhập Admin, xem thẻ thống kê và bảng danh sách phụ huynh kèm trạng thái/hồ sơ trẻ |
| **Điều kiện tiên quyết** | - Server (`:8443`) và Web (`:5173`) đang chạy.<br>- Đã đăng nhập với tài khoản Admin (`admin.demo@example.com` / `AdminDemo123!`). |
| **Dữ liệu kiểm thử** | - **Email:** `admin.demo@example.com`<br>- **Password:** `AdminDemo123!` |
| **Các bước thực hiện** | 1. Đăng nhập vào `http://localhost:5173` bằng tài khoản Admin.<br>2. Quan sát màn hình **Trang Quản trị (`AdminPage`)** vừa tải xong. |
| **Kết quả mong đợi** | - `GET /admin/parents?page=1&page_size=10` trả `HTTP 200`.<br>- Hiển thị 3 thẻ thống kê (Số phụ huynh, Tổng hồ sơ trẻ, Tài khoản đang khóa).<br>- Bảng danh sách hiển thị đầy đủ email phụ huynh (như `phuhuynh.demo@example.com`), ngày tạo, trạng thái (`Hoạt động` / `Đang khóa`) và danh sách trẻ kèm số thiết bị mà **không lộ** lịch sử web/app hay policy của trẻ. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### ADMIN-DEMO-02 — Admin tạo tài khoản Phụ huynh mới thành công (Happy Case)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-DEMO-02` |
| **Tiêu đề / Tóm tắt** | Tạo tài khoản phụ huynh mới với mật khẩu tạm (`must_change_password=true`) và kiểm tra hiện trạng thái chờ đổi mật khẩu |
| **Điều kiện tiên quyết** | - Đang đăng nhập trang Quản trị (`admin.demo@example.com` / `AdminDemo123!`).<br>- Email `phuhuynh.moi@example.com` chưa từng tồn tại trong DB. |
| **Dữ liệu kiểm thử** | - **Tài khoản Admin thao tác:** `admin.demo@example.com` / `AdminDemo123!`<br>- **Email phụ huynh mới:** `phuhuynh.moi@example.com`<br>- **Mật khẩu tạm khởi tạo:** `ParentPass123!` (13 ký tự, ≥ 10)<br>- **Mật khẩu mới khi đăng nhập lần đầu:** `MatKhauMoi456!` |
| **Các bước thực hiện** | 1. Tại thẻ **Tạo tài khoản Phụ huynh** trên `AdminPage`, nhập Email `phuhuynh.moi@example.com` và Mật khẩu `ParentPass123!`.<br>2. Bấm nút **Tạo Phụ huynh**.<br>3. Quan sát cột **Trạng thái** của dòng vừa tạo trên bảng Admin.<br>4. *(Kiểm tra đăng nhập lần đầu)* Đăng xuất Admin, đăng nhập bằng `phuhuynh.moi@example.com` / `ParentPass123!`. |
| **Kết quả mong đợi** | - `POST /admin/parents` trả `HTTP 201` (`role: "parent"`), DB tự gán **`must_change_password = True`**.<br>- Bảng danh sách hiện dòng `phuhuynh.moi@example.com` kèm badge màu vàng **`Chờ đổi mật khẩu`** (`must_change_password: true`), ô chọn ở khung **Tạo hồ sơ trẻ** tự chọn luôn phụ huynh mới này.<br>- Bước 4 đăng nhập được nhưng UI tự chuyển sang màn hình **`Đặt mật khẩu mới`** ép đổi sang `MatKhauMoi456!` trước khi vào Dashboard (xem chi tiết tại `AUTH-PW-DEMO-01`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### ADMIN-DEMO-03 — Admin tạo hồ sơ Trẻ cho tài khoản Phụ huynh thành công (Happy Case)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-DEMO-03` |
| **Tiêu đề / Tóm tắt** | Gắn một hồ sơ trẻ mới (nhóm tuổi `6-11` hoặc `12-15`) vào tài khoản phụ huynh đã chọn |
| **Điều kiện tiên quyết** | - Đang đăng nhập Admin (`admin.demo@example.com` / `AdminDemo123!`).<br>- Đã có tài khoản phụ huynh `phuhuynh.moi@example.com` (từ `ADMIN-DEMO-02`). |
| **Dữ liệu kiểm thử** | - **Phụ huynh đích:** `phuhuynh.moi@example.com`<br>- **Tên trẻ:** `Bé Bông`<br>- **Nhóm tuổi:** `6-11` |
| **Các bước thực hiện** | 1. Tại thẻ **Tạo hồ sơ Trẻ** trên `AdminPage`, chọn phụ huynh `phuhuynh.moi@example.com`.<br>2. Nhập tên trẻ `Bé Bông`, chọn nhóm tuổi `6-11`.<br>3. Bấm nút **Tạo hồ sơ Trẻ**. |
| **Kết quả mong đợi** | - `POST /admin/children` trả `HTTP 201` (`name: "Bé Bông"`, `age_group: "6-11"`).<br>- Tên trẻ được mã hóa AES-256-GCM khi lưu trong bảng `children`.<br>- Hiện toast xác nhận; cột **Hồ sơ trẻ** tại dòng `phuhuynh.moi@example.com` hiện pill `Bé Bông · 6-11 · 0 thiết bị`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### ADMIN-DEMO-04 — Admin mở khóa tài khoản Phụ huynh bị khóa brute-force (Demo)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-DEMO-04` |
| **Tiêu đề / Tóm tắt** | Mở khóa khẩn cấp tài khoản phụ huynh bị khóa tạm 15 phút do nhập sai mật khẩu 5 lần |
| **Điều kiện tiên quyết** | - Tài khoản `lock.test@example.com` đang ở trạng thái bị khóa (sau khi thử sai mật khẩu 5 lần ở `AUTH-LOGIN-04`).<br>- Đang đăng nhập Admin (`admin.demo@example.com` / `AdminDemo123!`). |
| **Dữ liệu kiểm thử** | - **Tài khoản Admin:** `admin.demo@example.com` / `AdminDemo123!`<br>- **Tài khoản cần mở khóa:** `lock.test@example.com` / `DemoPassword123!` |
| **Các bước thực hiện** | 1. Trên `AdminPage`, kiểm tra thẻ thống kê **Đang khóa** >= `1`.<br>2. Tại dòng `lock.test@example.com`, thấy badge đỏ **Đang khóa** và nút **Mở khóa** → bấm **Mở khóa**.<br>3. Đăng xuất Admin, đăng nhập lại bằng `lock.test@example.com` / `DemoPassword123!`. |
| **Kết quả mong đợi** | - `POST /admin/parents/{id}/unlock` trả `HTTP 200` (`locked: false`).<br>- Giao diện chuyển trạng thái dòng `lock.test@example.com` thành **Hoạt động** (`failed_login_count = 0`, `locked_until = None`).<br>- Tài khoản `lock.test@example.com` đăng nhập lại thành công ngay lập tức mà không cần đợi hết 15 phút. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### ADMIN-DEMO-05 — Tối thiểu quyền (Least Privilege): Admin bị chặn xem dữ liệu & điều khiển trẻ (Demo Bảo mật)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-DEMO-05` |
| **Tiêu đề / Tóm tắt** | Chứng minh Admin chỉ quản lý tài khoản, tuyệt đối không xem được báo cáo, policy hay gửi lệnh tới máy trẻ |
| **Điều kiện tiên quyết** | - Đang đăng nhập với tài khoản Admin (`admin.demo@example.com` / `AdminDemo123!`). |
| **Dữ liệu kiểm thử** | - **Session Admin:** `admin.demo@example.com` / `AdminDemo123!`<br>- **Các endpoint phụ huynh bị cấm:** `GET /children/overview`, `GET /reports/{child_id}/daily`, `POST /policy/{device_id}`, `POST /commands/send/{device_id}`, `GET /enroll/agent-bundle` |
| **Các bước thực hiện** | 1. Kiểm tra thanh bên/giao diện của Admin: chỉ có mục **Quản trị** (không có Tổng quan, Luật, Báo cáo, Yêu cầu).<br>2. Dùng DevTools / Postman kèm cookie phiên của Admin gọi thử `GET https://localhost:8443/children/overview` hoặc `GET /reports/{child_id}/daily`. |
| **Kết quả mong đợi** | - UI không hiển thị bất kỳ màn hình dữ liệu cá nhân/hoạt động nào của trẻ.<br>- Mọi API dữ liệu/giám sát của Phụ huynh khi Admin gọi đều trả về **`HTTP 403 Forbidden`**. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### ADMIN-DEMO-06 — Minh bạch NT5: Thao tác của Admin ghi vào Nhật ký Audit của Phụ huynh (Demo)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-DEMO-06` |
| **Tiêu đề / Tóm tắt** | Mọi hành động tạo tài khoản, tạo trẻ, mở khóa của Admin đều được ghi vết để Phụ huynh & Trẻ đối chiếu |
| **Điều kiện tiên quyết** | - Vừa thực hiện `ADMIN-DEMO-02`, `ADMIN-DEMO-03` và phụ huynh `phuhuynh.moi@example.com` đã hoàn tất đổi mật khẩu lần đầu (`AUTH-PW-DEMO-01`). |
| **Dữ liệu kiểm thử** | - **Tài khoản xem Audit:** `phuhuynh.moi@example.com` / `MatKhauMoi456!` *(mật khẩu mới sau khi đổi)* |
| **Các bước thực hiện** | 1. Đăng xuất tài khoản Admin.<br>2. Đăng nhập bằng tài khoản Phụ huynh (`phuhuynh.moi@example.com` / `MatKhauMoi456!`).<br>3. Mở tab **Nhật ký Audit** (`AuditPage`). |
| **Kết quả mong đợi** | - Thấy rõ các dòng log có **Vai trò thực hiện = `admin`**, kèm thời gian và IP nguồn:<br>  - `admin_create_parent` (`email=phuhuynh.moi@example.com`)<br>  - `admin_create_child` (`age_group=6-11`)<br>- Đồng thời thấy dòng `change_password` (`must_change_password=true → must_change_password=false`) và *(nếu test trên `lock.test`)* `admin_unlock_parent`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### ADMIN-DEMO-07 — Trạng thái trên Admin tự chuyển từ `Chờ đổi mật khẩu` → `Hoạt động` sau khi Phụ huynh đổi pass

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `ADMIN-DEMO-07` |
| **Tiêu đề / Tóm tắt** | Kiểm tra bảng Admin cập nhật trạng thái tài khoản từ `Chờ đổi mật khẩu` sang `Hoạt động` ngay sau khi phụ huynh đổi mật khẩu lần đầu |
| **Điều kiện tiên quyết** | - Tài khoản `phuhuynh.moi@example.com` vừa hoàn tất đổi mật khẩu lần đầu ở `AUTH-PW-DEMO-01` (`must_change_password = False`). |
| **Dữ liệu kiểm thử** | - **Tài khoản Admin:** `admin.demo@example.com` / `AdminDemo123!`<br>- **Dòng kiểm tra:** `phuhuynh.moi@example.com` |
| **Các bước thực hiện** | 1. Đăng xuất Phụ huynh, đăng nhập lại bằng Admin (`admin.demo@example.com` / `AdminDemo123!`).<br>2. Quan sát cột **Trạng thái** tại dòng `phuhuynh.moi@example.com` trên `AdminPage`. |
| **Kết quả mong đợi** | - `GET /admin/parents` trả `"must_change_password": false` cho `phuhuynh.moi@example.com`.<br>- Cột trạng thái chuyển từ badge vàng **`Chờ đổi mật khẩu`** sang nhãn xanh **`Hoạt động`**. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
