# Phân vùng 1 — Agent Tray UI (Khay hệ thống & Minh bạch): Happy Cases & Demo (`AG-TRAY-01`..`06`)

> **Phân vùng:** **Bắt buộc chạy khi Demo / Quay clip Báo cáo Đồ án** · **Số lượng:** `6 / 10` test case tối đa  
> **Xem tiếp Phân vùng 2 (Edge Cases — Có thể Skip):** [tc_agent_tray_ui_02_edge_cases.md](./tc_agent_tray_ui_02_edge_cases.md)  
> **Lưu ý phân ranh giới:** Luồng duyệt đơn trên Web đã nằm ở `parent/` ([PAR-POL-06/07](./../parent/tc_parent_policy_01.md)); mục này kiểm tra **giao diện `OGKAgentTray.exe` và tương tác của trẻ trên máy VM**.

## Thông tin môi trường kiểm thử

| Thành phần | Giá trị / Chi tiết | Ghi chú |
| --- | --- | --- |
| Tiến trình | `OGKAgentTray.exe` (Session 1) | Chạy cạnh đồng hồ Windows (System Tray) |
| Kênh IPC nội bộ | `http://127.0.0.1:17321` | Xác thực qua `X-IPC-Token` |
| Chu kỳ cập nhật đồng hồ | Mỗi `1 giây` (`TRAY_VISUAL_REFRESH_EVERY = 1`) | Hiển thị chi tiết đến từng giây (`format_seconds`) |

---

### AG-TRAY-01 — Menu 5 mục minh bạch & Không có nút Thoát (`NT1`/`F5`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-TRAY-01` |
| **Tiêu đề / Tóm tắt** | Kiểm tra biểu tượng khay hệ thống hiển thị công khai và menu chuột phải tuyệt đối không có nút Thoát/Quit |
| **Điều kiện tiên quyết** | - `OGKAgentTray.exe` đang chạy ở khay hệ thống trên VM. |
| **Dữ liệu kiểm thử** | - Nhấp chuột phải vào icon chiếc khiên OpenGuard Kids trên khay hệ thống |
| **Các bước thực hiện** | 1. Nhấp vào mũi tên mở rộng khay hệ thống (hoặc tìm ngay góc phải dưới thanh Taskbar VM).<br>2. Nhấp chuột phải lên biểu tượng chiếc khiên OpenGuard Kids để mở menu. |
| **Kết quả mong đợi** | - Hiển thị đúng **5 mục tiếng Việt**:<br>  1. `Hôm nay em đã dùng gì?`<br>  2. `Xem chi tiết trên trình duyệt`<br>  3. `Xin thêm 15 phút`<br>  4. `Báo trang bị chặn nhầm`<br>  5. `Kiểm tra kết nối mạng`<br>- **Tuyệt đối không có** nút `Thoát`, `Quit`, `Exit` hay `Tạm dừng`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-TRAY-02 — Tooltip đếm lùi từng giây & Đổi màu chấm trạng thái Icon

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-TRAY-02` |
| **Tiêu đề / Tóm tắt** | Rê chuột lên icon Tray thấy đồng hồ chạy từng giây (`Còn X phút Y giây`) và icon đổi màu xanh/vàng/đỏ đúng trạng thái |
| **Điều kiện tiên quyết** | - `OGKAgentTray.exe` đang chạy và kết nối Service `OGKAgent`. |
| **Dữ liệu kiểm thử** | - Đặt hạn mức `15` phút rồi quan sát khi còn `> 10` phút, khi xuống `<= 10` phút, khi ngắt mạng và khi khóa |
| **Các bước thực hiện** | 1. Rê chuột lên icon Tray trên VM khi còn `> 10` phút.<br>2. Giữ chuột / rê lại sau vài giây kiểm tra số giây giảm dần (`format_seconds`).<br>3. Khi còn `<= 10` phút hoặc khi máy đang khóa, quan sát màu chấm ở góc dưới phải chiếc khiên. |
| **Kết quả mong đợi** | - Tooltip cập nhật từng giây (`OpenGuard Kids — Đang bảo vệ · Còn 14 phút 52 giây` → `...51 giây`).<br>- Còn `> 10p` + online: chấm **Xanh ngọc** (`healthy`).<br>- Còn `<= 10p` hoặc mất mạng: chấm **Vàng hổ phách** (`OpenGuard Kids — Sắp hết giờ! Còn ...` / `Mất mạng · Còn ...`).<br>- Khi đang khóa: chấm **Đỏ** (`OpenGuard Kids — Máy đang tạm khóa`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-TRAY-03 — Cửa sổ "Hôm nay em đã dùng gì?" tự cập nhật đồng hồ mỗi `1 giây`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-TRAY-03` |
| **Tiêu đề / Tóm tắt** | Mở Mini Dashboard trên máy trẻ thấy thanh tiến trình, emoji app thân thiện và dòng `Đã dùng ... · Còn ...` chạy từng giây |
| **Điều kiện tiên quyết** | - `OGKAgentTray.exe` đang chạy trên VM. |
| **Dữ liệu kiểm thử** | - Chọn mục **`Hôm nay em đã dùng gì?`** trên menu Tray (hoặc double-click icon) |
| **Các bước thực hiện** | 1. Mở menu Tray → bấm **`Hôm nay em đã dùng gì?`**.<br>2. Quan sát dòng đồng hồ `🔋 Đã dùng ... · Còn ...` trong `5–10 giây` và danh sách app/web bên dưới. |
| **Kết quả mong đợi** | - Cửa sổ Tkinter mở ra mượt mà, dòng `🔋 Đã dùng <X giây/phút> · Còn <Y phút Z giây>` **chạy đều từng giây** (`_tick_clock` `1000ms`), không giật lag UI.<br>- Danh sách app, tên miền và lịch sử đổi luật bên dưới tự làm mới mỗi `5s`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-TRAY-04 — Mở trang Minh bạch trên Trình duyệt (`/transparency`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-TRAY-04` |
| **Tiêu đề / Tóm tắt** | Chọn "Xem chi tiết trên trình duyệt" mở đúng trang HTML cục bộ `127.0.0.1:17321/transparency` kèm emoji thân thiện |
| **Điều kiện tiên quyết** | - `OGKAgent` và `OGKAgentTray.exe` đang chạy trên VM. |
| **Dữ liệu kiểm thử** | - Chọn mục **`Xem chi tiết trên trình duyệt`** |
| **Các bước thực hiện** | 1. Chuột phải icon Tray → bấm **`Xem chi tiết trên trình duyệt`**.<br>2. Kiểm tra nội dung hiển thị trên trình duyệt mặc định của VM. |
| **Kết quả mong đợi** | - Trình duyệt mở `http://127.0.0.1:17321/transparency?token=<ipc_token>` hiển thị báo cáo thân thiện có emoji theo nhóm app (💻, 🌐, 🎮...), số phút còn lại và lịch sử bố mẹ đổi luật (`policy_history`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-TRAY-05 — Popup Toast Minh bạch **NT4** kèm nút "Báo trang bị chặn nhầm"

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-TRAY-05` |
| **Tiêu đề / Tóm tắt** | Khi bị chặn app hoặc chặn web, Tray hiện popup giải thích rõ lý do + quy tắc nào chặn (NT4), không im lặng |
| **Điều kiện tiên quyết** | - Trên VM đang chặn 1 trang web (ví dụ `tiktok.com`) hoặc 1 app (ví dụ `game.exe`). |
| **Dữ liệu kiểm thử** | - Mở `https://tiktok.com` trên trình duyệt VM hoặc mở app bị chặn |
| **Các bước thực hiện** | 1. Mở trang web bị chặn `tiktok.com` trên VM.<br>2. Quan sát góc phải dưới màn hình VM trong 1–2 giây.<br>3. Làm tương tự khi mở 1 ứng dụng bị chặn. |
| **Kết quả mong đợi** | - `NotificationPoller` lấy thông báo từ `/notifications` và bật Toast góc phải dưới giải thích tiếng Việt rõ ràng (NT4), ví dụ *"Mạng xã hội đang bị hạn chế"* hoặc tên app bị chặn.<br>- Riêng toast chặn tên miền có sẵn nút để trẻ bấm gửi báo chặn nhầm ngay. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-TRAY-06 — Gửi đơn "Xin thêm 15 phút", "Báo trang bị chặn nhầm" & "Kiểm tra kết nối mạng"

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-TRAY-06` |
| **Tiêu đề / Tóm tắt** | Trẻ gửi yêu cầu lên phụ huynh từ Tray (NT3) và chạy công cụ chẩn đoán kết nối mạng |
| **Điều kiện tiên quyết** | - VM đang trực tuyến với Server (`phuhuynh.demo@example.com` đang mở sẵn để xem đơn). |
| **Dữ liệu kiểm thử** | - Menu Tray: **`Xin thêm 15 phút`**, **`Báo trang bị chặn nhầm`** (`hocmai.vn`), **`Kiểm tra kết nối mạng`** |
| **Các bước thực hiện** | 1. Mở menu Tray → bấm **`Xin thêm 15 phút`** → kiểm tra tab **Yêu cầu từ trẻ** trên Web *(xem tiếp `PAR-POL-06`)*.<br>2. Mở menu Tray → bấm **`Báo trang bị chặn nhầm`** → nhập `hocmai.vn` → gửi *(xem tiếp `PAR-POL-07`)*.<br>3. Mở menu Tray → bấm **`Kiểm tra kết nối mạng`**. |
| **Kết quả mong đợi** | - Bước 1 & 2: Tray gọi IPC `/request-extra-time` / `/report-wrong-block` đẩy sự kiện `unlock_request` lên Server, Web Phụ huynh nhận được đơn mới trong vài giây.<br>- Bước 3: Mở hộp thoại chẩn đoán `network_diag` hiển thị rõ kết quả ARP, Gateway, WAN (`8.8.8.8`), và kết nối TCP `:8443` tới Server. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
