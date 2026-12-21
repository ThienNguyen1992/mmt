# Phân vùng 2 — Agent Self-Protection (Tự bảo vệ & Gỡ): Edge Cases (`AG-PROT-EDGE-01`..`05`)

> **Phân vùng:** **Chi tiết / Biên sâu — Có thể Skip khi demo nhanh; chạy đối chiếu khi Thầy hỏi kỹ** · **Số lượng:** `5 / 10` test case tối đa  
> **Xem Phân vùng 1 (Happy Cases & Demo):** [tc_agent_self_protection_01.md](./tc_agent_self_protection_01.md)

## Thông tin tham chiếu

| Thành phần | Giá trị / Lệnh | Ghi chú |
| --- | --- | --- |
| Windows Service | `OGKAgent` | SCM Recovery 3 lần |
| IPC Loopback | `http://127.0.0.1:17321` | Yêu cầu header `X-IPC-Token` khớp `ipc_token.txt` |

---

### AG-PROT-EDGE-01 — Dừng `OGKAgent` từ `services.msc` báo cảnh báo tức thì (`service_manager_stop`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-PROT-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Khi ai đó vào Services dừng `OGKAgent` bình thường (khác kill), Service kịp gửi lý do `service_manager_stop` trước khi tắt |
| **Điều kiện tiên quyết** | - `OGKAgent` đang chạy và kết nối được tới Server. |
| **Dữ liệu kiểm thử** | - Thao tác **Stop** trong `services.msc` trên VM *(tham chiếu thêm `PAR-OV-07`)* |
| **Các bước thực hiện** | 1. Mở `services.msc` trên VM → chuột phải `OGKAgent` → chọn **Stop**.<br>2. Kiểm tra log `agent.log` và banner trên Web Phụ huynh. |
| **Kết quả mong đợi** | - `SvcStop()` gửi ngay `POST /policy/disconnect/{device_id}` với `reason="service_manager_stop"`, đồng thời khôi phục DNS và dọn rule Firewall an toàn trước khi dừng. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-PROT-EDGE-02 — Kill `OGKAgent.exe` liên tiếp quá `3` lần (`max_restarts_exceeded`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-PROT-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Kiểm tra bộ đếm restart bất thường trong `windows_service.py`: quá 3 lần kill liên tiếp sẽ báo động `max_restarts_exceeded` |
| **Điều kiện tiên quyết** | - Service `OGKAgent` đang chạy trên VM (hoặc kiểm chứng logic qua `pytest tests/test_ogk034_windows_service.py`). |
| **Dữ liệu kiểm thử** | - Kill `OGKAgent.exe` lặp lại 4 lần trong cửa sổ theo dõi (`MAX_AUTO_RESTARTS = 3`) |
| **Các bước thực hiện** | 1. Dùng `taskkill /F` tắt `OGKAgent.exe` và đợi SCM bật lại đủ **4 lần** liên tiếp.<br>2. Kiểm tra cảnh báo gửi lên Server / Web Phụ huynh. |
| **Kết quả mong đợi** | - Khi vượt ngưỡng 3 lần tự bật lại bất thường, Agent báo `POST /policy/disconnect/{id}` với `reason="max_restarts_exceeded"` để phụ huynh nhận banner cảnh báo đỏ. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-PROT-EDGE-03 — Tài khoản Standard User không bị báo nhầm cảnh báo `child_account_is_admin`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-PROT-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Khi trẻ dùng đúng tài khoản Standard User (không có SID `S-1-5-32-544`), Agent không phát cảnh báo Admin giả |
| **Điều kiện tiên quyết** | - Đăng nhập VM bằng một tài khoản Windows thuộc nhóm `Users` (Standard User), không thuộc `Administrators`. |
| **Dữ liệu kiểm thử** | - `whoami /groups` trên phiên Standard User không chứa `S-1-5-32-544` |
| **Các bước thực hiện** | 1. Đăng nhập tài khoản Standard User trên VM (Tray UI tự chạy trong User Session).<br>2. Đợi 20s cho Heartbeat chạy → kiểm tra Web Phụ huynh (`alerts`). |
| **Kết quả mong đợi** | - `is_child_account_admin()` trả về `False`; Heartbeat không gắn cờ `child_account_is_admin`, Web không hiện cảnh báo giả.<br>- **Kể cả khi cài bằng quyền admin của bố mẹ:** chạy `setup.bat` bằng *Run as administrator* + nhập mật khẩu tài khoản admin trong lúc trẻ đang đăng nhập tài khoản thường → Tray khởi chạy mang danh admin nhưng cờ vẫn tính theo tài khoản của trẻ nên **không** có cảnh báo.<br>- Test tự động: `openguard-agent: pytest tests/test_account_check_session_user.py`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-PROT-EDGE-04 — Xoay vòng `X-IPC-Token` & Từ chối gọi IPC trái phép (`127.0.0.1:17321`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-PROT-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Token IPC tự xoay vòng mỗi khi Service khởi động; mọi request không có hoặc sai `X-IPC-Token` bị chặn |
| **Điều kiện tiên quyết** | - Service `OGKAgent` đang chạy và lắng nghe `127.0.0.1:17321`. |
| **Dữ liệu kiểm thử** | - **PowerShell:** `Invoke-WebRequest http://127.0.0.1:17321/status -Headers @{"X-IPC-Token"="wrong"}` |
| **Các bước thực hiện** | 1. Gọi `http://127.0.0.1:17321/status` thiếu header hoặc sai `X-IPC-Token`.<br>2. Ghi nhận nội dung `C:\ProgramData\OpenGuardKids\ipc\ipc_token.txt`, khởi động lại Service `OGKAgent` và đọc lại file này. |
| **Kết quả mong đợi** | - Bước 1: IPCServer kiểm tra bằng `hmac.compare_digest` và trả lỗi từ chối (`401`/`403`).<br>- Bước 2: `ipc_token.txt` được sinh lại giá trị ngẫu nhiên mới sau mỗi lần restart Service. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-PROT-EDGE-05 — Bị *Xóa máy (`Revoke`)* khi VM đang Ngoại tuyến → Tự gỡ khi có mạng lại

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-PROT-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Nếu phụ huynh xóa máy lúc VM mất mạng, ngay khi VM nối mạng lại và Heartbeat gặp `401 + X-Device-Revoked: 1` thì vẫn tự gỡ |
| **Điều kiện tiên quyết** | - Ngắt mạng Hyper-V VM → trên Web bấm **Xóa máy** đối với thiết bị đó. |
| **Dữ liệu kiểm thử** | - Ngắt rồi bật lại card mạng trên VM |
| **Các bước thực hiện** | 1. Tắt card mạng VM, thực hiện Xóa máy trên Web.<br>2. Bật lại card mạng VM và đợi 20–30 giây. |
| **Kết quả mong đợi** | - Khi Heartbeat/Sync đầu tiên chạm Server, Server trả `HTTP 401` kèm header `X-Device-Revoked: 1` → Agent kích hoạt `handle_device_removed()` tự gỡ sạch Service, Tray và cấu hình như `AG-PROT-04`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |
