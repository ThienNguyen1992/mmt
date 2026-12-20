# Phân vùng 2 — Agent Tray UI & IPC: Edge Cases (`AG-TRAY-EDGE-01`..`05`)

> **Phân vùng:** **Chi tiết / Biên sâu — Có thể Skip khi demo nhanh; chạy đối chiếu khi Thầy hỏi kỹ** · **Số lượng:** `5 / 10` test case tối đa  
> **Xem Phân vùng 1 (Happy Cases & Demo):** [tc_agent_tray_ui_01.md](./tc_agent_tray_ui_01.md)

## Thông tin tham chiếu

| Thành phần | Giá trị / Chi tiết | Ghi chú |
| --- | --- | --- |
| Giới hạn xin thêm giờ | `<= 23:15` (3 lần) · `23:16–23:30` (2) · `23:31–23:45` (1) · `> 23:45` (0) | `request_limits.py` |
| Debounce popup NT4 | `15 giây` cho mỗi domain bị chặn | Tránh mở web kéo 20 asset gây spam toast |

---

### AG-TRAY-EDGE-01 — Giới hạn số lần "Xin thêm 15 phút" khi gần nửa đêm `24:00`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-TRAY-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Chống trẻ spam xin thêm giờ sát giờ đi ngủ: hạn mức tự động giảm dần theo thời gian còn lại trước `24:00` |
| **Điều kiện tiên quyết** | - Đang chạy Agent & Tray (hoặc kiểm tra qua `pytest tests/test_ogk039_ipc_server.py` / `tests/test_ogk077_requests_flow.py`). |
| **Dữ liệu kiểm thử** | - Mốc giờ `23:15` (`3` lần = 45p) · `23:40` (`1` lần = 15p) · `23:50` (`0` lần) |
| **Các bước thực hiện** | 1. Thử gửi liên tiếp yêu cầu **Xin thêm 15 phút** lúc bình thường vượt quá 3 lần trong ngày (hoặc sau `23:45`). |
| **Kết quả mong đợi** | - Lúc `> 23:45` hoặc đã dùng hết hạn mức ngày: `ipc_server` từ chối và Tray thông báo rõ đã hết lượt xin thêm giờ hôm nay. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-TRAY-EDGE-02 — Chống Spam Toast NT4 (Debounce `15 giây` mỗi tên miền)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-TRAY-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Khi một trang web bị chặn bắn hàng chục request DNS liên tiếp trong vài giây, Tray chỉ hiện tối đa 1 toast trong mỗi 15 giây |
| **Điều kiện tiên quyết** | - Đang chạy `OGKAgent` + `OGKAgentTray.exe`, chặn tên miền `tiktok.com`. |
| **Dữ liệu kiểm thử** | - Chạy lặp nhanh 5 lần `nslookup tiktok.com 127.0.0.1` trong `< 5 giây` trên VM |
| **Các bước thực hiện** | 1. Gửi liên tiếp 5 truy vấn DNS tới `tiktok.com` trong vài giây.<br>2. Quan sát số lượng Toast NT4 bật lên ở góc màn hình. |
| **Kết quả mong đợi** | - `DomainSinkhole` áp dụng debounce `15s` → chỉ đẩy **1 thông báo** NT4 duy nhất trong 15s đầu, không gây treo màn hình hay spam hàng loạt toast. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-TRAY-EDGE-03 — Cửa sổ Mini Dashboard chỉ mở 1 thể hiện duy nhất (Single-Instance)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-TRAY-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Bấm nhiều lần vào "Hôm nay em đã dùng gì?" sẽ đưa cửa sổ hiện có lên trước chứ không mở đẻ nhiều cửa sổ trùng nhau |
| **Điều kiện tiên quyết** | - Đang mở sẵn cửa sổ *"Hôm nay em đã dùng gì?"* trên VM. |
| **Dữ liệu kiểm thử** | - Bấm lại **`Hôm nay em đã dùng gì?`** từ menu Tray |
| **Các bước thực hiện** | 1. Khi cửa sổ Mini Dashboard đang mở, tiếp tục bấm **`Hôm nay em đã dùng gì?`** thêm 2 lần nữa. |
| **Kết quả mong đợi** | - Chỉ tồn tại **1 cửa sổ** duy nhất, đồng hồ vẫn đếm giây ổn định, không nhân bản nhiều tiến trình/cửa sổ Tkinter chồng lên nhau. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-TRAY-EDGE-04 — Chẩn đoán mạng (`network_diag`) phân loại đúng lỗi khi Server tắt vs Mất Gateway

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-TRAY-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Công cụ "Kiểm tra kết nối mạng" trên Tray báo đúng tầng bị lỗi (Gateway / Internet WAN / Server `:8443`) |
| **Điều kiện tiên quyết** | - Tạm tắt Backend Server (`:8443`) trên Windows Host trong khi VM vẫn còn mạng tới Host. |
| **Dữ liệu kiểm thử** | - Menu Tray: **`Kiểm tra kết nối mạng`** khi Server `:8443` đang tắt |
| **Các bước thực hiện** | 1. Tạm tắt Server `:8443` trên Host.<br>2. Trên VM bấm **`Kiểm tra kết nối mạng`** trong menu Tray. |
| **Kết quả mong đợi** | - Kết quả hiển thị Gateway OK, WAN OK (nếu có Internet), nhưng mục TCP `:8443` báo thất bại → `classify_connectivity` chỉ rõ không kết nối được tới máy chủ OpenGuard Kids (không báo nhầm là mất mạng LAN).<br>- Kết quả chẩn đoán còn có `subnet` (card mạng, IP cục bộ, mask, địa chỉ mạng dạng CIDR, máy chủ có cùng subnet không) và `gateway_mac` (đọc từ bảng ARP). Nếu máy chủ là IPv4 nằm **ngoài** subnet của máy trẻ thì dòng *Máy chủ OpenGuard* hiện thêm gợi ý `khác mạng ...`; nếu cùng subnet (hoặc máy chủ là loopback/tên máy) thì không có gợi ý. Test tự động: `openguard-agent: pytest tests/test_network_diag_subnet.py -v` (`5 passed`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-TRAY-EDGE-05 — Phân trang độc lập trên `/transparency` & Giới hạn `Content-Length` IPC (`65536` bytes)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-TRAY-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Các bảng trên trang HTML `/transparency` phân trang độc lập không ảnh hưởng nhau và IPC từ chối payload quá lớn |
| **Điều kiện tiên quyết** | - Đang chạy `IPCServer` (`127.0.0.1:17321`). |
| **Dữ liệu kiểm thử** | - Payload JSON > `65536` bytes gửi tới `http://127.0.0.1:17321/tray/heartbeat` (hoặc `pytest tests/test_kid_text.py tests/test_ogk039_ipc_server.py`) |
| **Các bước thực hiện** | 1. Trên trang `/transparency` (nếu có nhiều mục), bấm chuyển trang của 1 bảng và kiểm tra bảng khác giữ nguyên trang hiện tại.<br>2. Gửi request tới IPC có `Content-Length > 65536`. |
| **Kết quả mong đợi** | - Mỗi bảng trên `/transparency` dùng tham số trang riêng (`_pager_html`), không làm nhảy trang của bảng khác.<br>- IPC Server từ chối request vượt quá `65536` bytes và drain body lỗi sạch sẽ tránh `TCP RST` trên Windows. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |
