# 02 — Tổng hợp Tính năng & Luồng Hoạt động

Tài liệu mô tả dễ hiểu **7 nhóm tính năng chính** của **OpenGuard Kids** và cách dữ liệu chạy xuyên suốt từ giao diện Web phụ huynh đến máy tính của trẻ.

```mermaid
flowchart LR
    Web["Web Phụ huynh (:5173)"] -- "HTTPS + Cookie/CSRF" --> Server["Máy chủ FastAPI (:8443)"]
    Server <-- "WebSocket Lệnh khẩn (<5s) & Đồng bộ" --> Svc["Dịch vụ nền OGKAgent (Session 0)"]
    Svc <-- "Kết nối nội bộ :17321" --> Tray["Khay hệ thống OGKAgentTray (Session 1)"]
    Svc --> OS["Lọc web DNS :53 · Chặn app · Tường lửa"]
    Tray --> Lock["Khóa màn hình & Hiện thông báo"]
```

---

## Tóm tắt nhanh các tính năng

| # | Tính năng | Giải quyết vấn đề gì? |
|---|---|---|
| **1** | **Đăng nhập & Phân quyền** | Bảo vệ tài khoản cha mẹ, chống dò mật khẩu và có chế độ riêng cho trẻ tự xem minh bạch |
| **2** | **Cài đặt 1 chạm & Luật ký số** | Tải file `.zip` cài nhanh không cần Python; mọi luật gửi xuống máy trẻ đều có chữ ký chống sửa lén |
| **3** | **Quản lý giờ dùng & Chống tua giờ** | Đếm đúng thời gian trẻ thực sự ngồi máy, tự dừng khi khóa `Win + L` hoặc rời máy, chống chỉnh đồng hồ |
| **4** | **Chặn ứng dụng thông minh** | Nhận diện đúng app kể cả khi trẻ đổi tên file `.exe`, luôn báo rõ lý do bị chặn |
| **5** | **Lọc web & Chống lách luật mạng** | Chặn web xấu, bật SafeSearch, luôn mở trang khẩn cấp và chặn trẻ dùng VPN/DNS ngoài để vượt rào |
| **6** | **Điều khiển tức thì & Cảnh báo** | Khóa/mở máy hoặc cộng giờ trong vài giây, duyệt đơn xin thêm giờ và báo ngay nếu dịch vụ bị tắt |
| **7** | **Báo cáo & Quyền riêng tư** | Chỉ ghi tên app/tên miền (không đọc tin nhắn hay lịch sử chi tiết), cho phép xóa sạch dữ liệu của trẻ |

---

## 1. Đăng nhập, Giữ phiên 12 tiếng & Chế độ Trẻ em

- **Ý nghĩa:** Đảm bảo chỉ cha mẹ mới được thay đổi luật, nhưng trẻ vẫn có thể xem minh bạch mình đã dùng gì mà không thể tự chỉnh sửa.
- **Cách hoạt động:**
  1. Cha mẹ đăng ký hoặc đăng nhập trên Web. Nếu nhập sai mật khẩu `5` lần liên tiếp, hệ thống tạm khóa `15` phút để chống dò mật khẩu.
  2. Đăng nhập thành công, trình duyệt giữ phiên trong `12` tiếng (tắt trình duyệt mở lại vẫn còn) và mọi thao tác thay đổi đều được kiểm tra mã chống giả mạo CSRF.
  3. Khi bấm **Chế độ trẻ**, trình duyệt chuyển sang quyền chỉ đọc của riêng bé đó — trẻ xem được báo cáo và nhật ký nhưng không thể quay ngược lại quyền cha mẹ hay bấm nút điều khiển.
- **File chính:** `openguard-web/src/pages/LoginPage.jsx` · `app/routers/auth.py` · `app/core/deps.py` · `app/core/csrf.py`

---

## 2. Cài đặt 1 chạm & Bảo vệ Luật bằng Chữ ký số

- **Ý nghĩa:** Cha mẹ không cần biết kỹ thuật hay cài Python trên máy con; đồng thời trẻ không thể mở file trên máy để tự sửa luật.
- **Cách hoạt động:**
  1. Trên Web, cha mẹ tick xác nhận đồng ý giám sát, lấy **mã ghép đôi 8 ký tự** (có hạn `10` phút) và tải file `OpenGuardKids-Agent-Setup.zip`.
  2. Trên máy trẻ, chạy `setup.bat` bằng quyền Administrator và nhập mã 8 ký tự. Máy trẻ sẽ kết nối an toàn với máy chủ (có kiểm tra chứng chỉ chống nghe lén), nhận token và cất giữ bảo mật bằng Windows DPAPI.
  3. Mỗi khi cha mẹ lưu luật mới trên Web, máy chủ ký số **Ed25519** lên bản luật đó rồi tăng số phiên bản. Máy trẻ tải về kiểm tra đúng chữ ký của máy chủ mới áp dụng, không thể tự sửa hoặc hạ về bản cũ.
- **File chính:** `app/routers/enroll.py` · `app/services/policy_service.py` · `agent/core/policy_enforcer.py` · `agent/core/secure_storage.py`

---

## 3. Tính giờ sử dụng, Tạm dừng `Win + L` & Chống tua đồng hồ

- **Ý nghĩa:** Đếm công bằng thời gian trẻ dùng máy và vẫn hoạt động ổn định ngay cả khi trẻ rớt mạng hoặc cố tình chỉnh lùi giờ Windows.
- **Cách hoạt động:**
  1. Cứ mỗi `5` giây, Agent kiểm tra xem có đang trong khung giờ cho phép của lịch tuần không. Nếu trẻ khóa màn hình (**`Win + L`**) hoặc không đụng chuột phím quá `3` phút (`180s`), bộ đếm tự tạm dừng để không trừ oan giờ của trẻ.
  2. Nếu cha mẹ đổi hạn mức trên Web (ví dụ từ `20` phút sang `5` phút), Agent tự làm mới bộ đếm để tính lại từ đầu theo số phút mới.
  3. Khi sắp hết giờ (`10`, `5`, `1` phút cuối), máy hiện thông báo nhắc nhở; hết giờ sẽ cho trẻ `60` giây lưu bài làm rồi mới khóa màn hình Windows.
  4. Nếu trẻ chỉnh lùi giờ hệ thống để gian lận, bộ đếm đối chiếu với thời gian máy đã chạy (`GetTickCount64`) để phát hiện ngay. Nếu mất mạng quá `3` ngày, máy tự siết chặt còn 50% thời gian và chỉ cho dùng các trang học tập/khẩn cấp.
- **File chính:** `agent/core/screen_time.py` · `agent/core/session_lock_monitor.py` · `agent/core/clock_guard.py` · `agent/core/event_queue.py`

---

## 4. Chặn Ứng dụng theo Mã nhận diện SHA-256

- **Ý nghĩa:** Tránh tình trạng trẻ đổi tên file `game.exe` thành `word.exe` để qua mặt bộ lọc.
- **Cách hoạt động:**
  1. Agent liên tục quét các chương trình đang mở trên máy (mỗi `3` giây) và tính mã nhận diện duy nhất (**SHA-256**) của file thực thi.
  2. Hệ thống ưu tiên kiểm tra theo thứ tự: **Mã SHA-256 → Đường dẫn cài đặt → Tên file**, kết hợp kiểm tra xem nhóm ứng dụng đó (ví dụ nhóm Game) đã hết giờ trong ngày chưa.
  3. Nếu ứng dụng nằm trong danh sách cấm hoặc hết giờ, Agent tự đóng chương trình và hiện bảng thông báo rõ ràng tên ứng dụng cùng lý do *"Luật do Phụ huynh cài đặt"*.
- **File chính:** `agent/core/app_controller.py` · `agent/core/foreground_app.py` · `agent/core/notifier.py`

---

## 5. Lọc Web, Ép SafeSearch & Ngăn lách luật Mạng

- **Ý nghĩa:** Chặn các trang web không phù hợp ngay từ tầng tên miền (DNS) và bịt các kẽ hở như đổi DNS, sửa file `hosts` hay bật VPN.
- **Cách hoạt động:**
  1. Khi chạy, dịch vụ nền tự chuyển DNS của máy trẻ về `127.0.0.1` (cổng `53`) để mọi yêu cầu mở web đều đi qua bộ lọc nội bộ của Agent.
  2. Quy trình xử lý một truy vấn web diễn ra theo thứ tự:
     - **Trang khẩn cấp** (`tongdai111.vn`, `moet.gov.vn`...) → **Luôn cho phép**, kể cả lúc máy đang bị khóa.
     - **Tên miền DoH lách luật** hoặc **máy đang trong trạng thái khóa** → **Chặn ngay**.
     - **Công cụ tìm kiếm** (Google, YouTube, Bing, DuckDuckGo) → **Ép bật SafeSearch** lọc nội dung an toàn.
     - **Danh sách cho phép / chặn** theo 6 nhóm chủ đề và tùy chỉnh riêng của cha mẹ → Chặn thì trả về không tìm thấy trang và hiện thông báo trên màn hình.
  3. Tường lửa Windows (`OpenGuardKids_*`) đồng thời khóa cổng DNS `53` đi ra ngoài, chặn DNS mã hóa (`DoT 853`, `DoH`), canh chừng file `hosts` và báo động nếu trẻ cài/bật VPN.
- **File chính:** `agent/core/dns_proxy/server.py` · `agent/core/dns_proxy/safesearch.py` · `agent/core/firewall/dns_lockdown.py`

---

## 6. Điều khiển từ xa `< 5s`, Xin thêm giờ & Báo động Tắt dịch vụ

- **Ý nghĩa:** Cha mẹ can thiệp tức thì khi cần và biết ngay nếu trên máy trẻ có ai đó cố tình tắt dịch vụ bảo vệ.
- **Cách hoạt động:**
  1. Cha mẹ bấm **Khóa ngay**, **Mở khóa** hoặc **+15 phút** trên Web → lệnh đi qua kênh WebSocket xuống thẳng máy trẻ trong vài giây.
  2. Khi bấm **Mở khóa**, máy chủ mặc định cộng thêm `5` phút (`UNLOCK_DEFAULT_EXTRA_MINUTES=5` trong `.env`) để trẻ vào máy dùng được ngay mà không bị khóa lại nếu trước đó vừa hết giờ.
  3. Từ icon dưới góc phải màn hình, trẻ có thể bấm **Xin thêm giờ** hoặc **Báo chặn nhầm** gửi về Web cho cha mẹ duyệt; duyệt xong tự động mở khóa hoặc cộng giờ xuống máy trẻ.
  4. Nếu dịch vụ nền `OGKAgent` bị dừng từ Windows Services hoặc bị tắt quá `3` lần liên tiếp, Agent gửi cảnh báo ngay lên Web để cha mẹ thấy và xử lý.
- **File chính:** `app/routers/commands.py` · `app/routers/requests.py` · `agent/core/command_listener.py` · `agent/service/windows_service.py` · `agent/tray/tray_app.py`

---

## 7. Báo cáo Minh bạch, Nhật ký & Xóa sạch Dữ liệu

- **Ý nghĩa:** Giúp cha mẹ nắm thói quen dùng máy của con mà vẫn tôn trọng quyền riêng tư (không đọc trộm nội dung riêng tư).
- **Cách hoạt động:**
  1. Trang **Báo cáo** hiển thị tổng thời gian dùng theo ngày/tuần, top ứng dụng và top tên miền cấp 2 (ví dụ `youtube.com`, không lưu đường dẫn video chi tiết hay tin nhắn).
  2. Mọi thao tác như thêm bé, sửa luật, khóa máy đều ghi vào **Audit Log** chỉ đọc để cả cha mẹ và trẻ cùng đối chiếu minh bạch.
  3. Khi cha mẹ bấm **"Xóa toàn bộ dữ liệu của con tôi"**, máy chủ xóa sạch lịch sử sự kiện và gửi lệnh xuống dọn sạch bộ nhớ đệm trên máy trẻ (dữ liệu cũ quá `90` ngày cũng tự động được dọn định kỳ).
- **File chính:** `app/routers/reports.py` · `app/services/report_service.py` · `app/routers/privacy.py` · `app/services/retention_service.py`
