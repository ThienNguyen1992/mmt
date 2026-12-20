# Phân vùng 2 — Child View (Web): Case Chi tiết & Edge Cases (`CV-EDGE-01`..`10`)

> **Phân vùng:** **Chi tiết / Bảo mật / Chống IDOR — Có thể Skip khi demo nhanh; chạy đối chiếu khi Thầy hỏi sâu** · **Số lượng:** `10 / 10` test case tối đa  
> **Xem Phân vùng 1 (Happy Cases & Demo Báo cáo):** [tc_child_view_01.md](./tc_child_view_01.md)  
> **URL giao diện:** `http://localhost:5173` · **API Backend:** `https://localhost:8443`

## Tài khoản & Dữ liệu kiểm thử tham chiếu

| Vai trò | Thông tin | Ghi chú |
| --- | --- | --- |
| Phụ huynh (mẫu) | `phuhuynh.demo@example.com` / `DemoPassword123!` | Có từ 2 hồ sơ trẻ trở lên (ví dụ **Bé An** `c1_id` và **Bé Bình** `c2_id`) |
| Trẻ em A (`child-view`) | Cookie `ogk_session` đăng nhập bằng mã 8 ký tự của **Bé An** | Phiên test bị giới hạn chặt theo `c1_id` |

> **Tự động hóa:** toàn bộ các case API bên dưới (`CV-EDGE-01`..`06`, `08`..`10`) đã có test tự động trong `openguard-server/tests/test_child_view_restrictions.py` (+ `test_ogk076_child_view.py`). Chạy: `.venv\Scripts\python.exe -m pytest tests/test_child_view_restrictions.py`. Chỉ `CV-EDGE-05` (hiển thị XSS) và `CV-EDGE-07` (F5) cần kiểm tra tay trên trình duyệt.
> **Quy ước mã lỗi:** `403` = đã đăng nhập (phiên trẻ) nhưng không có quyền; `404` = tài nguyên không thuộc gia đình của phiên; `401` chỉ dành cho chưa đăng nhập / phiên hết hạn / mã sai.

---

### CV-EDGE-01 — Chống IDOR: Trẻ A không thể xem Báo cáo hoặc Audit Log riêng của Trẻ B

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Phiên `child-view` của Trẻ A gọi trực tiếp API sang `child_id` của anh/chị/em (Trẻ B) hoặc nhà khác bị chặn |
| **Điều kiện tiên quyết** | - Gia đình có 2 trẻ: **Bé An** (`c1_id`) và **Bé Bình** (`c2_id`).<br>- Đang có cookie `ogk_session` của phiên `child-view` **Bé An** (`c1_id`). |
| **Dữ liệu kiểm thử** | - **Endpoints thử:** `GET /reports/{c2_id}/daily`, `/weekly`, `/top-apps`, `/top-domains`, `/blocked`, `/activity-slots`, `/current-policy`, `GET /audit?child_id={c2_id}` |
| **Các bước thực hiện** | 1. Dùng Postman/DevTools kèm cookie phiên `child-view` của Bé An gọi `GET https://localhost:8443/reports/{c2_id}/daily` (và các endpoint báo cáo khác với `c2_id`, rồi với `child_id` của một nhà khác).<br>2. Gọi `GET https://localhost:8443/audit?child_id={c2_id}`.<br>3. Gọi `GET https://localhost:8443/audit` (không tham số). |
| **Kết quả mong đợi** | - Bước 1: `authorize_child_report_access()` trả **`HTTP 403`** cho mọi endpoint báo cáo của `c2_id` (anh/chị/em cùng nhà) **và** của trẻ nhà khác (không lộ dữ liệu); các endpoint cùng loại với `c1_id` của chính mình trả `HTTP 200`.<br>- Bước 2: `GET /audit?child_id={c2_id}` (hoặc trẻ nhà khác) trả **`HTTP 403`** (không âm thầm ghi đè bộ lọc).<br>- Bước 3: `GET /audit` không kèm `child_id` chỉ trả các dòng có `child_id = c1_id`; tuyệt đối **không có** dòng riêng của Bé Bình. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### CV-EDGE-02 — Chống IDOR: Trẻ A không thể bấm hoàn thành nhiệm vụ thay cho Trẻ B (`HTTP 403/404`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Ngăn chặn trẻ A gọi API nộp hoàn thành hộ nhiệm vụ thưởng giờ của trẻ B cùng nhà hoặc nhà khác |
| **Điều kiện tiên quyết** | - Có phiên `child-view` của **Bé An** (`c1_id`).<br>- Có `task_b_id` là nhiệm vụ giao cho **Bé Bình** (`c2_id`) hoặc của gia đình khác. |
| **Dữ liệu kiểm thử** | - **Endpoint:** `POST /rewards/{task_b_id}/submit` kèm cookie & `X-CSRF-Token` của Bé An |
| **Các bước thực hiện** | 1. Gửi `POST https://localhost:8443/rewards/{task_b_id}/submit` bằng phiên `child-view` của Bé An. |
| **Kết quả mong đợi** | - Nếu `task_b` của Bé Bình (cùng phụ huynh): trả **`HTTP 403`** (`"Không có quyền thao tác nhiệm vụ của trẻ khác"`).<br>- Nếu `task_b` của gia đình khác: trả **`HTTP 404`** (`"Không tìm thấy nhiệm vụ"`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### CV-EDGE-03 — Chặn toàn bộ API quản trị / ghi của Phụ huynh & Admin từ phiên `child-view` (`HTTP 403`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Đảm bảo trẻ không thể sửa policy, mở khóa máy, duyệt thưởng, duyệt đơn hay tạo trẻ/tải bundle Agent |
| **Điều kiện tiên quyết** | - Đang có cookie phiên `child-view` hợp lệ và `X-CSRF-Token` của phiên đó. |
| **Dữ liệu kiểm thử** | - **Endpoints bị cấm:** `POST /policy/{dev_id}`, `GET /policy/{dev_id}/history`, `GET /devices/{dev_id}/policy`, `POST /commands/send/{dev_id}`, `POST /rewards`, `POST /rewards/{id}/review`, `DELETE /rewards/{id}`, `GET /requests/api`, `POST /requests/{id}/respond`, `POST /children`, `POST /enroll/create-code`, `POST /enroll/revoke/{dev_id}`, `GET /enroll/agent-bundle`, `POST /devices/alerts/{id}/ack`, `GET`/`POST /admin/parents`, `POST /admin/children` |
| **Các bước thực hiện** | 1. Dùng cookie phiên `child-view` (kèm đúng `X-CSRF-Token` của trẻ) gửi lần lượt các request trên qua Postman/DevTools. |
| **Kết quả mong đợi** | - Toàn bộ các endpoint trên đều trả **`HTTP 403 Forbidden`** (`get_current_parent` / `get_optional_parent` / `get_current_admin` chặn hoàn toàn), **không** phải `401`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### CV-EDGE-04 — Trẻ không thể xóa dữ liệu (F3) & Không lộ cảnh báo thiết bị của phụ huynh

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Chặn trẻ tự xóa lịch sử sử dụng (`POST /privacy/{id}/delete-all`) và không trả danh sách cảnh báo an ninh ở `/children/overview` |
| **Điều kiện tiên quyết** | - Có phiên `child-view` của Bé An và có ít nhất 1 `DeviceAlert` chưa ack trên tài khoản gia đình. |
| **Dữ liệu kiểm thử** | - **Endpoints:** `POST /privacy/{c1_id}/delete-all`, `GET /children/overview`, `GET /devices/alerts` |
| **Các bước thực hiện** | 1. Dùng phiên `child-view` gọi `POST /privacy/{c1_id}/delete-all` kèm `X-CSRF-Token`.<br>2. Gọi `GET /children/overview` bằng phiên `child-view`. |
| **Kết quả mong đợi** | - Bước 1: Trả **`HTTP 403 Forbidden`** (dữ liệu Event/Audit không bị xóa).<br>- Bước 2: `GET /children/overview` chỉ trả đúng hồ sơ **Bé An** (không có Bé Bình) và mảng `"alerts": []` (ẩn cảnh báo bảo mật khỏi giao diện trẻ); `GET /devices/alerts` trả `{"alerts": []}`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### CV-EDGE-05 — Nộp lại nhiệm vụ đã gửi / đã duyệt (`HTTP 409`) & Chống Stored XSS ở ghi chú trẻ

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Chặn submit trùng nhiệm vụ không ở trạng thái `assigned` và chống thực thi mã HTML/JS trong `child_note` |
| **Điều kiện tiên quyết** | - Có nhiệm vụ đã ở trạng thái `completed_pending` hoặc `approved`.<br>- Có 1 nhiệm vụ khác đang ở trạng thái `assigned`. |
| **Dữ liệu kiểm thử** | - **XSS payload:** `<script>alert('xss')</script><img src=x onerror=alert(1)>` |
| **Các bước thực hiện** | 1. Trên nhiệm vụ `assigned`, nhập `child_note` chứa payload XSS → bấm **Con đã làm xong**.<br>2. Quay lại tài khoản Phụ huynh mở trang **Nhiệm vụ thưởng giờ**.<br>3. Gọi lại `POST /rewards/{task_id}/submit` lần nữa trên chính nhiệm vụ đó qua API. |
| **Kết quả mong đợi** | - Bước 1 & 2: Chuỗi XSS hiển thị dưới dạng văn bản thuần (React tự escape), hoàn toàn **không bật popup JS**.<br>- Bước 3: Server trả **`HTTP 409 Conflict`** (`"Nhiệm vụ này đã được gửi hoặc đã xử lý"`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### CV-EDGE-06 — Phiên `child-view` gọi `/auth/change-password`, `/auth/totp/*` hoặc `/auth/child-view-code` (`HTTP 403`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-EDGE-06` |
| **Tiêu đề / Tóm tắt** | Trẻ trong `child-view` không thể đổi mật khẩu, bật/tắt 2FA của bố mẹ hoặc tự sinh mã đăng nhập mới |
| **Điều kiện tiên quyết** | - Đang có cookie phiên `child-view` + `X-CSRF-Token`. |
| **Dữ liệu kiểm thử** | - **Endpoints:** `POST /auth/change-password`, `GET /auth/totp/status`, `POST /auth/totp/setup`, `POST /auth/child-view-code` |
| **Các bước thực hiện** | 1. Dùng phiên `child-view` (kèm `X-CSRF-Token` của trẻ) gửi request tới các endpoint tài khoản trên; với `POST /auth/change-password` gửi body hợp lệ `{"current_password": "...", "new_password": "...(≥10 ký tự)"}`; `POST /auth/totp/enable` và `/disable` cũng thử tương tự. |
| **Kết quả mong đợi** | - Tất cả đều trả **`HTTP 403 Forbidden`** (bảo vệ toàn vẹn tài khoản phụ huynh; mật khẩu không bị đổi).<br>- Riêng `POST /auth/logout` vẫn dùng được để trẻ tự đăng xuất. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### CV-EDGE-07 — F5 trình duyệt khi đang ở phiên `child-view` thực giữ đúng màn hình Trẻ em

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-EDGE-07` |
| **Tiêu đề / Tóm tắt** | Tải lại trang khi đang ở phiên `child-view` vẫn giữ nguyên vai trò chỉ đọc và không bật ra giao diện Phụ huynh |
| **Điều kiện tiên quyết** | - Đang đăng nhập phiên `child-view` thực (`role="child-view"`, `CV-DEMO-01`). |
| **Dữ liệu kiểm thử** | - **Phiên:** `child-view` (Bé An) |
| **Các bước thực hiện** | 1. Đang ở tab **Hôm nay em đã dùng gì** hoặc **Nhật ký Audit**, bấm **F5** (tải lại trang).<br>2. Kiểm tra phản hồi `GET /auth/me` và trạng thái Sidebar. |
| **Kết quả mong đợi** | - `GET /auth/me` trả `role: "child-view"`, `child_id: "<id_Be_An>"`.<br>- `App.jsx` tự chọn `tab = "reports"` (**Hôm nay em đã dùng gì**), không hiển thị tab **Tổng quan** hay các nút chỉnh sửa của Phụ huynh. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### CV-EDGE-08 — Trạng thái rỗng & Trẻ bị thu hồi quyền / Đăng xuất khỏi `child-view`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-EDGE-08` |
| **Tiêu đề / Tóm tắt** | Kiểm tra giao diện Trẻ em khi chưa có dữ liệu dùng máy/chưa có thay đổi luật và khi bấm Đăng xuất |
| **Điều kiện tiên quyết** | - Hồ sơ trẻ mới chưa có sự kiện nào và chưa đổi Policy; đang đăng nhập `child-view`. |
| **Dữ liệu kiểm thử** | - **Phiên:** `child-view` của trẻ mới |
| **Các bước thực hiện** | 1. Mở **Hôm nay em đã dùng gì** và **Nhật ký Audit** khi chưa có dữ liệu.<br>2. Bấm nút **Đăng xuất** ở cuối Sidebar. |
| **Kết quả mong đợi** | - Không crash UI: `KidTodayCard` hiển thị 0 phút thân thiện; `KidRulesCard` vẫn hiện **Luật mặc định (chưa ghép thiết bị)** kèm dòng `"Bố mẹ chưa đổi luật nào gần đây."`; bảng Audit hiện thông báo trống.<br>- Khi bấm **Đăng xuất** (`POST /auth/logout`): thu hồi session `child-view`, quay về màn hình Đăng nhập; gọi lại `GET /auth/me` với cookie cũ trả `HTTP 401`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### CV-EDGE-09 — Mã đăng nhập Trẻ em sai / hết hạn / đã dùng (`HTTP 401`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-EDGE-09` |
| **Tiêu đề / Tóm tắt** | Mã 8 ký tự không hợp lệ, rỗng, quá hạn 10 phút hoặc đã dùng một lần đều không tạo được phiên `child-view` |
| **Điều kiện tiên quyết** | - Phụ huynh đã tạo ít nhất 1 mã bằng nút **Mã Trẻ em** (`CV-DEMO-01`). |
| **Dữ liệu kiểm thử** | - Mã bịa `ZZZZZZZZ`, chuỗi rỗng/khoảng trắng.<br>- Mã thật đã dùng; mã thật quá 10 phút (hoặc sửa `expires_at` trong DB).<br>- Mã thật nhập chữ thường và có khoảng trắng hai đầu. |
| **Các bước thực hiện** | 1. Ở tab **Trẻ em (Chỉ đọc)** nhập lần lượt từng mã trên → **Vào Chế độ Trẻ em** (`POST /auth/child-login`). |
| **Kết quả mong đợi** | - Mã bịa / rỗng / đã dùng / hết hạn: `HTTP 401`, giao diện báo lỗi `"Mã chế độ trẻ em không hợp lệ hoặc đã hết hạn"` (hoặc `"Mã đăng nhập không hợp lệ"` khi rỗng), không có cookie phiên mới.<br>- Mã thật còn hạn nhập chữ thường/có khoảng trắng: vẫn đăng nhập được (hệ thống tự chuẩn hóa in hoa + cắt khoảng trắng) và chỉ dùng được **1 lần**. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### CV-EDGE-10 — Phụ huynh không tạo mã cho trẻ nhà khác (`HTTP 404`) & thao tác được ghi Audit minh bạch

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-EDGE-10` |
| **Tiêu đề / Tóm tắt** | `POST /auth/child-view-code` chỉ áp dụng cho trẻ thuộc chính phụ huynh; việc cấp mã và vào chế độ trẻ đều được ghi vào Nhật ký trẻ xem được |
| **Điều kiện tiên quyết** | - Có phụ huynh A (có Bé An, Bé Bình) và phụ huynh B (có Bé Khác).<br>- Phụ huynh A đã đăng nhập. |
| **Dữ liệu kiểm thử** | - `child_id` của Bé Khác (nhà B) và của Bé Bình (cùng nhà A). |
| **Các bước thực hiện** | 1. Phụ huynh A gửi `POST /auth/child-view-code` với `child_id` của Bé Khác.<br>2. Gửi lại với `child_id` của Bé Bình.<br>3. Đăng nhập `child-view` của Bé An bằng mã đã cấp cho Bé An → mở **Nhật ký Audit**. |
| **Kết quả mong đợi** | - Bước 1: `HTTP 404` (`"Không tìm thấy hồ sơ trẻ thuộc tài khoản này"`), không sinh mã.<br>- Bước 2: `HTTP 200`, mã gắn đúng `child_id` của Bé Bình (mỗi trẻ một mã riêng).<br>- Bước 3: trong Nhật ký của Bé An có `Tạo mã Chế độ Trẻ em` và `Chuyển sang Chế độ Trẻ em`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |
