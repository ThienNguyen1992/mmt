# Phân vùng 1 — Agent Self-Protection (Tự bảo vệ & Gỡ): Happy Cases & Demo (`AG-PROT-01`..`05`)

> **Phân vùng:** **Bắt buộc chạy khi Demo / Quay clip Báo cáo Đồ án** · **Số lượng:** `5 / 10` test case tối đa  
> **Xem tiếp Phân vùng 2 (Edge Cases — Có thể Skip):** [tc_agent_self_protection_02_edge_cases.md](./tc_agent_self_protection_02_edge_cases.md)  
> **Lưu ý phân ranh giới:** Thao tác bấm *Xóa máy* & *Đã hiểu* trên Web đã nằm ở `parent/` ([PAR-OV-07/08](./../parent/tc_parent_overview_01.md)); mục này kiểm tra **cơ chế tự bảo vệ và tự dọn dẹp bên trong máy trẻ Hyper-V VM**.

## Thông tin môi trường kiểm thử

| Thành phần | Giá trị / Lệnh | Ghi chú |
| --- | --- | --- |
| Windows Service | `OGKAgent` | Cấu hình SCM Recovery `restart/10000` (10 giây) tối đa 3 lần |
| Tray UI Process | `OGKAgentTray.exe` | Giám sát bởi `TrayWatchdog` (`HEARTBEAT_TIMEOUT_SEC = 30s`) |
| Phụ huynh trên Web | `phuhuynh.demo@example.com` / `DemoPassword123!` | Dùng để xem banner cảnh báo & bấm Xóa máy |

---

### AG-PROT-01 — Kill Service `OGKAgent.exe` trong Task Manager → Tự sống lại sau `10s`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-PROT-01` |
| **Tiêu đề / Tóm tắt** | Xác minh cấu hình SCM Recovery: khi tiến trình dịch vụ bị tắt đột ngột, Windows tự bật lại sau 10 giây |
| **Điều kiện tiên quyết** | - Service `OGKAgent` đang chạy (`RUNNING`) trên Hyper-V VM. |
| **Dữ liệu kiểm thử** | - Tiến trình `OGKAgent.exe` (Session 0) trong Task Manager Details |
| **Các bước thực hiện** | 1. Mở **Task Manager** (Admin) trên VM → tab **Details** → tìm tiến trình `OGKAgent.exe` (Session 0) → bấm **End task** (hoặc `taskkill /F /PID <pid>`).<br>2. Bấm đồng hồ đếm 10–15 giây và kiểm tra lại `sc query OGKAgent`. |
| **Kết quả mong đợi** | - Sau ~`10` giây, SCM tự động khởi chạy lại Service `OGKAgent` (`STATE: RUNNING`).<br>- Agent tiếp tục bảo vệ bình thường mà trẻ không tắt vĩnh viễn được bằng End task 1 lần. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-PROT-02 — `TrayWatchdog` (NT1/F5): Tắt `OGKAgentTray.exe` → Sau `30s` tự dừng giám sát

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-PROT-02` |
| **Tiêu đề / Tóm tắt** | Chứng minh không chạy ngầm lén lút: kill `OGKAgentTray.exe` bằng Task Manager hoặc `taskkill`, sau 30 giây Agent tự dừng áp đặt luật |
| **Điều kiện tiên quyết** | - Cả `OGKAgent` và `OGKAgentTray.exe` đang chạy bình thường trên VM.<br>- Đang có một luật chặn web hoặc chặn app (ví dụ chặn `tiktok.com` / `notepad.exe`). |
| **Dữ liệu kiểm thử** | - **Thao tác:** Mở **Task Manager → End task `OGKAgentTray.exe`** (hoặc chạy `taskkill /F /IM OGKAgentTray.exe`)<br>- **Log kiểm tra:** `C:\ProgramData\OpenGuardKids\data\logs\agent.log` |
| **Các bước thực hiện** | 1. Mở Task Manager trên VM (hoặc CMD) → End task tiến trình **`OGKAgentTray.exe`** để tắt biểu tượng khay hệ thống.<br>2. Đợi quá `30 giây` (`HEARTBEAT_TIMEOUT_SEC = 30`).<br>3. Đọc `agent.log` và thử mở lại app/domain từng bị chặn *(nhớ chạy lại `start_hidden.bat` sau khi test xong)*. |
| **Kết quả mong đợi** | - Quá `30s` không nhận `/tray/heartbeat`, `TrayWatchdog` ghi log mức **`CRITICAL`** và gọi `stop_enforcement_only()`.<br>- DNS Proxy / App Controller dừng chặn đúng theo cam kết minh bạch NT1/F5. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-PROT-03 — Phát hiện tài khoản Trẻ thuộc nhóm `Administrators` (`S-1-5-32-544`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-PROT-03` |
| **Tiêu đề / Tóm tắt** | Nếu trẻ đăng nhập Windows trên VM bằng tài khoản có quyền Admin, Tray báo lên Service để cảnh báo phụ huynh |
| **Điều kiện tiên quyết** | - Tài khoản Windows đang đăng nhập phiên làm việc (Session 1) trên VM thuộc nhóm `Administrators`. |
| **Dữ liệu kiểm thử** | - Kiểm tra bằng `whoami /groups` trên CMD VM thấy SID `S-1-5-32-544` |
| **Các bước thực hiện** | 1. Đăng nhập vào VM bằng user có quyền Admin (có chạy `OGKAgentTray.exe`).<br>2. Đợi `≤ 20s` chu kỳ Heartbeat tiếp theo.<br>3. Mở Web Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`) quan sát đầu trang. |
| **Kết quả mong đợi** | - `account_check.py` kiểm tra nhóm của **người đang đăng nhập trong phiên** (`is_child_account_admin()`, tra theo SID `S-1-5-32-544`, đọc lại mỗi 60s) và trả về `True`.<br>- Heartbeat đính kèm cờ `"child_account_is_admin"` → đầu trang Web hiện cảnh báo đỏ khuyến cáo phụ huynh chuyển tài khoản của trẻ về **Standard User**. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-PROT-04 — Tự gỡ cài đặt sạch sẽ trên VM khi bị Phụ huynh *Xóa máy*

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-PROT-04` |
| **Tiêu đề / Tóm tắt** | Kiểm tra trạng thái sạch sẽ bên trong VM sau khi phụ huynh bấm Xóa máy ở `PAR-OV-08` |
| **Điều kiện tiên quyết** | - Thực hiện xong thao tác bấm **Xóa máy** ở `PAR-OV-08` khi VM đang online. |
| **Dữ liệu kiểm thử** | - **Kiểm tra trên VM:** `sc query OGKAgent`, `ipconfig /all` (DNS), `netsh advfirewall firewall show rule name=all`, `dir "C:\Program Files\OpenGuardKids"`, `dir "C:\ProgramData\OpenGuardKids"` |
| **Các bước thực hiện** | 1. Đợi `≤ 30s` sau khi bấm **Xóa máy** trên Web.<br>2. Trên VM kiểm tra `sc query OGKAgent`, khay hệ thống, DNS card mạng và rule `OpenGuardKids_*` trên Windows Firewall.<br>3. Đợi thêm tối đa ~30s (Agent thử xóa lại khi file `.exe` còn bị khóa) rồi kiểm tra hai thư mục `C:\Program Files\OpenGuardKids` và `C:\ProgramData\OpenGuardKids`.<br>4. Trên Web mở báo cáo của trẻ: danh sách web/app của máy vừa xóa. |
| **Kết quả mong đợi** | - Agent tự chạy `handle_device_removed()` → mở khóa nếu đang khóa, khôi phục DNS gốc, xóa toàn bộ rule Firewall `OpenGuardKids_*`, xóa dữ liệu cục bộ, dừng Tray và gỡ hoàn toàn Service `OGKAgent` (`sc query OGKAgent` báo không tồn tại) + cấu hình tự khởi động.<br>- Cả hai thư mục `C:\Program Files\OpenGuardKids` **và** `C:\ProgramData\OpenGuardKids` (DB sự kiện, cấu hình, log) đều không còn tồn tại.<br>- Server xóa lịch sử web/app của đúng máy đó (các máy khác của trẻ giữ nguyên); Audit log `revoke_device` ghi số sự kiện đã xóa. Cài lại bằng mã mới thì Tray và báo cáo đều trắng như ban đầu.<br>- Test tự động: `openguard-agent: pytest tests/test_ogk034_windows_service.py`, `openguard-server: pytest tests/test_revoke_wipes_device_history.py`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-PROT-05 — Khởi động lại nhanh bằng `start_hidden.bat` & Gỡ thủ công bằng `uninstall.bat`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-PROT-05` |
| **Tiêu đề / Tóm tắt** | Kiểm tra 2 script tiện ích trong bộ cài: bật lại nhanh dịch vụ (không cần enroll lại) và gỡ sạch bằng quyền Admin |
| **Điều kiện tiên quyết** | - Thư mục `C:\OpenGuardKids\` có sẵn `start_hidden.bat` và `uninstall.bat`. |
| **Dữ liệu kiểm thử** | - Chạy lần lượt `start_hidden.bat` (khi Service đang dừng) và `uninstall.bat` (Run as administrator) |
| **Các bước thực hiện** | 1. Nếu Service/Tray vừa bị dừng ở bước test trước, chuột phải `start_hidden.bat` → **Run as administrator**.<br>2. Khi muốn gỡ bỏ hẳn khỏi VM, chuột phải `uninstall.bat` → **Run as administrator**. |
| **Kết quả mong đợi** | - `start_hidden.bat`: Khởi động lại ngay `OGKAgent` và `OGKAgentTray.exe` ngầm, không hiện cửa sổ console đen và kết nối lại bằng token đã lưu.<br>- `uninstall.bat`: Tắt `OGKAgentTray.exe`, gỡ Service `OGKAgent`, xóa autostart khỏi Registry/Task Scheduler và khôi phục mạng sạch sẽ. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
