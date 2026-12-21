# Phân vùng 2 — Parent (Tổng quan, Ghép đôi & Điều khiển): Edge Cases (`PAR-OV-EDGE-01`..`09`)

> **Phân vùng:** **Chi tiết / Biên sâu — Có thể Skip khi demo nhanh; chạy đối chiếu khi Thầy hỏi kỹ** · **Số lượng:** `9 / 10` test case tối đa  
> **Xem Phân vùng 1 (Happy Cases & Demo):** [tc_parent_overview_01.md](./tc_parent_overview_01.md)

## Tài khoản kiểm thử tham chiếu

| Vai trò | Email (User) | Mật khẩu (Password) | Ghi chú |
| --- | --- | --- | --- |
| Phụ huynh A | `phuhuynh.demo@example.com` | `DemoPassword123!` | Tài khoản chính |
| Phụ huynh B (đối chứng IDOR) | `bundle.parent@example.com` | *(Hoặc tài khoản phụ tự tạo)* | Tài khoản khác gia đình |

---

### PAR-OV-EDGE-01 — Tạo mã ghép đôi thất bại khi chưa tick đồng thuận Nghị định 13/2023 (`HTTP 422`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Chặn sinh mã ghép đôi nếu phụ huynh chưa xác nhận đồng thuận pháp lý (`consent_confirmed=false`) |
| **Điều kiện tiên quyết** | - Đang đăng nhập Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`). |
| **Dữ liệu kiểm thử** | - **API Payload:** `{"child_id": "<child_id_Be_An>", "consent_confirmed": false}` |
| **Các bước thực hiện** | 1. Trên UI: bỏ tick checkbox *"Tôi là cha mẹ/người giám hộ..."* → kiểm tra nút **+ Tạo mã ghép đôi** bị khóa/không cho tạo.<br>2. Gửi API `POST /enroll/create-code` với `consent_confirmed: false` (kèm cookie + `X-CSRF-Token`). |
| **Kết quả mong đợi** | - API trả **`HTTP 422`** với thông báo `"Cần xác nhận sự đồng ý của phụ huynh (Nghị định 13/2023)"`.<br>- Không tạo bản ghi `EnrollmentCode` nào trong DB. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-OV-EDGE-02 — Tái sử dụng mã ghép đôi còn hạn & Chặn mã sai / hết hạn 10p / dùng lại

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Bấm tạo mã lần 2 trong 10p sẽ tái sử dụng mã cũ; Agent nhập mã sai/hết hạn/đã dùng sẽ bị từ chối |
| **Điều kiện tiên quyết** | - Đã tạo 1 mã ghép đôi ở `PAR-OV-03`. |
| **Dữ liệu kiểm thử** | - **Mã sai:** `ZZZZ9999`<br>- **Mã đã dùng:** Mã vừa enroll thành công ở `PAR-OV-04` |
| **Các bước thực hiện** | 1. Khi mã cũ chưa dùng và còn hạn 10p, bấm **+ Tạo mã ghép đôi** lần nữa → đối chiếu mã trả về.<br>2. Gọi `POST /enroll` bằng mã sai `ZZZZ9999`, mã đã quá 10 phút, hoặc mã vừa dùng xong ở `PAR-OV-04`. |
| **Kết quả mong đợi** | - Bước 1: Trả lại **đúng mã còn hạn cũ** (tránh tạo rác nhiều mã cho 1 bé).<br>- Bước 2: Server từ chối enroll với **`HTTP 400/401/404`**, Agent không nhận được JWT hay `policy_public_key_pem`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-OV-EDGE-03 — Thêm hồ sơ trẻ thất bại khi Tên rỗng (`422`) hoặc Trùng tên (`409`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Chặn tạo 2 trẻ trùng tên trong cùng gia đình (dù tên lưu mã hóa AES-GCM) hoặc tên toàn khoảng trắng |
| **Điều kiện tiên quyết** | - Phụ huynh `phuhuynh.demo@example.com` đã có **Bé An**. |
| **Dữ liệu kiểm thử** | - **Tên trùng:** `Bé An` (hoặc `  bé an  `)<br>- **Tên rỗng:** `"   "` |
| **Các bước thực hiện** | 1. Ở khung **Thêm hồ sơ trẻ**, nhập tên `Bé An` → bấm **Thêm trẻ**.<br>2. Nhập `"   "` (hoặc gửi trực tiếp qua `POST /children`). |
| **Kết quả mong đợi** | - Trùng tên: trả **`HTTP 409 Conflict`** (`"Hồ sơ trẻ với tên này đã tồn tại"`).<br>- Tên rỗng: trả **`HTTP 422`** (`"Tên trẻ không được rỗng"`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-OV-EDGE-04 — Chặn chèn lệnh `cmd.exe` trong tham số `server_host` khi tải `.zip` (`HTTP 422`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Hàm `_is_safe_host()` từ chối các ký tự đặc biệt (`&`, `|`, `;`, khoảng trắng) khi đóng gói `setup.bat` |
| **Điều kiện tiên quyết** | - Đang có phiên đăng nhập Phụ huynh (`phuhuynh.demo@example.com`). |
| **Dữ liệu kiểm thử** | - **Query nguy hiểm:** `/enroll/agent-bundle?server_host=127.0.0.1%26calc.exe` |
| **Các bước thực hiện** | 1. Gọi `GET https://localhost:8443/enroll/agent-bundle?server_host=127.0.0.1%26calc.exe` bằng phiên Phụ huynh. |
| **Kết quả mong đợi** | - Server chặn ngay với **`HTTP 422`** (không nhúng chuỗi độc hại vào tệp `setup.bat` bên trong `.zip`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-OV-EDGE-05 — Chống IDOR: Phụ huynh A không thể tạo mã, gửi lệnh hay xóa máy của Phụ huynh B (`404`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Kiểm tra cô lập dữ liệu giữa 2 tài khoản phụ huynh khác nhau trên mọi API điều khiển thiết bị |
| **Điều kiện tiên quyết** | - Có phiên Phụ huynh A (`phuhuynh.demo@example.com`) và biết `child_b_id`, `device_b_id`, `alert_b_id` của Phụ huynh B. |
| **Dữ liệu kiểm thử** | - **Endpoints thử:** `POST /enroll/create-code` (`child_b_id`), `POST /commands/send/{device_b_id}`, `POST /enroll/revoke/{device_b_id}`, `POST /devices/alerts/{alert_b_id}/ack` |
| **Các bước thực hiện** | 1. Dùng cookie + `X-CSRF-Token` của Phụ huynh A gửi lần lượt các request trên nhắm vào ID của Phụ huynh B. |
| **Kết quả mong đợi** | - Toàn bộ đều bị `get_owned_child()` / `get_owned_device()` chặn và trả **`HTTP 404 Not Found`** (không lộ sự tồn tại tài nguyên của nhà khác). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-OV-EDGE-06 — Bảo vệ CSRF trên các API ghi ở Trang Tổng quan (`HTTP 403`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-EDGE-06` |
| **Tiêu đề / Tóm tắt** | Mọi thao tác thêm trẻ, tạo mã ghép đôi, gửi lệnh, xóa máy, ack cảnh báo thiếu `X-CSRF-Token` đều bị chặn |
| **Điều kiện tiên quyết** | - Đang có cookie phiên `ogk_session` hợp lệ của Phụ huynh. |
| **Dữ liệu kiểm thử** | - **Header:** Bỏ trống `X-CSRF-Token` trên `POST /children`, `/commands/send/{id}`, `/enroll/revoke/{id}` |
| **Các bước thực hiện** | 1. Gọi các API `POST` trên kèm cookie phiên nhưng bỏ header `X-CSRF-Token`. |
| **Kết quả mong đợi** | - Tất cả trả **`HTTP 403 Forbidden`**. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-OV-EDGE-07 — Gửi lệnh khẩn khi thiết bị đang Ngoại tuyến (`pending_commands` qua Heartbeat)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-EDGE-07` |
| **Tiêu đề / Tóm tắt** | Khi WebSocket bị ngắt (VM tắt mạng/tắt máy), lệnh khẩn xếp hàng chờ và giao qua Heartbeat khi online lại |
| **Điều kiện tiên quyết** | - Ngắt mạng Hyper-V VM (hoặc tạm dừng kết nối WS) để thiết bị không còn kết nối WS real-time. |
| **Dữ liệu kiểm thử** | - **Lệnh:** `add_minutes` (`+15 phút`) hoặc `lock_now` |
| **Các bước thực hiện** | 1. Khi VM đang mất mạng, trên Web bấm **+15 phút** (hoặc **Khóa ngay**).<br>2. Bật lại mạng cho VM và đợi chu kỳ Heartbeat tiếp theo (`≤ 20s`). |
| **Kết quả mong đợi** | - Bước 1: `ws_manager` xếp lệnh vào hàng đợi `pending_offline` (`delivered_realtime: false`), không mất lệnh.<br>- Bước 2: Ngay khi VM có mạng lại và gọi Heartbeat, Server trả lệnh chờ trong `pending_commands` và Agent thực thi đầy đủ. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-OV-EDGE-08 — Cảnh báo an ninh `clock_tamper_detected` & `child_account_is_admin`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-EDGE-08` |
| **Tiêu đề / Tóm tắt** | Web hiện cảnh báo an ninh khi trẻ tua lùi đồng hồ Windows hoặc chạy dưới tài khoản Administrators |
| **Điều kiện tiên quyết** | - VM đang chạy Agent kết nối Server. |
| **Dữ liệu kiểm thử** | - Chỉnh lùi đồng hồ Windows trên VM **3 giờ** (hoặc chạy với user thuộc `Administrators`) |
| **Các bước thực hiện** | 1. Trên VM chỉnh đồng hồ Windows lùi `3 giờ` → đợi 10–20s.<br>2. Quan sát đầu trang Web Phụ huynh (`App.jsx`). |
| **Kết quả mong đợi** | - `ClockGuard` phát hiện lệch `> 120s`, giữ nguyên quota không tăng, gửi cờ `clock_tamper_detected` trong Heartbeat.<br>- Đầu trang Web hiện banner đỏ **`Cảnh báo an ninh`** kèm thông báo chỉnh đồng hồ (không trùng lặp nhiều alert giống nhau). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-OV-EDGE-09 — Cảnh báo không lặp: gộp ngắt kết nối, "đã kết nối lại", bấm Đã hiểu không hiện lại

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-EDGE-09` |
| **Tiêu đề / Tóm tắt** | Dừng dịch vụ nhiều lần chỉ ra **một** thẻ có số lần và dòng kết nối lại; cảnh báo đồng hồ / admin bấm **Đã hiểu** thì không bật lại sau 20 giây |
| **Điều kiện tiên quyết** | - VM chạy Agent bản build từ 12:51 ngày 21/12, Server đã khởi động lại. |
| **Dữ liệu kiểm thử** | - PowerShell (Admin) trên VM: `Restart-Service OGKAgent` |
| **Các bước thực hiện** | 1. Chạy `Restart-Service OGKAgent` 3 lần, mỗi lần cách nhau khoảng 30 giây.<br>2. Tải lại Web phụ huynh.<br>3. Bấm **Đã hiểu** trên thẻ đó rồi chạy `Restart-Service OGKAgent` thêm 1 lần.<br>4. Chỉnh lùi đồng hồ VM 3 giờ (như `PAR-OV-EDGE-08`), chờ thẻ hiện, bấm **Đã hiểu**, chờ 1 phút rồi tải lại Web. |
| **Kết quả mong đợi** | - Bước 2: chỉ có **1** thẻ **Cảnh báo ngắt kết nối**, nội dung tiếng Việt *"Dịch vụ bảo vệ trên … đã bị tắt từ Windows Service Manager…"*, dòng *"Đã xảy ra 3 lần (lần đầu …)"* và *"✅ Máy đã kết nối lại lúc …"*.<br>- Bước 3: xuất hiện 1 thẻ mới với số lần là 1.<br>- Bước 4: sau khi bấm Đã hiểu, thẻ đồng hồ **không** tự hiện lại (chỉnh lùi đồng hồ lần nữa mới có thẻ mới).<br>- Cảnh báo tài khoản admin: bấm Đã hiểu thì 24 giờ sau mới nhắc lại nếu trẻ vẫn là admin. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |
