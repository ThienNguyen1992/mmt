# Phân vùng 1 — Agent Install (VM & Cài đặt): Happy Cases & Demo (`AG-INS-01`..`06`)

> **Phân vùng:** **Bắt buộc chạy khi Demo / Quay clip Báo cáo Đồ án** · **Số lượng:** `6 / 10` test case tối đa  
> **Xem tiếp Phân vùng 2 (Edge Cases — Có thể Skip):** [tc_agent_install_02_edge_cases.md](./tc_agent_install_02_edge_cases.md)  
> **Lưu ý phân ranh giới:** Thao tác tạo mã/tải `.zip` trên Web đã nằm ở `parent/` ([PAR-OV-03/04](./../parent/tc_parent_overview_01.md)); mục này kiểm tra **môi trường Hyper-V VM và hiệu lực cài đặt bên trong máy trẻ**.

## Thông tin môi trường & tài khoản mẫu

| Thành phần | Giá trị mẫu | Ghi chú |
| --- | --- | --- |
| Windows Host IP (Default Switch) | `<HOST_VETH_IP>` (ví dụ `172.20.160.1`) | Xem bằng `ipconfig` trên Host |
| Web URL (truy cập từ VM) | `http://<HOST_VETH_IP>:5173` | Cổng `5173` & `8443` đã mở Firewall Host |
| Phụ huynh thao tác tải `.zip` | `phuhuynh.demo@example.com` / `DemoPassword123!` | Tài khoản mẫu |
| Thư mục giải nén trên VM | `C:\OpenGuardKids\` | Thư mục chứa `setup.bat`, `OGKAgent.exe`, `OGKAgentTray.exe` |
| Thư mục dữ liệu bảo vệ | `C:\ProgramData\OpenGuardKids\data\` & `...\ipc\` | Tạo tự động lúc cài đặt |

---

### AG-INS-01 — Kiểm tra tiền điều kiện kết nối mạng & bảo mật trên Hyper-V VM

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-INS-01` |
| **Tiêu đề / Tóm tắt** | Xác minh Hyper-V VM kết nối được tới Host `:8443`/`:5173`, đồng hồ đồng bộ và sẵn sàng chạy `setup.bat` |
| **Điều kiện tiên quyết** | - Server (`:8443`) và React Web (`:5173`) đang chạy trên Windows Host.<br>- Hyper-V VM đã bật và nối mạng Default Switch. |
| **Dữ liệu kiểm thử** | - **Host IP:** `<HOST_VETH_IP>` (ví dụ `172.20.160.1`) |
| **Các bước thực hiện** | 1. Mở PowerShell trong Hyper-V VM, kiểm tra `Test-NetConnection <HOST_VETH_IP> -Port 8443` và `-Port 5173`.<br>2. Mở trình duyệt trong VM truy cập `http://<HOST_VETH_IP>:5173`.<br>3. Kiểm tra đồng hồ hệ thống VM khớp với Host (tránh lỗi xác thực TLS/TOTP). |
| **Kết quả mong đợi** | - `TcpTestSucceeded : True` ở cả cổng `8443` và `5173`.<br>- Trình duyệt trong VM hiển thị giao diện Đăng nhập OpenGuard Kids bình thường. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-INS-02 — Tải `.zip`, giải nén & chạy `setup.bat` (Admin) nhập mã ghép đôi 8 ký tự

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-INS-02` |
| **Tiêu đề / Tóm tắt** | Trên Hyper-V VM tải `OpenGuardKids-Agent-Setup.zip`, giải nén vào `C:\OpenGuardKids\` và cài đặt thành công bằng `setup.bat` |
| **Điều kiện tiên quyết** | - Đạt `AG-INS-01`.<br>- Trên Web đã có mã ghép đôi 8 ký tự còn hạn *(tham chiếu `PAR-OV-03`)*. |
| **Dữ liệu kiểm thử** | - **Tài khoản tải gói:** `phuhuynh.demo@example.com` / `DemoPassword123!`<br>- **Mã ghép đôi:** 8 ký tự vừa tạo trên Web |
| **Các bước thực hiện** | 1. Từ trình duyệt trong VM vào `http://<HOST_VETH_IP>:5173`, đăng nhập, nhập `<HOST_VETH_IP>` và tải `OpenGuardKids-Agent-Setup.zip`.<br>2. Giải nén toàn bộ file vào `C:\OpenGuardKids\`.<br>3. Chuột phải `setup.bat` → **Run as administrator** *(nếu SmartScreen hiện cảnh báo, bấm More info → Run anyway)*.<br>4. Nhập mã ghép đôi 8 ký tự khi được hỏi → chờ hoàn tất. |
| **Kết quả mong đợi** | - `setup.bat` chạy trơn tru qua các bước: dọn bản cũ → enroll → siết quyền ACL → cài Windows Service `OGKAgent` → mở `OGKAgentTray.exe`.<br>- Không cần cài Python hay thư viện ngoài trên máy ảo. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-INS-03 — Xác minh TLS Pinning & Lưu Token mã hóa Windows DPAPI (`agent_config.json`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-INS-03` |
| **Tiêu đề / Tóm tắt** | Kiểm tra Agent đã ghim chứng chỉ SHA-256 và mã hóa toàn bộ token bí mật bằng Windows DPAPI trên ổ đĩa |
| **Điều kiện tiên quyết** | - Đã cài xong ở `AG-INS-02`. |
| **Dữ liệu kiểm thử** | - **File cấu hình:** `C:\ProgramData\OpenGuardKids\data\agent_config.json`<br>- **File log:** `C:\ProgramData\OpenGuardKids\data\logs\agent.log` |
| **Các bước thực hiện** | 1. Mở PowerShell/Notepad bằng quyền **Administrator** đọc file `C:\ProgramData\OpenGuardKids\data\agent_config.json`.<br>2. Kiểm tra nội dung `agent.log` đoạn bắt đầu enroll. |
| **Kết quả mong đợi** | - Trong `agent_config.json` **không lộ** chuỗi plaintext `access_token` / `refresh_token`, chỉ lưu dạng mã hóa DPAPI (`access_token_enc`, `refresh_token_enc` bắt đầu bằng `AQAA...`).<br>- Có đầy đủ `device_id`, `child_id`, `policy_public_key_pem`, đường dẫn `certs\ca.crt` và `certs\server.crt`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-INS-04 — Xác minh Phân quyền NTFS ACL tách biệt `DATA_DIR` và `IPC_DIR`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-INS-04` |
| **Tiêu đề / Tóm tắt** | Đảm bảo người dùng chuẩn (Standard User) không đọc/sửa được `DATA_DIR`, nhưng đọc được `ipc_token.txt` trong `IPC_DIR` |
| **Điều kiện tiên quyết** | - Đã chạy `setup.bat` (`--setup-acl` đã thực thi). |
| **Dữ liệu kiểm thử** | - **Lệnh kiểm tra:** `icacls C:\ProgramData\OpenGuardKids\data` và `icacls C:\ProgramData\OpenGuardKids\ipc` |
| **Các bước thực hiện** | 1. Mở CMD/PowerShell Admin chạy `icacls C:\ProgramData\OpenGuardKids\data` và `icacls C:\ProgramData\OpenGuardKids\ipc`.<br>2. Kiểm tra thư mục `ipc` có file `ipc_token.txt`. |
| **Kết quả mong đợi** | - `DATA_DIR` đã tắt kế thừa quyền và chỉ cấp quyền `Full` cho `NT AUTHORITY\SYSTEM` và `BUILTIN\Administrators`.<br>- `IPC_DIR` cho phép `BUILTIN\Users` quyền **Read-Only** để Tray UI (Session 1) đọc `ipc_token.txt` gọi sang Service. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-INS-05 — Xác minh Service `OGKAgent` (`LocalSystem`), `OGKAgentTray.exe` & Online trên Web

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-INS-05` |
| **Tiêu đề / Tóm tắt** | Kiểm tra Service nền Session 0 đang `Running`, Tray UI hiện ở khay hệ thống Session 1 và Web báo Trực tuyến |
| **Điều kiện tiên quyết** | - Đã hoàn tất `AG-INS-02`. |
| **Dữ liệu kiểm thử** | - **Lệnh kiểm tra:** `sc query OGKAgent`, Task Manager / Khay hệ thống |
| **Các bước thực hiện** | 1. Mở `services.msc` (hoặc chạy `sc query OGKAgent`) trên VM kiểm tra trạng thái Service `OGKAgent`.<br>2. Kiểm tra góc phải dưới khay hệ thống (System Tray) thấy icon chiếc khiên chấm xanh ngọc của `OGKAgentTray.exe`.<br>3. Kiểm tra trang **Tổng quan** trên Web *(tham chiếu `PAR-OV-04`)*. |
| **Kết quả mong đợi** | - `OGKAgent` ở trạng thái `RUNNING`, `Startup Type = Automatic`, chạy dưới `LocalSystem`.<br>- Tray hiển thị toast khởi động *"🛡️ OpenGuard Kids đang bảo vệ máy tính này cho em!"*.<br>- Web hiển thị thiết bị **`Trực tuyến`**. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-INS-06 — Khởi động lại VM (Reboot): Service lên trước login & Tray tự lên sau login

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-INS-06` |
| **Tiêu đề / Tóm tắt** | Sau khi khởi động lại Windows trên VM, hệ thống bảo vệ vẫn tự vận hành liên tục không cần chạy lại `setup.bat` |
| **Điều kiện tiên quyết** | - Đã cài xong ở `AG-INS-05`. |
| **Dữ liệu kiểm thử** | - Thao tác **Restart** Windows trong Hyper-V VM |
| **Các bước thực hiện** | 1. Thực hiện **Restart** lại Hyper-V VM.<br>2. Đăng nhập lại vào tài khoản Windows của trẻ trên VM.<br>3. Đợi 10–15 giây, kiểm tra `sc query OGKAgent`, icon khay hệ thống và trạng thái **Trực tuyến** trên Web. |
| **Kết quả mong đợi** | - Windows Service `OGKAgent` tự khởi chạy ở Session 0 trước cả khi user đăng nhập.<br>- Ngay sau khi vào Desktop, `OGKAgentTray.exe` tự khởi động ở Session 1 (qua Registry/Task Scheduler).<br>- DNS Proxy, Firewall và đếm giờ hoạt động bình thường trở lại, Web hiện **`Trực tuyến`**. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
