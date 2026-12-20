# Phân vùng 1 — Parent (Tổng quan, Ghép đôi & Điều khiển): Happy Cases & Demo (`PAR-OV-01`..`08`)

> **Phân vùng:** **Bắt buộc chạy khi Demo / Quay clip Báo cáo Đồ án** · **Số lượng:** `8 / 10` test case tối đa  
> **Xem tiếp Phân vùng 2 (Edge Cases — Có thể Skip):** [tc_parent_overview_02_edge_cases.md](./tc_parent_overview_02_edge_cases.md)  
> **URL giao diện:** `http://localhost:5173` · **API:** `/children/overview`, `/children`, `/enroll/*`, `/commands/*`, `/devices/alerts/*`

## Tài khoản kiểm thử mẫu

| Vai trò | Email (User) | Mật khẩu (Password) | Ghi chú |
| --- | --- | --- | --- |
| Phụ huynh chính | `phuhuynh.demo@example.com` | `DemoPassword123!` | Tài khoản mẫu có sẵn **Bé An** |
| Phụ huynh đối chứng IDOR | `bundle.parent@example.com` | *(Hoặc tài khoản phụ tự tạo)* | Dùng trong Phân vùng 2 để test cô lập gia đình |

---

### PAR-OV-01 — Xem trang Tổng quan gia đình & Trạng thái thiết bị trực tuyến

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-01` |
| **Tiêu đề / Tóm tắt** | Phụ huynh xem danh sách hồ sơ trẻ, trạng thái máy Online/Offline và số yêu cầu chờ |
| **Điều kiện tiên quyết** | - Đã đăng nhập Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`). |
| **Dữ liệu kiểm thử** | - **Email:** `phuhuynh.demo@example.com`<br>- **Password:** `DemoPassword123!` |
| **Các bước thực hiện** | 1. Mở trang **Tổng quan** (`OverviewPage`) sau khi đăng nhập.<br>2. Quan sát thẻ của **Bé An** và danh sách thiết bị gắn kèm. |
| **Kết quả mong đợi** | - `GET /children/overview` trả `HTTP 200` gồm `children`, `pending_requests_count`, `alerts`.<br>- Hiển thị tên trẻ, nhóm tuổi, thiết bị kèm chấm **`Trực tuyến`** (nếu Agent có heartbeat trong `≤ 120s`) hoặc **`Ngoại tuyến`**. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-OV-02 — Thêm hồ sơ trẻ mới trên Trang Tổng quan (`POST /children`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-02` |
| **Tiêu đề / Tóm tắt** | Phụ huynh tự tạo thêm một hồ sơ trẻ (`6-11` hoặc `12-15`) ngay trong gia đình |
| **Điều kiện tiên quyết** | - Đang ở trang **Tổng quan** (`phuhuynh.demo@example.com` / `DemoPassword123!`). |
| **Dữ liệu kiểm thử** | - **Tên trẻ:** `Bé Minh`<br>- **Nhóm tuổi:** `6-11` |
| **Các bước thực hiện** | 1. Cuộn xuống khung **Thêm hồ sơ trẻ** ở cuối trang **Tổng quan**.<br>2. Nhập tên `Bé Minh`, chọn nhóm tuổi `6-11` → bấm **Thêm trẻ**. |
| **Kết quả mong đợi** | - `POST /children` trả `HTTP 201`, tên trẻ mã hóa AES-256-GCM trong DB và ghi `AuditLog` (`create_child`).<br>- Thẻ **Bé Minh** xuất hiện ngay trong danh sách trẻ của phụ huynh. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-OV-03 — Đồng thuận Nghị định 13/2023, Tạo mã ghép đôi 8 ký tự & Tải Bộ cài `.zip`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-03` |
| **Tiêu đề / Tóm tắt** | Tick xác nhận đồng thuận pháp lý, sinh mã ghép đôi 8 ký tự và tải `OpenGuardKids-Agent-Setup.zip` |
| **Điều kiện tiên quyết** | - Đang ở trang **Tổng quan** (`phuhuynh.demo@example.com` / `DemoPassword123!`).<br>- Đã xác định `<HOST_VETH_IP>` của Windows Host (ví dụ `172.20.160.1`). |
| **Dữ liệu kiểm thử** | - **Đồng thuận:** Tick checkbox *"Tôi là cha mẹ/người giám hộ..."*<br>- **IP Server:** `<HOST_VETH_IP>` (ví dụ `172.20.160.1`) |
| **Các bước thực hiện** | 1. Tick checkbox đồng thuận Nghị định 13/2023 trên thẻ **Bé An**.<br>2. Bấm **+ Tạo mã ghép đôi** (`POST /enroll/create-code`).<br>3. Nhập IP Server `<HOST_VETH_IP>` → bấm **⬇ Tải Bộ cài Agent (.zip)** (`GET /enroll/agent-bundle`). |
| **Kết quả mong đợi** | - Sinh ra mã 8 ký tự (bỏ `0/O/1/I`, có đồng hồ đếm ngược 10 phút), lưu bằng chứng `parent_consent_confirmed=True` trong DB.<br>- Tải về file `OpenGuardKids-Agent-Setup.zip` chứa `OGKAgent.exe`, `OGKAgentTray.exe`, `setup.bat`, `certs/ca.crt`, `certs/server.crt`, `agent_bootstrap.json` cấu hình đúng IP Server. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-OV-04 — Cài đặt & Ghép đôi Agent trên Hyper-V VM (`setup.bat` → Trực tuyến)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-04` |
| **Tiêu đề / Tóm tắt** | Giải nén gói `.zip` trong VM, chạy `setup.bat` nhập mã 8 ký tự để thiết bị lên trạng thái Trực tuyến |
| **Điều kiện tiên quyết** | - Đã tải `OpenGuardKids-Agent-Setup.zip` từ `PAR-OV-03` và mã 8 ký tự còn hạn.<br>- Máy ảo Hyper-V VM kết nối được `<HOST_VETH_IP>:8443`. |
| **Dữ liệu kiểm thử** | - **Mã ghép đôi:** Mã 8 ký tự vừa tạo ở `PAR-OV-03` |
| **Các bước thực hiện** | 1. Giải nén file `.zip` trên VM (ví dụ `C:\OpenGuardKids\`).<br>2. Chuột phải `setup.bat` → **Run as administrator** → nhập mã 8 ký tự.<br>3. Đợi script cài `OGKAgent` + mở `OGKAgentTray.exe`, rồi bấm F5 trên Web Phụ huynh. |
| **Kết quả mong đợi** | - Agent enroll qua TLS 1.2+ + Certificate Pinning, mã hóa token bằng DPAPI, cài Windows Service `OGKAgent` và hiện icon khay `OGKAgentTray`.<br>- Trên Web **Tổng quan** hiện thiết bị mới của Bé An với chấm xanh **`Trực tuyến`**. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-OV-05 — Gửi lệnh khẩn cấp "Khóa ngay" qua WebSocket (`< 5s`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-05` |
| **Tiêu đề / Tóm tắt** | Phụ huynh bấm Khóa ngay trên Web, máy trẻ khóa màn hình trong vòng dưới 5 giây |
| **Điều kiện tiên quyết** | - Thiết bị trên VM đang ở trạng thái **`Trực tuyến`** và WebSocket `wss://.../commands/ws/{device_id}` đã kết nối. |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!`<br>- **Lệnh:** `lock_now` |
| **Các bước thực hiện** | 1. Trên thẻ thiết bị đang trực tuyến của Bé An, bấm nút **Khóa ngay** (`POST /commands/send/{id}`).<br>2. Quan sát màn hình Hyper-V VM trong vòng `5` giây. |
| **Kết quả mong đợi** | - `POST /commands/send/{id}` trả `HTTP 200` (`delivered_realtime: true`), ghi `AuditLog` (`action="lock_now"`).<br>- Trong `< 5s`, Tray UI gọi `LockWorkStation()` khóa màn hình Windows trên VM. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-OV-06 — Gửi lệnh khẩn "Mở khóa" & "+15 phút" từ xa (`< 5s`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-06` |
| **Tiêu đề / Tóm tắt** | Phụ huynh mở khóa từ xa hoặc thưởng nóng +15 phút ngay lập tức cho thiết bị trẻ |
| **Điều kiện tiên quyết** | - Thiết bị đang trực tuyến (vừa khóa ở `PAR-OV-05` hoặc đang dùng bình thường). |
| **Dữ liệu kiểm thử** | - **Lệnh 1:** `unlock` (**Mở khóa**)<br>- **Lệnh 2:** `add_minutes` (`15` phút — **+15 phút**) |
| **Các bước thực hiện** | 1. Trên thẻ thiết bị ở **Tổng quan**, bấm **Mở khóa**.<br>2. Đăng nhập lại màn hình Windows VM, kiểm tra thông báo/trạng thái.<br>3. Bấm tiếp nút **+15 phút** trên Web → xem số phút còn lại trên Tray của VM. |
| **Kết quả mong đợi** | - Lệnh `unlock` mở khóa trạng thái trên Agent (cấp cửa sổ mở khóa tạm).<br>- Lệnh `add_minutes` cộng ngay `+15` phút vào quota hôm nay, Tray hiện toast thông báo thân thiện NT4 cho trẻ. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-OV-07 — Xem & Xác nhận "Đã hiểu" Cảnh báo Thiết bị (`DeviceAlert`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-07` |
| **Tiêu đề / Tóm tắt** | Banner cảnh báo đỏ hiện trên Web khi tắt dịch vụ / tua đồng hồ / user là Admin và biến mất sau khi bấm Đã hiểu |
| **Điều kiện tiên quyết** | - Trên VM thử dừng Windows Service `OGKAgent` trong `services.msc` (hoặc gửi cờ cảnh báo từ Agent). |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!` |
| **Các bước thực hiện** | 1. Mở `services.msc` trên VM → chuột phải `OGKAgent` → chọn **Stop**.<br>2. Quan sát đầu trang Web Phụ huynh (poll mỗi `5s`) hiện banner cảnh báo đỏ (`service_manager_stop`).<br>3. Bấm nút **Đã hiểu** (`POST /devices/alerts/{id}/ack`). |
| **Kết quả mong đợi** | - Ngay khi stop service, banner đỏ hiển thị rõ tên bé, tên máy và nội dung cảnh báo.<br>- Bấm **Đã hiểu** → DB đánh dấu `acknowledged = True` và banner biến mất không hiện lại khi F5. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-OV-08 — Xóa thiết bị (`Revoke`) & Agent tự gỡ cài đặt sạch sẽ trên VM

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-OV-08` |
| **Tiêu đề / Tóm tắt** | Phụ huynh bấm Xóa máy trên Web → thu hồi toàn bộ token & Agent trên VM tự động gỡ bỏ hoàn toàn |
| **Điều kiện tiên quyết** | - Thiết bị đang ghép đôi trên VM và đang chạy `OGKAgent`. |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!` |
| **Các bước thực hiện** | 1. Trên thẻ thiết bị ở **Tổng quan**, bấm **Xóa máy** (`POST /enroll/revoke/{device_id}`) → xác nhận.<br>2. Đợi chu kỳ Heartbeat tiếp theo (`≤ 20–30s`) trên VM và kiểm tra `services.msc` + khay hệ thống. |
| **Kết quả mong đợi** | - Web đánh dấu `is_active = False`, thu hồi RefreshToken; thiết bị biến mất khỏi thẻ của Bé An.<br>- Agent nhận `HTTP 401` + header `X-Device-Revoked: 1`, tự mở khóa (nếu đang khóa), khôi phục DNS/Firewall, xóa dữ liệu cục bộ và gỡ sạch Service `OGKAgent` + `OGKAgentTray`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
