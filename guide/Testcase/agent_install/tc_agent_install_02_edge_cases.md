# Phân vùng 2 — Agent Install (VM & Cài đặt): Edge Cases (`AG-INS-EDGE-01`..`06`)

> **Phân vùng:** **Chi tiết / Biên sâu — Có thể Skip khi demo nhanh; chạy đối chiếu khi Thầy hỏi kỹ** · **Số lượng:** `6 / 10` test case tối đa  
> **Xem Phân vùng 1 (Happy Cases & Demo):** [tc_agent_install_01.md](./tc_agent_install_01.md)

## Thông tin tham chiếu

| Thành phần | Giá trị mẫu | Ghi chú |
| --- | --- | --- |
| Thư mục giải nén | `C:\OpenGuardKids\` | Chứa `setup.bat`, `certs/` |
| Tài khoản Standard User trên VM | Tài khoản Windows không có quyền Admin | Dùng kiểm tra chặn đọc `DATA_DIR` |

---

### AG-INS-EDGE-01 — Chạy `setup.bat` không có quyền Administrator

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-INS-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Đảm bảo không thể cài đặt Windows Service hoặc siết quyền ACL khi chạy `setup.bat` dưới quyền người dùng thường |
| **Điều kiện tiên quyết** | - Đã giải nén bộ cài vào `C:\OpenGuardKids\`. |
| **Dữ liệu kiểm thử** | - Double-click mở trực tiếp `setup.bat` (không chọn *Run as administrator*) |
| **Các bước thực hiện** | 1. Double-click chạy `setup.bat` với quyền Standard User / không nâng quyền Admin. |
| **Kết quả mong đợi** | - Script từ chối thực thi các bước cài Service / siết ACL và thông báo rõ cần chạy bằng quyền **Administrator**. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-INS-EDGE-02 — Từ chối kết nối khi `server.crt` bị thay đổi / giả mạo (TLS Certificate Pinning)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-INS-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Chứng minh Agent ngắt kết nối và ghi log cảnh báo MITM nếu SHA-256 chứng chỉ Server không khớp `certs/server.crt` |
| **Điều kiện tiên quyết** | - Có thư mục Agent trên VM (hoặc test trực tiếp qua `pytest tests/test_ogk024_cert_pinning.py`). |
| **Dữ liệu kiểm thử** | - Copy đè một chứng chỉ khác vào `C:\ProgramData\OpenGuardKids\data\certs\server.crt` (hoặc sửa file cert khác SHA-256) |
| **Các bước thực hiện** | 1. Thay thế chứng chỉ `server.crt` phía Agent bằng chứng chỉ khác không khớp với Server đang chạy.<br>2. Khởi động lại `OGKAgent` hoặc thử enroll, sau đó đọc `agent.log`. |
| **Kết quả mong đợi** | - Kết nối HTTPS và WebSocket bị từ chối ngay lập tức; log ghi nhận sai SHA-256 fingerprint (cảnh báo MITM), **không gửi token** đi. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-INS-EDGE-03 — Nhập mã ghép đôi sai / hết hạn / đã dùng khi chạy `setup.bat`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-INS-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Kiểm tra phản ứng phía VM khi người cài nhập nhầm mã 8 ký tự không hợp lệ trong `setup.bat` |
| **Điều kiện tiên quyết** | - Đang chạy `setup.bat` (Run as administrator) ở bước nhập mã ghép đôi. |
| **Dữ liệu kiểm thử** | - **Mã sai:** `ZZZZ9999` *(tham chiếu thêm `PAR-OV-EDGE-02`)* |
| **Các bước thực hiện** | 1. Khi `setup.bat` yêu cầu nhập mã ghép đôi, gõ `ZZZZ9999` → Enter. |
| **Kết quả mong đợi** | - Quá trình `--enroll` báo lỗi từ chối từ Server, không ghi đè token hợp lệ và không cài nửa vời Service chưa ghép đôi. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-INS-EDGE-04 — Standard User trên VM cố mở đọc `DATA_DIR` hoặc `ogk_agent.db` bị từ chối

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-INS-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Xác thực thực tế NTFS DACL: tài khoản trẻ (Standard User) không thể xóa hoặc sửa cấu hình trong `DATA_DIR` |
| **Điều kiện tiên quyết** | - Đã cài đặt xong (`AG-INS-04`).<br>- Đăng nhập vào VM bằng một tài khoản Windows **Standard User** (không phải Administrator). |
| **Dữ liệu kiểm thử** | - **Lệnh thử:** `dir C:\ProgramData\OpenGuardKids\data` hoặc mở `agent_config.json` |
| **Các bước thực hiện** | 1. Đăng nhập Standard User trên VM.<br>2. Mở CMD/PowerShell thường chạy `dir C:\ProgramData\OpenGuardKids\data` hoặc thử xóa thư mục này. |
| **Kết quả mong đợi** | - Hệ điều hành trả lỗi **`Access is denied`** (`Access Denied`), bảo vệ toàn vẹn `ogk_agent.db` và `agent_config.json`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-INS-EDGE-05 — Đổi IP Host Default Switch sau khi Reboot Host

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-INS-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Quy trình khôi phục kết nối khi Windows Host reboot làm đổi IP `vEthernet (Default Switch)` |
| **Điều kiện tiên quyết** | - Đã cài Agent trên VM theo `<HOST_VETH_IP>` cũ; sau khi Host reboot, `ipconfig` trên Host đổi sang `<NEW_HOST_IP>`. |
| **Dữ liệu kiểm thử** | - **Lệnh trên Host:** `python scripts/generate_lab_certs.py --ip <NEW_HOST_IP>` |
| **Các bước thực hiện** | 0. *(Chẩn đoán trước khi sửa)* Trên VM, bấm **Kiểm tra kết nối mạng** trong menu Tray khi IP Host đã đổi sang mạng khác.<br>1. Trên Host, chạy lại `generate_lab_certs.py --ip <NEW_HOST_IP>` và restart Server.<br>2. Trên Web tải lại gói `.zip` mới (hoặc copy `ca.crt`, `server.crt` và cập nhật IP mới trong `agent_config.json` của VM) rồi restart Service `OGKAgent`. |
| **Kết quả mong đợi** | - Bước 0: hàng **Máy chủ OpenGuard** báo lỗi kèm gợi ý `khác mạng <NetID/CIDR của VM>, nhờ bố mẹ kiểm tra lại địa chỉ máy chủ` (do `analyze_subnet` thấy IP cũ trong `agent_config.json` không cùng subnet với VM); `gateway_ip` và `gateway_mac` vẫn hiển thị bình thường.<br>- Sau bước 1–2: Agent kết nối lại bình thường qua TLS Pinning tới `<NEW_HOST_IP>:8443` và hiện **`Trực tuyến`** trên Web. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-INS-EDGE-06 — Cài đè `setup.bat` khi phiên bản Agent cũ đang chạy

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-INS-EDGE-06` |
| **Tiêu đề / Tóm tắt** | Chạy lại `setup.bat` khi `OGKAgent` và `OGKAgentTray` đang chạy vẫn tự dừng bản cũ và cài mới trơn tru |
| **Điều kiện tiên quyết** | - Máy VM đang chạy bản Agent đã cài từ trước, có mã ghép đôi mới trên Web. |
| **Dữ liệu kiểm thử** | - Mã ghép đôi 8 ký tự mới trên Web |
| **Các bước thực hiện** | 1. Chuột phải `setup.bat` → **Run as administrator** ngay khi `OGKAgent` đang chạy.<br>2. Nhập mã ghép đôi mới. |
| **Kết quả mong đợi** | - Script tự dừng `OGKAgentTray.exe` và gỡ Service `OGKAgent` cũ trước khi copy/ghi cấu hình mới, không gặp lỗi `Access Denied` do file `.exe` đang bị lock. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |
