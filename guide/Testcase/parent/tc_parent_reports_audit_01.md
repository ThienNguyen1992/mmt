# Phân vùng 1 — Parent (Báo cáo, Quyền riêng tư F3 & Audit): Happy Cases & Demo (`PAR-REP-01`..`07`)

> **Phân vùng:** **Bắt buộc chạy khi Demo / Quay clip Báo cáo Đồ án** · **Số lượng:** `7 / 10` test case tối đa  
> **Xem tiếp Phân vùng 2 (Edge Cases — Có thể Skip):** [tc_parent_reports_audit_02_edge_cases.md](./tc_parent_reports_audit_02_edge_cases.md)  
> **URL giao diện:** `http://localhost:5173` · **API:** `/reports/*`, `/audit`, `/privacy/*`, `/dashboard/transparency/*`

## Tài khoản kiểm thử mẫu

| Vai trò | Email (User) | Mật khẩu (Password) | Ghi chú |
| --- | --- | --- | --- |
| Phụ huynh chính | `phuhuynh.demo@example.com` | `DemoPassword123!` | Quản lý **Bé An** |

---

### PAR-REP-01 — Xem Báo cáo ngày, Biểu đồ 7 ngày & Heatmap 15 phút (`ReportsPage`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-01` |
| **Tiêu đề / Tóm tắt** | Phụ huynh mở báo cáo của Bé An xem tổng thời gian ngày, xu hướng 7 ngày và Heatmap 4 ngày × 15 phút |
| **Điều kiện tiên quyết** | - Đang đăng nhập Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`).<br>- Bé An có dữ liệu sự kiện mẫu hoặc vừa sử dụng máy trên VM. |
| **Dữ liệu kiểm thử** | - **Email:** `phuhuynh.demo@example.com` / **Password:** `DemoPassword123!`<br>- **Hồ sơ:** Bé An |
| **Các bước thực hiện** | 1. Tại **Tổng quan**, bấm **Báo cáo** trên thẻ của **Bé An**.<br>2. Quan sát thẻ tổng phút hôm nay, biểu đồ cột 7 ngày và bảng **Heatmap 15 phút (4 ngày)**. |
| **Kết quả mong đợi** | - Các API `/reports/{id}/daily`, `/weekly`, `/activity-slots` trả `HTTP 200` đúng múi giờ địa phương.<br>- Hiển thị tổng phút sử dụng, lượt chặn và các ô nhiệt 15 phút chính xác theo khung giờ hoạt động. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-REP-02 — Xem Top App thân thiện (bảng chung + PE `.exe`) & Top Domain (`eTLD+1`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-02` |
| **Tiêu đề / Tóm tắt** | Báo cáo hiển thị tên ứng dụng thân thiện (không chỉ `.exe` thô) và tên miền tối giản `eTLD+1` theo NT2 |
| **Điều kiện tiên quyết** | - Đang ở trang **Báo cáo** của Bé An (`PAR-REP-01`). |
| **Dữ liệu kiểm thử** | - **Email:** `phuhuynh.demo@example.com` / **Password:** `DemoPassword123!` |
| **Các bước thực hiện** | 1. Cuộn xuống bảng **Top Ứng dụng**, **Top Tên miền** và **Mục bị chặn** trên `ReportsPage`. |
| **Kết quả mong đợi** | - Ứng dụng hiển thị tên thân thiện (ví dụ `msedge.exe` → `Microsoft Edge`, app lạ có PE metadata đọc từ Agent qua `AppDisplayName` → tên thật).<br>- Tên miền chỉ ghi mức **`eTLD+1`** (ví dụ `youtube.com`, `bongdaplus.vn`), tuyệt đối **không lưu URL đầy đủ** hay từ khóa tìm kiếm. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-REP-03 — Xem Nhật ký Audit chỉ đọc (`Giá trị cũ` + `Giá trị mới`) & Lọc theo trẻ

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-03` |
| **Tiêu đề / Tóm tắt** | Phụ huynh xem đầy đủ lịch sử thay đổi luật, lệnh khẩn và thao tác Admin trong gia đình |
| **Điều kiện tiên quyết** | - Đã có lịch sử thao tác (đổi policy, khóa máy, duyệt đơn, hoặc admin tạo trẻ). |
| **Dữ liệu kiểm thử** | - **Email:** `phuhuynh.demo@example.com` / **Password:** `DemoPassword123!` |
| **Các bước thực hiện** | 1. Bấm tab **Nhật ký Audit** (`AuditPage`).<br>2. Bấm thử **Xem chi tiết** ở cột `Giá trị cũ` và `Giá trị mới`.<br>3. Thử bộ lọc **Chỉ đổi luật** vs **Tất cả**. |
| **Kết quả mong đợi** | - `GET /audit` trả `HTTP 200` (append-only, không có nút sửa/xóa dòng audit).<br>- Hiển thị rõ `Thời gian`, `Vai trò` (`parent`/`admin`/`child-view`), `Hành động`, `Giá trị cũ`, `Giá trị mới` và `IP`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-REP-04 — Xuất Báo cáo Minh bạch JSON (F3 / NT5)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-04` |
| **Tiêu đề / Tóm tắt** | Phụ huynh tải bản xuất dữ liệu minh bạch định dạng JSON cho hồ sơ trẻ |
| **Điều kiện tiên quyết** | - Đang đăng nhập Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`). |
| **Dữ liệu kiểm thử** | - **Endpoint:** `GET /dashboard/transparency/{child_id_Be_An}/export.json` |
| **Các bước thực hiện** | 1. Truy cập `https://localhost:8443/dashboard/transparency/{child_id_Be_An}/export.json` trên cùng phiên đăng nhập (hoặc qua nút xuất dữ liệu nếu có). |
| **Kết quả mong đợi** | - API trả `HTTP 200` file JSON tải về gồm đầy đủ thống kê sử dụng 7 ngày, mục bị chặn và nhật ký kiểm toán minh bạch. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-REP-05 — Xóa toàn bộ dữ liệu của Trẻ (F3 `Wipe`) trên Server & Máy trẻ

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-05` |
| **Tiêu đề / Tóm tắt** | Phụ huynh bấm nút đỏ Xóa toàn bộ dữ liệu → xóa sạch lịch sử trên Server và đẩy `wipe_local_cache` xuống VM |
| **Điều kiện tiên quyết** | - Đang ở trang **Báo cáo** của Bé An (`phuhuynh.demo@example.com` / `DemoPassword123!`).<br>- VM đang trực tuyến để nhận lệnh xóa cache cục bộ. |
| **Dữ liệu kiểm thử** | - **Email:** `phuhuynh.demo@example.com` / **Password:** `DemoPassword123!`<br>- **Endpoint:** `POST /privacy/{child_id}/delete-all` |
| **Các bước thực hiện** | 1. Ở góc trên trang **Báo cáo**, bấm nút đỏ **Xóa toàn bộ dữ liệu** → xác nhận trong hộp thoại.<br>2. Đợi trang tải lại và kiểm tra màn hình Tray *"Hôm nay em đã dùng gì?"* trên VM. |
| **Kết quả mong đợi** | - API trả `HTTP 200`, xóa sạch `Event`, `ChildRequest`, `RewardTask`, `DeviceAlert`, `AppDisplayName` của Bé An trên Server, đồng thời đẩy lệnh `wipe_local_cache` qua WS xóa cache trong `ogk_agent.db` và ghi lại dòng `AuditLog` xác nhận hành động xóa.<br>- Báo cáo trên Web trở về `0 phút`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-REP-06 — Đối chiếu Trang Minh bạch giữa Phụ huynh Web & Child View / Tray (`NT2`/`NT5`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-06` |
| **Tiêu đề / Tóm tắt** | Đảm bảo Phụ huynh và Trẻ em (Web `child-view` / Tray `/transparency`) nhìn thấy cùng một dữ liệu minh bạch |
| **Điều kiện tiên quyết** | - Bé An vừa có thêm sự kiện dùng app/web trên VM. |
| **Dữ liệu kiểm thử** | - **Phụ huynh:** `phuhuynh.demo@example.com` / `DemoPassword123!`<br>- **VM Tray:** Mở *"Hôm nay em đã dùng gì?"* (`http://127.0.0.1:17321/transparency`) |
| **Các bước thực hiện** | 1. So sánh số phút hôm nay, Top App, Top Domain và lượt chặn giữa **Báo cáo** của Phụ huynh và cửa sổ minh bạch trên VM / `child-view`. |
| **Kết quả mong đợi** | - Các số liệu hoàn toàn nhất quán, không thu thập dữ liệu ẩn lén lút ngoài danh mục NT2. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-REP-07 — Đối chiếu `PRIVACY.md`: Dữ liệu thu thập ↔ Mục đích ↔ Thời hạn lưu (NT2 / Nghị định 13/2023)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-REP-07` |
| **Tiêu đề / Tóm tắt** | Chứng minh tài liệu `PRIVACY.md` mô tả đúng từng trường dữ liệu thật sự được thu thập: mỗi cột `events.*`, mỗi bảng Server, mỗi bảng SQLite của Agent và có cam kết `TUYỆT ĐỐI KHÔNG thu thập` |
| **Điều kiện tiên quyết** | - Có file `openguard-kids/PRIVACY.md`.<br>- Đã cài `.venv` của `openguard-server` (để chạy `pytest`). |
| **Dữ liệu kiểm thử** | - **Tài liệu:** `PRIVACY.md` (bảng `Trường dữ liệu` ↔ `Mục đích` ↔ `Thời hạn lưu` ↔ `Ai xem được` ↔ `Biện pháp bảo vệ`)<br>- **Test:** `tests/test_ogk013_privacy_doc.py` (4 test) |
| **Các bước thực hiện** | 1. Mở `PRIVACY.md` → kiểm tra có đủ bảng `events.*` (`ts`, `device_id`, `child_id`, `type`, `subject`, `duration_sec`, `policy_id`, `idempotency_key`), `children.name_enc`, `devices.fingerprint_enc`, `audit_logs`, `enrollment_codes`, `reward_tasks.*`.<br>2. Tìm mục *Không thu thập* → xác nhận có `TUYỆT ĐỐI KHÔNG thu thập`, `keylogger`, ảnh chụp màn hình, nội dung tin nhắn, URL đầy đủ.<br>3. Tìm mục *Retention* → xác nhận ghi `90 ngày` và nút **Xóa toàn bộ dữ liệu của con tôi**.<br>4. Chạy tự động: `cd openguard-server` → `.\.venv\Scripts\pytest.exe tests/test_ogk013_privacy_doc.py -v`.<br>5. *(Chứng minh test bắt lỗi)* Tạm sửa chuỗi `events.subject` trong `PRIVACY.md` thành `events.sbj` (xóa mô tả cột `subject`) → chạy lại test → rồi hoàn tác (`git checkout PRIVACY.md` hoặc sửa lại tay). |
| **Kết quả mong đợi** | - Bước 1–3: đủ các mục nêu trên; đúng tinh thần NT2 (chỉ thu thập tối thiểu) và Nghị định 13/2023.<br>- Bước 4: `4 passed` (đủ cột `events.*` và `9 loại` sự kiện, đủ bảng Server, đủ bảng `CREATE TABLE` trong `local_store.py` của Agent).<br>- Bước 5: test `test_privacy_doc_matches_all_event_columns_and_9_types` **FAIL** với thông báo `PRIVACY.md thiếu mô tả cột events.subject` → chứng tỏ thêm cột/bảng mới mà quên cập nhật tài liệu sẽ bị phát hiện. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
