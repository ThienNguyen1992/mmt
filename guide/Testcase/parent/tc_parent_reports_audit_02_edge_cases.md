# Phân vùng 2 — Parent (Báo cáo, Quyền riêng tư & Audit): Edge Cases (`PAR-REP-EDGE-01`..`07`)

> **Phân vùng:** **Chi tiết / Biên sâu — Có thể Skip khi demo nhanh; chạy đối chiếu khi Thầy hỏi kỹ** · **Số lượng:** `7 / 10` test case tối đa  
> **Xem Phân vùng 1 (Happy Cases & Demo):** [tc_parent_reports_audit_01.md](./tc_parent_reports_audit_01.md)

## Tài khoản kiểm thử tham chiếu

| Vai trò | Email (User) | Mật khẩu (Password) | Ghi chú |
| --- | --- | --- | --- |
| Phụ huynh A | `phuhuynh.demo@example.com` | `DemoPassword123!` | Tài khoản chính |
| Phụ huynh B (đối chứng IDOR) | `bundle.parent@example.com` | *(Hoặc tài khoản phụ tự tạo)* | Tài khoản khác gia đình |

---

### PAR-REP-EDGE-01 — Bù múi giờ `tz_offset_min=420` (UTC+7) không lệch ngày báo cáo

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Sự kiện phát sinh lúc `00:30` sáng giờ Việt Nam (tức `17:30` ngày hôm trước UTC) vẫn tính đúng vào hôm nay |
| **Điều kiện tiên quyết** | - Có sự kiện ghi nhận trong khoảng `00:00–06:59` sáng theo giờ Việt Nam (`UTC+7`). |
| **Dữ liệu kiểm thử** | - **Query:** `GET /reports/{child_id}/daily?tz_offset_min=420` và `activity-slots?days=4&slot_min=15&tz_offset_min=420` |
| **Các bước thực hiện** | 1. Mở trang **Báo cáo** trên trình duyệt đặt múi giờ Việt Nam (UTC+7) hoặc gọi API kèm `tz_offset_min=420`. |
| **Kết quả mong đợi** | - Tổng phút và khung giờ 24h / Heatmap 15p cộng đúng vào ngày hiện tại ở Việt Nam, không bị lệch về ngày hôm qua theo giờ UTC. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-REP-EDGE-02 — Chống IDOR: Phụ huynh A không thể xem Báo cáo, Export hay Xóa dữ liệu của Phụ huynh B (`404`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Cô lập hoàn toàn dữ liệu trẻ giữa các tài khoản phụ huynh khác nhau |
| **Điều kiện tiên quyết** | - Có phiên Phụ huynh A (`phuhuynh.demo@example.com`) và biết `child_b_id` của Phụ huynh B. |
| **Dữ liệu kiểm thử** | - **Endpoints:** `GET /reports/{child_b_id}/daily`, `GET /dashboard/transparency/{child_b_id}/export.json`, `POST /privacy/{child_b_id}/delete-all`, `GET /audit?child_id={child_b_id}` |
| **Các bước thực hiện** | 1. Dùng cookie + `X-CSRF-Token` của Phụ huynh A gọi lần lượt các API trên với `child_b_id`. |
| **Kết quả mong đợi** | - Các endpoint báo cáo, export, xóa dữ liệu trả **`HTTP 404 Not Found`**; `/audit?child_id={child_b_id}` không trả về bất kỳ dòng nào của nhà B. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-REP-EDGE-03 — Chống Stored XSS trên Bảng Audit Log & Báo cáo Tên App

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Chuỗi HTML/Script độc hại trong tên app, tên miền hoặc ghi chú không bị thực thi trên giao diện Web |
| **Điều kiện tiên quyết** | - Có sự kiện hoặc bản ghi chứa thẻ HTML (`<script>alert(1)</script>`, `<img src=x onerror=alert(1)>`). |
| **Dữ liệu kiểm thử** | - **Payload:** `<script>alert(1)</script>` (gửi vào tên nhiệm vụ / ghi chú duyệt hoặc tên app test) |
| **Các bước thực hiện** | 1. Mở trang **Báo cáo** và **Nhật ký Audit** xem bản ghi chứa chuỗi trên. |
| **Kết quả mong đợi** | - Mọi giá trị render bằng JSX / `textContent` (không dùng `dangerouslySetInnerHTML`/`innerHTML`) nên hiện dạng chữ thuần, không chạy mã JS; riêng `AppNameItem` còn lọc sạch ký tự điều khiển ở backend. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-REP-EDGE-04 — Hủy hộp thoại xác nhận Xóa dữ liệu F3 & Thiếu CSRF khi gọi API Wipe (`403`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Bảo vệ thao tác xóa sạch dữ liệu tránh bấm nhầm trên UI hoặc giả mạo request CSRF |
| **Điều kiện tiên quyết** | - Đang ở trang **Báo cáo** của Bé An (`phuhuynh.demo@example.com`). |
| **Dữ liệu kiểm thử** | - **API:** `POST /privacy/{child_id}/delete-all` thiếu `X-CSRF-Token` |
| **Các bước thực hiện** | 1. Bấm **Xóa toàn bộ dữ liệu** → bấm **Cancel / Hủy** trong hộp thoại `window.confirm`.<br>2. Gọi `POST /privacy/{child_id}/delete-all` bằng cookie hợp lệ nhưng **không gửi `X-CSRF-Token`**. |
| **Kết quả mong đợi** | - Bước 1: Không gửi API xóa, dữ liệu còn nguyên vẹn.<br>- Bước 2: Server chặn với **`HTTP 403 Forbidden`**. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-REP-EDGE-05 — Agent ngoại tuyến vẫn nhận lệnh `wipe_local_cache` khi kết nối lại

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Nếu bấm Xóa dữ liệu lúc VM tắt mạng, lệnh `wipe_local_cache` tự động chạy ngay khi VM online lại |
| **Điều kiện tiên quyết** | - Ngắt mạng VM, sau đó bấm **Xóa toàn bộ dữ liệu** trên Web (`PAR-REP-05`). |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!` |
| **Các bước thực hiện** | 1. Khi VM offline, bấm **Xóa toàn bộ dữ liệu** trên Web.<br>2. Bật mạng lại cho VM và đợi Heartbeat kế tiếp (`≤ 20s`). |
| **Kết quả mong đợi** | - Server xóa sạch dữ liệu trên DB và xếp `wipe_local_cache` vào hàng đợi offline; khi VM có mạng lại, Agent nhận lệnh qua Heartbeat và dọn sạch `ogk_agent.db`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-REP-EDGE-06 — Trạng thái rỗng (0 phút / chưa có dữ liệu) trên Báo cáo & Audit

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-EDGE-06` |
| **Tiêu đề / Tóm tắt** | Đảm bảo giao diện Báo cáo và Nhật ký Audit hiển thị sạch đẹp, không crash khi hồ sơ trẻ chưa có event nào |
| **Điều kiện tiên quyết** | - Vừa tạo mới hồ sơ trẻ (như `Bé Minh` ở `PAR-OV-02`) chưa có thiết bị/sự kiện nào. |
| **Dữ liệu kiểm thử** | - **Hồ sơ:** Trẻ mới chưa có event |
| **Các bước thực hiện** | 1. Mở trang **Báo cáo** của trẻ mới tạo.<br>2. Kiểm tra bộ đếm ngày, biểu đồ 7 ngày, Heatmap 15p, Top App/Domain và Nhật ký Audit. |
| **Kết quả mong đợi** | - Không có lỗi JavaScript Console; các bảng hiển thị thông báo trống nhẹ nhàng, tổng phút là `0`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-REP-EDGE-07 — Retention 90 ngày: Tự động xóa dữ liệu quá hạn, giữ nguyên dữ liệu còn hạn

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-EDGE-07` |
| **Tiêu đề / Tóm tắt** | Tác vụ nền `retention_service` xóa vĩnh viễn `events`, `audit_logs`, `child_requests`, `device_alerts` và `reward_tasks` cũ hơn **90 ngày**, không đụng tới bản ghi còn hạn |
| **Điều kiện tiên quyết** | - Server `:8443` đang chạy; `retention_days = 90` (mặc định trong `app/config.py`).<br>- Bé An có sẵn một số `Event`, `AuditLog`, `ChildRequest` mới tạo hôm nay. |
| **Dữ liệu kiểm thử** | - **Bản ghi cũ:** `ts` / `created_at` = hôm nay **− 91 ngày** (mỗi bảng 1 dòng)<br>- **Bản ghi mới:** hôm nay **− 89 ngày** (mỗi bảng 1 dòng, đối chứng sát mốc)<br>- **Mốc cắt:** `cutoff = now − 90 ngày` |
| **Các bước thực hiện** | 1. Chạy test tự động: `cd openguard-server` → `.\.venv\Scripts\pytest.exe tests/test_e8_dashboard_reports.py::test_retention_90_days_deletes_only_expired_records -v` → xem kết quả.<br>2. *(Kiểm tra thủ công)* Tắt Server → dùng script ORM/`sqlite3` trên `openguard.db` chèn 1 `Event` + 1 `AuditLog` + 1 `ChildRequest` với thời điểm **− 91 ngày**, và 1 bộ tương tự **− 89 ngày**.<br>3. Khởi động lại Server (vòng `run_retention_loop` chạy ngay khi khởi động, sau đó lặp mỗi `24h`).<br>4. Mở **Báo cáo** → **Nhật ký Audit** và tab **Yêu cầu từ trẻ** → kiểm tra các dòng cũ đã biến mất, dòng mới vẫn còn.<br>5. Truy vấn lại DB: `SELECT COUNT(*) FROM events WHERE ts < date('now','-90 day');` → phải bằng `0`. |
| **Kết quả mong đợi** | - Bước 1: test retention **passed**; `purge_expired_records` trả `{"events_deleted": 1, "audit_logs_deleted": 1, "child_requests_deleted": 1, "device_alerts_deleted": 0, "reward_tasks_deleted": 0}` và mỗi bảng còn đúng 1 dòng (dòng mới).<br>- Bước 4–5: bản ghi **− 91 ngày** bị xóa vĩnh viễn; bản ghi **− 89 ngày** còn nguyên; dữ liệu cấu hình (`children`, `devices`, `policies`) **không bị xóa**; Server không lỗi khi chạy vòng retention (lỗi nếu có chỉ `rollback`, không làm sập Server). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

> **Ghi chú:** `PRIVACY.md` (mục *Retention*) hiện chỉ liệt kê `events`, `audit_logs`, `child_requests`, `device_alerts` là bị xóa sau 90 ngày, trong khi code `purge_expired_records` còn xóa cả `reward_tasks` (bảng này trong `PRIVACY.md` đã ghi thời hạn `90 ngày`). Nên bổ sung `reward_tasks` vào dòng *Tự động xóa sau 90 ngày* cho khớp tuyệt đối.
