# Phiên đăng nhập, Đăng xuất & Mã Trẻ em — Test Cases (`AUTH-SESS-01`..`07`)

> **Phân hệ:** `guide/Testcase/authentication/` · **Số lượng:** `7 / 10` test case tối đa  
> **Chia 2 phân vùng:** Phần A (Happy Cases & Demo Báo cáo) · Phần B (Edge Cases — có thể Skip khi demo nhanh)  
> **URL giao diện:** `http://localhost:5173` · **API:** `/auth/me`, `/auth/logout`, `/auth/child-view-code`

## Tài khoản kiểm thử mẫu

| Vai trò | Email (User) | Mật khẩu (Password) | Ghi chú |
| --- | --- | --- | --- |
| Phụ huynh (mẫu) | `phuhuynh.demo@example.com` | `DemoPassword123!` | Tạo bởi `seed_demo_data.py` |
| Quản trị viên (Admin) | `admin.demo@example.com` | `AdminDemo123!` | Mặc định trong `app/config.py` |

---

## Phân vùng 1 — Happy Cases & Case Demo Báo cáo Đồ án (`Bắt buộc chạy`)

### AUTH-SESS-DEMO-01 — Giữ phiên đăng nhập khi F5 tải lại trang (`/auth/me`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-SESS-DEMO-01` |
| **Tiêu đề / Tóm tắt** | Phiên đăng nhập được duy trì liên tục qua cookie `HttpOnly` (hạn 12 giờ) khi tải lại trình duyệt |
| **Điều kiện tiên quyết** | - Đã đăng nhập thành công bằng Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`). |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!` |
| **Các bước thực hiện** | 1. Đang ở trang **Tổng quan**, bấm **F5** (tải lại trang).<br>2. Kiểm tra request `GET /auth/me` trong DevTools Network. |
| **Kết quả mong đợi** | - `GET /auth/me` trả `HTTP 200` gồm `parent_id`, `email`, `role: "parent"`, `totp_enabled`, `must_change_password`, và `csrf_token` hợp lệ.<br>- Không bị văng ra màn hình đăng nhập. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-SESS-DEMO-02 — Đăng xuất hủy phiên phía Server (`POST /auth/logout`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-SESS-DEMO-02` |
| **Tiêu đề / Tóm tắt** | Bấm Đăng xuất sẽ thu hồi phiên trong DB (`revoked=True`) và xóa cookie khỏi trình duyệt |
| **Điều kiện tiên quyết** | - Đang đăng nhập bằng Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`) hoặc Admin. |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!` |
| **Các bước thực hiện** | 1. Lưu lại giá trị cookie `ogk_session` hiện tại *(tùy chọn nếu kiểm tra tái sử dụng)*.<br>2. Bấm nút **Đăng xuất** ở thanh bên trái (`POST /auth/logout`).<br>3. Bấm **F5** trình duyệt hoặc truy cập lại `http://localhost:5173`. |
| **Kết quả mong đợi** | - `POST /auth/logout` trả `HTTP 200` (`{"message": "Đã đăng xuất"}`).<br>- Bảng `sessions` cập nhật `revoked = True`; trình duyệt xóa cookie `ogk_session`.<br>- Quay về màn hình Đăng nhập; F5 vẫn ở màn hình Đăng nhập. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTH-SESS-DEMO-03 — Phụ huynh tạo mã 8 ký tự cho Trẻ em (`POST /auth/child-view-code`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-SESS-DEMO-03` |
| **Tiêu đề / Tóm tắt** | Phụ huynh tạo mã đăng nhập tạm 8 ký tự (hạn 10 phút, dùng 1 lần) cho hồ sơ trẻ thuộc quyền |
| **Điều kiện tiên quyết** | - Đang đăng nhập Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`).<br>- Đã có ít nhất 1 hồ sơ trẻ (ví dụ **Bé An**). |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!`<br>- **Hồ sơ trẻ:** Bé An |
| **Các bước thực hiện** | 1. Tại trang **Tổng quan**, trên thẻ của **Bé An**, bấm nút **Mã Trẻ em** (`POST /auth/child-view-code`).<br>2. Quan sát mã 8 ký tự hiển thị trên UI (dùng để chạy `AUTH-LOGIN-08`). |
| **Kết quả mong đợi** | - `POST /auth/child-view-code` trả `HTTP 200` gồm `code` (8 ký tự, bỏ `0/O/1/I`), `child_id`, `child_name`, `expires_at` (+10 phút).<br>- Ghi `AuditLog` với `action="create_child_view_code"`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

## Phân vùng 2 — Case Chi tiết & Edge Cases (`Có thể Skip — chạy khi Thầy hỏi sâu`)

### AUTH-SESS-EDGE-01 — Cookie cũ sau khi Đăng xuất bị từ chối ở mọi API (`HTTP 401`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-SESS-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Chống tấn công tái sử dụng cookie (Session Replay) sau khi người dùng đã bấm Đăng xuất |
| **Điều kiện tiên quyết** | - Đã thực hiện `AUTH-SESS-DEMO-02` và có bản sao cookie `ogk_session` trước khi logout. |
| **Dữ liệu kiểm thử** | - **Cookie cũ đã logout:** `ogk_session=<old_token>` |
| **Các bước thực hiện** | 1. Dùng Postman hoặc curl gửi `GET https://localhost:8443/auth/me` với header `Cookie: ogk_session=<old_token>`. |
| **Kết quả mong đợi** | - Vì trong DB đã đánh dấu `revoked = True`, API trả **`HTTP 401 Unauthorized`** (không chấp nhận cookie cũ dù chưa hết 12 giờ). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-SESS-EDGE-02 — Chống IDOR khi tạo mã `child-view` cho trẻ của phụ huynh khác (`HTTP 404`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-SESS-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Phụ huynh A không thể tạo mã đăng nhập `child-view` cho hồ sơ trẻ thuộc Phụ huynh B |
| **Điều kiện tiên quyết** | - Có phiên Phụ huynh A (`phuhuynh.demo@example.com` / `DemoPassword123!`) và biết `child_id` thuộc Phụ huynh khác (`bundle.parent@example.com` hoặc `lock.test@example.com`). |
| **Dữ liệu kiểm thử** | - **Payload:** `{"child_id": "<child_id_cua_phu_huynh_khac>"}` |
| **Các bước thực hiện** | 1. Dùng Postman kèm cookie + `X-CSRF-Token` của Phụ huynh A gọi `POST https://localhost:8443/auth/child-view-code` với `child_id` của nhà khác. |
| **Kết quả mong đợi** | - `get_owned_child()` chặn truy cập chéo và trả **`HTTP 404 Not Found`** (không sinh mã, không lộ thông tin trẻ nhà khác). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-SESS-EDGE-03 — Bảo vệ CSRF khi gọi `POST /auth/logout` hoặc `/auth/child-view-code` (`HTTP 403`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-SESS-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Từ chối thao tác đăng xuất hoặc tạo mã trẻ em nếu thiếu/sai `X-CSRF-Token` |
| **Điều kiện tiên quyết** | - Đang có cookie phiên `ogk_session` hợp lệ. |
| **Dữ liệu kiểm thử** | - **Header:** Bỏ trống `X-CSRF-Token` (hoặc truyền sai token) |
| **Các bước thực hiện** | 1. Gửi `POST https://localhost:8443/auth/logout` kèm cookie nhưng **không có header `X-CSRF-Token`**. |
| **Kết quả mong đợi** | - `csrf_protect` trả **`HTTP 403 Forbidden`**; phiên hiện tại không bị hủy trái phép. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AUTH-SESS-EDGE-04 — Hết hạn phiên 12 giờ (`expires_at < now`) & Rate Limit tạo mã `child-view` (`HTTP 429`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTH-SESS-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Kiểm tra phiên quá hạn 12 giờ tự mất hiệu lực (`401`) và giới hạn tạo mã trẻ em `10 lần/phút` (`429`) |
| **Điều kiện tiên quyết** | - Có phiên đăng nhập Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`). |
| **Dữ liệu kiểm thử** | - **Case A:** Đặt `sessions.expires_at` về quá khứ trong DB (hoặc đợi > 12h)<br>- **Case B:** Gửi `11` request `POST /auth/child-view-code` trong 1 phút |
| **Các bước thực hiện** | 1. *(Case A)* Chỉnh `expires_at` của session hiện tại về quá khứ rồi gọi `GET /auth/me`.<br>2. *(Case B)* Gửi liên tiếp `11` lần `POST /auth/child-view-code` trong `< 60s`. |
| **Kết quả mong đợi** | - **Case A:** `GET /auth/me` trả **`HTTP 401 Unauthorized`**.<br>- **Case B:** Từ request thứ 11 trả **`HTTP 429 Too Many Requests`**. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |
