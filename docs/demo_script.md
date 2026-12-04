# Kịch bản Demo 7 Bước — OpenGuard Kids (OGK-089)

Thời lượng dự kiến: **10–12 phút**. Đảm bảo Server HTTPS (`:8443`), Agent Service (`OGKAgent`), Tray UI (`OGKAgentTray.exe`) và Dashboard (`https://localhost:8443/dashboard/login`) đã khởi động sẵn với dữ liệu seed (`demo.parent` / `phuhuynh.demo@openguard.local`).

---

## Bước 1 — Enrollment (Nghị định 13/2023) & NT1 Tray Khởi động
1. Trên Dashboard phụ huynh, mở mục **Thêm thiết bị**, tick bắt buộc checkbox **"Tôi là cha mẹ/người giám hộ đồng ý cài đặt (Nghị định 13/2023)"** → sinh mã 8 ký tự.
2. Quan sát khay hệ thống Windows khi `OGKAgentTray.exe` chạy: hiện ngay thông báo **NT1** (*"OpenGuard Kids đang đồng hành bảo vệ máy tính của con!"*), menu chuột phải **không có nút Thoát**.
3. Trong cửa sổ Service log: xác nhận Agent đã ghép đôi và tải Policy ký **Ed25519** hợp lệ về `ogk_agent.db`.

---

## Bước 2 (`D1`) — Hạn mức Ngày, Cảnh báo 10/5/1 & Ân hạn 60 Giây
1. Cấu hình `quota_weekday_min = 3` (hoặc kịch bản mô phỏng 12 phút đếm lùi) trên form Dashboard → nhấn **Lưu & Ký Ed25519**.
2. Cho trẻ sử dụng tích cực: chứng minh các mốc cảnh báo minh bạch **10 / 5 / 1 phút** đẩy qua `notifier` hiện rõ trên Tray UI.
3. Khi hết giờ, Tray hiện thông báo **Ân hạn 60 giây** (*"Hết giờ! Máy sẽ khóa sau 60 giây, hãy lưu bài làm"*) trước khi `LockWorkStation()` khóa đúng màn hình phiên người dùng.
4. Nhấn **Win+L** hoặc để yên > 180 giây → kiểm tra bộ đếm screen-time tạm dừng ngay lập tức.

---

## Bước 3 — Khung giờ Tuần 7×48 & Chống Tua Đồng hồ (`ClockGuard`)
1. Trên **Lịch tuần 7×48**, đánh dấu slot 30 phút hiện tại sang màu đỏ (`B` — Khóa ngoài giờ) → lưu Policy → máy chuyển trạng thái khóa trong vòng 1 tick (`<= 5s`). Mở lại ô sang xanh (`A`) → tự mở khóa.
2. Thử tua lùi đồng hồ Windows xuống **3 giờ** trong lúc Agent chạy: `ClockGuard` dựa trên `GetTickCount64()` phát hiện lệch > 120s, giữ nguyên `get_safe_now()` (không tăng 1 giây quota nào) và gửi sự kiện `clock_tamper_detected`.

---

## Bước 4 — Chặn Ứng dụng bằng SHA-256 (Chống Đổi Tên) & Popup NT4
1. Copy `C:\Windows\System32\notepad.exe` thành `game.exe`.
2. Thêm rule `hash` của `notepad.exe` hành động `block` (cho dù có rule `allow` theo tên `game.exe`).
3. Mở `game.exe` → `AppController` nhận diện theo `hash > path > name`, đóng tiến trình trong vài giây và hiện popup **NT4** ghi rõ tên app, lý do và **"Luật do Phụ huynh cài đặt"**.

---

## Bước 5 — DNS Proxy `127.0.0.1:53`, NXDOMAIN, SafeSearch & NT6 (Wireshark)
1. Bật Wireshark lọc `dns` trên giao diện mạng / loopback.
2. Chạy `nslookup facebook.com 127.0.0.1` → nhận `NXDOMAIN` + Tray UI hiện popup **NT4** kèm nút **"Báo chặn nhầm"**.
3. Chạy `nslookup www.google.com 127.0.0.1` → trả `CNAME forcesafesearch.google.com` (`216.239.38.120`); chạy `nslookup -type=AAAA www.google.com 127.0.0.1` → trả `NODATA` (chặn bypass IPv6).
4. Khi máy đang bị khóa, truy cập/phân giải `tongdai111.vn` hoặc `moet.gov.vn` → **NT6 vẫn cho phép phân giải bình thường**.

---

## Bước 6 — Luồng Minh bạch NT3 & Màn hình Trẻ em NT5
1. Từ menu Tray UI của trẻ, bấm **"Xin thêm giờ"** hoặc **"Con nghĩ trang này bị chặn nhầm"** (nhập `hocmai.vn`).
2. Trên Dashboard phụ huynh (`/requests`), thấy yêu cầu hiển thị → bấm **Duyệt** → WebSocket đẩy `add_minutes` hoặc cập nhật Policy ký Ed25519 thêm `hocmai.vn` xuống máy trẻ trong `< 5s`.
3. Mở chế độ **`child-view`** (`/dashboard/child-view/{child_id}`) hoặc **"Hôm nay em đã dùng gì"** trên Tray → thấy đúng biểu đồ/bảng giống phụ huynh và **Audit Log chỉ đọc** (không sửa được luật).

---

## Bước 7 — Xóa Toàn bộ Dữ liệu (F3 Privacy) & Kill-Tray Watchdog (F5)
1. Trong trang Báo cáo (`/dashboard/children/{id}/reports`), kiểm tra bảng render bằng `textContent` (thử chuỗi `<script>alert(1)</script>` không chạy JS).
2. Bấm nút đỏ **"Xóa toàn bộ dữ liệu của con tôi"** → xác nhận → toàn bộ `Event` và `ChildRequest` trên Server về 0, đồng thời lệnh `wipe_local_cache` xóa sạch `ogk_agent.db` trên Agent.
3. Cuối cùng, thử `taskkill /F /IM OGKAgentTray.exe` → sau tối đa ~60s, `TrayWatchdog` ghi log `CRITICAL` và dừng enforcement theo chính sách **NT1/F5**.
