# 09 — Hướng Dẫn Quay Clip Demo Đầy Đủ Tính Năng & Các Phần Ẩn (`OpenGuard Kids`)

> **Điều hướng nhanh:** [00 Cấu trúc](./00_cau_truc_thu_muc.md) · [01 Khởi chạy](./01_huong_dan_chay_du_an.md) · [02 Tính năng & Flow](./02_tong_hop_tinh_nang_va_flow.md) · [03 Kiểm thử](./03_huong_dan_test_tinh_nang.md) · [04 Chứng chỉ TLS & Ed25519](./04_cert.md) · [05 Test Alert](./05_test_alert.md) · [06 Phân chia API](./06_phan_chia_api_web_va_agent.md) · [07 Mindmap & Sequence](./07_mindmap_luong_tinh_nang.md) · [08 Đối chiếu đề bài](./08_mo_ta_do_an_va_doi_chieu.md) · **09 Quay clip Demo** · [Chi tiết từng module](./cau_truc_thu_muc/giai_thich_chi_tiet_tung_module.md)

Tài liệu hướng dẫn chi tiết cách quay video demo **đầy đủ 100% tính năng đã code** (từ bắt buộc, nên có, điểm thưởng đến các cơ chế chạy ngầm / "phần ẩn" khó thấy bằng mắt thường như tạm dừng khi `Win + L`, chờ không thao tác 5 phút, chống tua đồng hồ, miễn trừ quota nhóm `study`, bảo vệ ACL/DPAPI/Ed25519, Tray Watchdog, tự gỡ cài đặt...).

> **Mục tiêu:** Khi người chấm xem clip, mọi dòng trong bảng đối chiếu [08 — Mô tả Đồ án & Đối chiếu Nghiệm thu](./08_mo_ta_do_an_va_doi_chieu.md) đều có **bằng chứng hình ảnh trực tiếp** trên màn hình.

---

## 1. Chuẩn Bị Trước Khi Bấm Quay (Pre-flight)

### 1.1. Mô hình máy & tài khoản
- **Windows Host:**
  - Server HTTPS chạy tại `:8443` (theo [01 — Hướng dẫn Khởi chạy Dự án](./01_huong_dan_chay_du_an.md)).
  - Web React chạy tại `http://localhost:5173`.
  - Tài khoản Admin (`admin.demo@example.com` / mật khẩu `ADMIN_PASSWORD` trong `.env`) và Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`).
  - Chuẩn bị điện thoại có cài sẵn **Google Authenticator / Microsoft Authenticator** để quay cảnh quét QR 2FA.
- **Hyper-V VM (Máy trẻ Windows 10/11):**
  - Tạo sẵn 1 tài khoản **Standard User** (dùng quay chính) và giữ mật khẩu 1 tài khoản **Administrator** (để chạy `setup.bat`, soi `DATA_DIR` và test cảnh báo `child_account_is_admin`).
  - Chuẩn bị sẵn bản copy `C:\Windows\System32\notepad.exe` → `C:\Users\<Kid>\Desktop\game.exe` để demo chặn ứng dụng đổi tên theo mã **SHA-256**.
  - Cài sẵn **Wireshark** (nếu quay phần bắt gói DNS/TLS) và mở sẵn PowerShell quyền **Administrator** để soi log & IPC Agent.

### 1.2. Công cụ "soi phần ẩn" khi quay trên VM
Những tính năng chạy ngầm (như `Win + L`, idle 5 phút, đồng hồ chống tua giờ, dữ liệu đệm SQLite) không hiện hết lên giao diện Tray thông thường. Khi quay, mở sẵn **1 cửa sổ PowerShell (Run as administrator)** với 2 lệnh cực hữu ích:

1. **Theo dõi log Agent theo thời gian thực** *(file nằm trong `DATA_DIR\logs\agent.log`)*:
   ```powershell
   Get-Content "C:\ProgramData\OpenGuardKids\data\logs\agent.log" -Wait -Tail 25
   ```
2. **Đọc nhanh trạng thái bộ đếm từ IPC (`127.0.0.1:17321/status`):**
   ```powershell
   $tok = (Get-Content "C:\ProgramData\OpenGuardKids\ipc\ipc_token.txt" -Raw).Trim()
   Invoke-RestMethod -Uri "http://127.0.0.1:17321/status" -Headers @{ "X-IPC-Token" = $tok } | Select-Object -ExpandProperty data
   ```
   > Lệnh này in ra chính xác từng giây: `quota_used_sec`, `quota_remaining_min`, `is_locked`, `lock_reason`, `pending_events`, `online`, `fail_mode_active`, `security_flags`. **Đây là bằng chứng rõ nhất cho `Win + L`, Idle 5 phút và Offline!**

---

## 2. Kịch Bản Quay 10 Cảnh (Bao Phủ Toàn Bộ Chức Năng & Phần Ẩn)

> **Mẹo dựng clip:** Với các thao tác cần chờ (như để yên chuột phím 5 phút = `300s`, hoặc chờ 30s mất Tray Watchdog), đặt một **đồng hồ bấm giờ** trên góc màn hình rồi **tua nhanh (timelapse 8x–16x)** ở đoạn chờ, KHÔNG cắt cụt hoàn toàn để người xem thấy tính trung thực.

---

### Cảnh 1 — Phân Quyền Admin, Chống Brute-Force & TOTP 2FA (F5)
- **Tính năng cần chứng minh:** 3 vai trò (`admin`, `parent`, `child-view`), mật khẩu ≥ 10 ký tự, khóa 15 phút sau 5 lần sai, Rate limit, TOTP 2FA + 8 mã khôi phục.
- **Các bước quay:**
  1. Đăng nhập tài khoản **Admin** (`admin.demo@example.com`) → vào `AdminPage` (`Quản trị tài khoản`).
  2. Thử tạo tài khoản phụ huynh với mật khẩu `< 10` ký tự → bị chặn. Nhập mật khẩu ≥ 10 ký tự → tạo thành công; tạo thêm 1 hồ sơ trẻ cho phụ huynh đó.
  3. **Chống Brute-Force (Phần ẩn):** Đăng xuất, thử đăng nhập tài khoản phụ huynh vừa tạo và nhập sai mật khẩu **5 lần liên tiếp** → màn hình báo bị khóa tạm 15 phút (HTTP `423`). Đăng nhập lại **Admin**, bấm nút **Mở khóa** cho tài khoản đó.
  4. **Kích hoạt TOTP 2FA (F5 điểm cộng):** Đăng nhập lại bằng tài khoản phụ huynh → trên `OverviewPage`, tại thẻ **Bảo mật 2 lớp (TOTP 2FA)** bấm **Kích hoạt TOTP 2FA** → quét mã **QR SVG** trên điện thoại → nhập mã OTP 6 số đầu tiên → quay rõ **8 mã khôi phục dùng 1 lần** hiện ra.
  5. Đăng xuất → đăng nhập lại → chứng minh hệ thống yêu cầu bước 2 nhập **OTP 6 số** (hoặc thử nhập 1 **backup code** để đăng nhập).

---

### Cảnh 2 — Đồng Thuận Nghị Định 13/2023, Cài Đặt Agent & Bảo Mật Cục Bộ (NT1, F4, F5)
- **Tính năng cần chứng minh:** Điểm đồng thuận cha mẹ, mã ghép đôi 8 ký tự (hạn 10p), gói `.zip` không cần Python, NT1 Tray luôn hiện & không có nút Thoát, ACL `ProgramData`, DPAPI, Certificate Pinning, chữ ký Ed25519.
- **Các bước quay:**
  1. Trên Web phụ huynh, bỏ tick checkbox **Đồng ý & Tuân thủ (Nghị định 13/2023)** → bấm `+ Tạo mã ghép đôi` bị chặn. Tick lại → bấm tạo mã 8 ký tự (thấy đồng hồ đếm ngược 10 phút) và bấm tải `OpenGuardKids-Agent-Setup.zip`.
  2. Chuyển sang **Hyper-V VM**: giải nén `.zip` (ví dụ vào `C:\OpenGuardKids\`), chuột phải `setup.bat` → **Run as administrator** → nhập mã 8 ký tự.
  3. **Quay các biểu hiện NT1 & Phần ẩn bảo mật:**
     - **NT1:** Khi `OGKAgentTray.exe` vừa chạy, quay góc phải dưới màn hình thấy toast *"OpenGuard Kids đang bảo vệ máy tính này cho em!"*, và chuột phải vào icon chiếc khiên chứng minh **chỉ có các mục minh bạch bằng tiếng Việt, tuyệt đối KHÔNG có nút Thoát/Exit**.
     - **ACL `ProgramData` (Phần ẩn):** Mở CMD bằng tài khoản **Standard User** của trẻ, chạy `dir C:\ProgramData\OpenGuardKids\data` → bị `Access is denied`. Chạy `icacls C:\ProgramData\OpenGuardKids\data` bằng Admin → thấy chỉ `SYSTEM` và `Administrators` có quyền.
     - **DPAPI (Phần ẩn):** Mở `C:\ProgramData\OpenGuardKids\data\agent_config.json` (bằng Admin) → cho thấy hai trường plaintext `access_token` / `refresh_token` đã bị xóa và thay bằng **`access_token_enc`** / **`refresh_token_enc`** chứa chuỗi Base64 DPAPI (`AQAAANCMnd...`), không lộ JWT thô.
     - **Certificate Pinning (Phần ẩn):** Mở thư mục `certs\` cạnh `OGKAgent.exe` (ví dụ `C:\OpenGuardKids\certs\`) cho thấy chỉ đóng gói `ca.crt` và `server.crt` (tuyệt đối không có `ca.key`, `server.key`, `policy_ed25519_private.pem`).
     - **Ed25519 chống sửa Policy cục bộ (Phần ẩn):** Mở `C:\ProgramData\OpenGuardKids\data\ogk_agent.db` (bằng DB Browser/Python), thử sửa tay `quota_weekday_min` trong `policy_cache` mà không đổi chữ ký → khởi động lại service và quay `agent.log` thấy `PolicyEnforcer` **từ chối áp dụng policy bị sửa đổi**. *(Sau đó để Agent đồng bộ lại bản chuẩn từ Server).*

---

### Cảnh 3 — Quản Lý Thời Gian & 4 Cơ Chế "Phần Ẩn" Cốt Lõi (F1)
- **Tính năng cần chứng minh:** Hạn mức ngày (test 3 phút), cảnh báo 10/5/1 phút, ân hạn 60s, lịch tuần 7×48 khóa `≤ 5s`, `Win + L` dừng đếm, Idle 5 phút (`300s`) dừng đếm, chống tua đồng hồ `ClockGuard`, ngân sách nhóm & miễn trừ `study`.
- **Các bước quay:**
  1. **Phần ẩn 1 — Miễn trừ nhóm `study` & Ngân sách nhóm (`group_quotas_min`):**
     - Trên `PolicyEditorPage`: đặt `Ngày thường = 3` phút (hoặc `15` phút để đủ quay các cảnh báo), đặt ngân sách nhóm **`Trò chơi (game) = 1`** phút, **để trống nhóm `Học tập (study)`**.
     - Trong mục **Kiểm soát Ứng dụng nâng cao**, thêm rule `Allow` · `Tên (.exe)` · nhóm `study` cho `winword.exe` (hoặc `wordpad.exe` nếu VM không có Word) và rule `Allow` · `Tên (.exe)` · nhóm `game` cho `mspaint.exe` (hoặc `calc.exe` để giả lập app nhóm game). Bấm **Lưu & Áp dụng**.
     - Trên VM, mở `wordpad.exe` (nhóm `study`) trong 20 giây, chạy lệnh IPC `/status` trước và sau 20 giây → chứng minh **`quota_used_sec` KHÔNG TĂNG** (học tập không bị trừ vào tổng quota ngày!).
     - Chuyển sang mở app nhóm `game` hơn 1 phút → Agent tự đóng app khi hết ngân sách nhóm và hiện popup *"Nhóm ứng dụng đã hết thời gian hôm nay"*, trong khi app học tập vẫn mở bình thường!
  2. **Phần ẩn 2 — Tạm dừng khi khóa màn hình `Win + L` (`SessionLockMonitor`):**
     - Khi đang dùng app thường (ví dụ trình duyệt), chạy IPC `/status` ghi nhận `quota_used_sec = X` (ví dụ `25s`).
     - Bấm **`Win + L`** khóa màn hình VM, để nguyên **30 giây** (có đồng hồ đếm trên khung hình ngoài VM), rồi mở khóa đăng nhập lại.
     - Chạy lại IPC `/status` → chứng minh `quota_used_sec` vẫn giữ nguyên `X` (chênh lệch không quá 1 tick 5s lúc bấm), **không bị trừ 30 giây lúc máy khóa**.
  3. **Phần ẩn 3 — Tạm dừng khi không thao tác ≥ 5 phút (`IdleDetector = 300s`):**
     - Chạy IPC `/status` ghi nhận `quota_used_sec = Y`.
     - Bỏ hẳn chuột & bàn phím của VM (không di chuột vào cửa sổ Hyper-V!), bật đồng hồ đếm từ `00:00` đến **`05:20`**, **tua nhanh (timelapse 12x)** đoạn chờ để người xem thấy rõ không ai đụng máy suốt hơn 5 phút.
     - Sau mốc 5 phút (ví dụ ở `05:30`), trước khi di chuột vào VM, dùng script/log hoặc chạy nhanh `/status` ngay lúc vừa chạm lại → chứng minh phần thời gian vượt mốc `300s` `quota_used_sec` **không tăng**. Sau đó di chuột sử dụng lại 10 giây → `/status` cho thấy bộ đếm **hoạt động tiếp**.
  4. **Phần ẩn 4 — Chống chỉnh lùi đồng hồ 3 giờ (`ClockGuard`):**
     - Xem số phút còn lại trên Tray tooltip (ví dụ còn `2 phút`).
     - Vào Windows Settings của VM, tắt *Set time automatically*, **chỉnh lùi đồng hồ hệ thống xuống 3 giờ**.
     - Quay 3 điểm ngay lập tức:
       - Tray hiện cảnh báo phát hiện chỉnh giờ bất thường; số phút còn lại **không tăng thêm 1 giây nào**.
       - `agent.log` ghi nhận `ClockGuard` phát hiện lệch > 120s.
       - Trên **Web Dashboard phụ huynh**, trong vòng ≤ 20s hiện banner đỏ **CẢNH BÁO AN NINH** (`clock_tamper_detected`).
     - *(Nhớ chỉnh lại giờ Windows đúng trước khi sang cảnh tiếp theo!)*
  5. **Hạn mức 3 phút, Cảnh báo & Ân hạn 60 giây:**
     - Đặt `Ngày thường = 3` phút (hoặc để dùng hết số phút còn lại) → quay cảnh báo nhắc mốc phút cuối, thông báo **Ân hạn 60 giây** (*"Hết giờ! Máy sẽ khóa sau 60 giây, hãy lưu bài làm"*), đếm hết 60s → VM tự khóa màn hình (`LockWorkStation()`).
  6. **Lịch tuần 7×48 khóa `≤ 5s`:**
     - Mở lại khóa từ Web (hoặc test ở slot khác): trên lưới **Lịch tuần 7×48**, bấm chuyển ô 30 phút hiện tại sang **Khóa (`B`)** → bấm **Lưu & Áp dụng**. Sau khi Agent sync xong bản policy mới, chứng minh trong vòng **≤ 5 giây** (`SCHEDULE_CHECK_INTERVAL_SEC = 1s`, Tray poll `1s`) máy VM tự khóa với lý do `outside_weekly_schedule`. Chuyển ô đó lại **Cho phép (`A`)** → máy tự mở khóa!

---

### Cảnh 4 — Nhiệm Vụ Thưởng Giờ & Xin Thêm Giờ (F1 CÓ THÌ TỐT + NT3)
- **Tính năng cần chứng minh:** Giao nhiệm vụ thưởng giờ, trẻ báo hoàn thành, duyệt cộng phút tự động qua WebSocket, và nút Xin thêm 15 phút trên Tray.
- **Các bước quay:**
  1. Trên Web phụ huynh, mở tab **Nhiệm vụ thưởng giờ (`RewardsPage`)** → giao nhiệm vụ *"Làm xong bài tập Toán"* thưởng **`+15` phút**.
  2. Trên trình duyệt của trẻ (`child-view`), trẻ mở tab **Nhiệm vụ thưởng giờ** → nhập ghi chú *"Con làm xong trang 12 rồi ạ"* → bấm **Con đã làm xong**.
  3. Phụ huynh bấm **Duyệt & Thưởng +15p** → trên VM trong `< 5s` Tray nhận lệnh `add_minutes`, hiện thông báo được thưởng giờ và số phút còn lại tăng thêm 15 phút.
  4. Đồng thời trên Tray UI VM, chuột phải bấm **"Xin thêm 15 phút"** → quay sang Web tab **Yêu cầu từ trẻ (`RequestsPage`)** thấy đơn xuất hiện → bấm **Duyệt** hoặc **Từ chối**.

---

### Cảnh 5 — Chặn Ứng Dụng Theo SHA-256, Đường Dẫn & Chế Độ Whitelist (F2, NT4)
- **Tính năng cần chứng minh:** Đổi tên `notepad.exe` → `game.exe` vẫn bị chặn theo SHA-256, ưu tiên `hash > path > name`, popup NT4 không im lặng, chế độ Whitelist.
- **Các bước quay:**
  1. Trên VM, chạy PowerShell lấy mã băm SHA-256 của `notepad.exe`:
     ```powershell
     (Get-FileHash "C:\Windows\System32\notepad.exe" -Algorithm SHA256).Hash
     ```
  2. Trên Web `PolicyEditorPage`, trong khung **Kiểm soát Ứng dụng nâng cao**, chọn **`Chặn (Block)`** + **`SHA-256 Hash`**, dán chuỗi 64 ký tự hex vừa lấy, nhập lý do *"Không chơi game giờ học"*, bấm **+ Thêm** rồi **Lưu & Áp dụng**.
  3. Trên VM, mở file **`game.exe`** (chính là bản copy của `notepad.exe` — đã đổi tên!) → sau 1–3 giây `game.exe` tự bị đóng và hiện popup **NT4** ghi rõ tên ứng dụng, lý do *"Không chơi game giờ học"* và *"Luật do Phụ huynh cài đặt"*.
  4. *(Tùy chọn ngắn 15s)*: Chuyển dropdown sang **Whitelist**, giữ rule `Allow` cho trình duyệt/Word, bấm Lưu → mở một app không có trong danh sách (ví dụ `calc.exe`) chứng minh bị chặn kèm popup minh bạch, sau đó chuyển lại **Blacklist** để tiếp tục các cảnh sau.

---

### Cảnh 6 — Lọc Web DNS Proxy `127.0.0.1:53`, SafeSearch, NT6 & Chống Lách Luật Mạng (F2, NT3, NT6)
- **Tính năng cần chứng minh:** DNS Proxy tại `127.0.0.1:53`, chặn domain + subdomain, 0 dương tính giả trên giáo dục, SafeSearch CNAME + A + `AAAA` NODATA, NT6 khẩn cấp, Firewall chống DoT/DoH/DNS ngoài/VPN/sửa `hosts`, báo chặn nhầm NT3.
- **Các bước quay:**
  1. Mở **Wireshark** trên VM (lọc `dns`), đồng thời mở CMD:
     - `nslookup facebook.com 127.0.0.1` và `nslookup m.facebook.com 127.0.0.1` → cả domain gốc và subdomain đều trả `Non-existent domain` (`NXDOMAIN`); Tray hiện popup **NT4** kèm nút **"Báo trang bị chặn nhầm"**.
     - Thử mở 1 trang giáo dục (`khanacademy.org` hoặc `edu.vn`) → phân giải IP bình thường (**0 dương tính giả**).
     - **Báo chặn nhầm (NT3):** Bấm **"Báo trang bị chặn nhầm"** trên Tray (ví dụ nhập trang bị chặn thử `example.org` đã thêm vào custom block trước đó) → phụ huynh bấm **Duyệt** trên `RequestsPage` → trang đó tự động được thêm vào **Whitelist** (`custom_allowed_domains`) và truy cập lại được ngay!
     - **SafeSearch & Chống leak IPv6:**
       - `nslookup www.google.com 127.0.0.1` → trả `CNAME forcesafesearch.google.com` (`216.239.38.120`).
       - `nslookup -type=AAAA www.google.com 127.0.0.1` → trả **`NODATA`** (không trả bản ghi AAAA để trình duyệt không nhảy qua IPv6 né SafeSearch).
       - Mở Google trên trình duyệt VM → thấy badge **SafeSearch đang bật** (hoặc bị khóa bởi quản trị).
  2. **Phần ẩn — An toàn khẩn cấp NT6:**
     - Khóa máy VM từ Web (**Khóa ngay**), chạy `nslookup tongdai111.vn 127.0.0.1` và `nslookup moet.gov.vn 127.0.0.1` → **vẫn phân giải IP thành công**, và các tiến trình trợ năng (`osk.exe`) / gọi khẩn cấp không bao giờ bị kill.
  3. **Phần ẩn — Chống lách luật mạng (`dns_proxy` + `firewall/`):**
     - Chạy `ipconfig /all` trên VM → thấy DNS Server đã bị khóa về `127.0.0.1` và `::1`.
     - Mở Chrome/Edge vào `chrome://settings/security` → thấy **Use secure DNS (DoH)** bị vô hiệu hóa bởi chính sách trình duyệt (`DnsOverHttpsMode=off`).
     - Chạy thử `nslookup google.com 8.8.8.8` (khi bật `DNSLockdown` / `netsh advfirewall`) → thấy rule `OpenGuardKids_*` chặn truy vấn DNS ra ngoài cổng 53, chỉ cho phép đi qua DNS Proxy nội bộ.
     - Quay ngắn kết quả chạy test `pytest tests/test_dns_evasion.py tests/test_vpn_proxy_detect.py -v` (hoặc chèn thử 1 dòng giả vào `hosts` / bật adapter VPN) để chứng minh `HostsGuard` & `VpnProxyMonitor` phát hiện ngay.

---

### Cảnh 7 — Điều Khiển Khẩn `< 5s` & Chế Độ Ngoại Tuyến 3 Ngày (2.3, F4)
- **Tính năng cần chứng minh:** WebSocket lệnh khẩn `< 5s`, đệm sự kiện offline với `idempotency_key` không đếm trùng, chính sách hết hạn offline 3 ngày Fail-Closed.
- **Các bước quay:**
  1. Đặt 2 màn hình song song (Web Host + VM): phụ huynh bấm **Khóa ngay**, **Mở khóa**, **+15 phút** → đếm giây thực tế trên video thấy VM khóa/hiện thông báo trong **1–3 giây (`< 5s`)**.
  2. **Phần ẩn — Offline & Đồng bộ chống trùng:**
     - Ngắt mạng Hyper-V VM (Disconnect Virtual Switch trong Hyper-V hoặc tắt card mạng trong VM).
     - Mở vài app trên VM → chạy IPC `/status` cho thấy `online: False` và **`pending_events` tăng dần** (Agent vẫn áp policy đệm trong `ogk_agent.db`, vẫn chặn app/web bình thường!).
     - Kết nối mạng lại → sau ≤ 30s (`EventSyncWorker`), chạy lại `/status` thấy `pending_events` giảm về `0` và sự kiện xuất hiện trên báo cáo Web đúng 1 lần nhờ `idempotency_key`.
  3. **Phần ẩn — Fail-Closed sau 3 ngày mất mạng:**
     - Chạy nhanh lệnh kiểm thử tích hợp `pytest tests/integration/test_offline_failclosed.py -v` (từ `openguard-server`) để chứng minh sang ngày thứ 4 ngoại tuyến hệ thống siết 50% quota và chỉ mở Giáo dục + NT6.

---

### Cảnh 8 — Minh Bạch Hai Chiều (`child-view` Thực), Báo Cáo & Audit Log Đầy Đủ (F3, F4, F5)
- **Tính năng cần chứng minh:** Lược đồ tối giản NT2 (không lưu URL đầy đủ), màn hình trẻ trên Tray + Web `child-view` đăng nhập thực bằng mã 8 ký tự, chống IDOR ở tầng truy vấn, Audit Log hiển thị cả `old_value` và `new_value`.
- **Các bước quay:**
  1. Trên Web phụ huynh, vào **Tổng quan**, bấm **Mã Trẻ em** (`POST /auth/child-view-code`) → nhận mã 8 ký tự.
  2. Mở **tab Ẩn danh** (hoặc trình duyệt khác), vào `http://localhost:5173`, chọn tab **Trẻ em (Chỉ đọc)** → nhập mã 8 ký tự (`POST /auth/child-login`).
  3. Quay rõ trên phiên `child-view` thật:
     - Chỉ có menu: **Hôm nay em đã dùng gì**, **Nhiệm vụ thưởng giờ**, **Nhật ký Audit** (không có nút sửa luật, khóa máy hay xóa dữ liệu!).
     - So sánh số liệu ở `child-view` Web, trang `/transparency` trên Tray UI (chuột phải Tray → *"Hôm nay em đã dùng gì?"*), và trang **Báo cáo** của Phụ huynh → **trùng khớp 100%** (biểu đồ 7 ngày, theo giờ, heatmap 15 phút, Top 10 App đã hiện tên thân thiện từ `.exe`, Top 10 Domain chỉ có tên miền cấp 2 như `khanacademy.org`, không có path/query URL).
  4. Mở tab **Nhật ký Audit (`AuditPage`)**: quay rõ các cột **Thời gian, Vai trò, Hành động, Giá trị cũ (`old_value`), Giá trị mới (`new_value`), Địa chỉ IP** — bấm *Xem chi tiết* của một dòng `Cập nhật Luật & Lịch` để thấy rõ giá trị trước và sau khi đổi.
  5. **Chống IDOR (Phần ẩn):** Mở DevTools Console trên tab `child-view` thử gọi `fetch("/reports/<ID_BE_KHAC>/daily")` hoặc `fetch("/policy/<DEV_ID>", {method: "POST", ...})` → Server trả **`403 Forbidden`** ngay tại tầng truy vấn!

---

### Cảnh 9 — Xóa Toàn Bộ Dữ Liệu (F3), Bảo Vệ Chống Vô Hiệu Hóa & Tray Watchdog (F5, NT1)
- **Tính năng cần chứng minh:** Xóa sạch dữ liệu 2 phía (Server + `ogk_agent.db`), 4 loại `DeviceAlert`, và cơ chế dừng giám sát khi mất Tray (không theo dõi ngầm).
- **Các bước quay:**
  1. **Xóa toàn bộ dữ liệu (F3 Privacy):** Trên trang **Báo cáo** của phụ huynh, bấm nút đỏ **Xóa toàn bộ dữ liệu** → xác nhận → kiểm tra báo cáo Web về 0, đồng thời mở `ogk_agent.db` (hoặc `/status` / `/transparency`) trên VM thấy lịch sử cục bộ cũng đã bị xóa sạch bởi lệnh `wipe_local_cache`.
  2. **Phần ẩn 1 — Cảnh báo `child_account_is_admin`:** Đăng nhập VM bằng tài khoản có quyền `Administrators` → trong vòng ≤ 20s, Web Dashboard hiện banner đỏ **CẢNH BÁO AN NINH** nhắc chuyển trẻ về tài khoản Standard.
  3. **Phần ẩn 2 — Cảnh báo `service_manager_stop`:** Mở `services.msc` hoặc PowerShell Admin chạy `sc.exe stop OGKAgent` → lập tức Web hiện banner **CẢNH BÁO NGẮT KẾT NỐI** (`Protection service was stopped from Windows Service Manager.`) và thiết bị chuyển trạng thái ngoại tuyến. *(Sau đó chạy `sc.exe start OGKAgent` bật lại).*
  4. **Phần ẩn 3 — Tray Watchdog (`NT1 / F5 chống lạm dụng`):**
     - Mở Task Manager (hoặc PowerShell Admin) chạy `taskkill /F /IM OGKAgentTray.exe`.
     - Chờ 30 giây (`HEARTBEAT_TIMEOUT_SEC = 30.0`), quay `agent.log` thấy `TrayWatchdog` ghi cảnh báo `CRITICAL` và gọi `stop_enforcement_only()` — chứng minh Agent **tự dừng thực thi** khi không thể hiển thị biểu tượng khay hệ thống, tuyệt đối không theo dõi lén!

---

### Cảnh 10 — Xóa Thiết Bị & Tự Gỡ Cài Đặt (`Revoke` + Self-Uninstall)
- **Tính năng cần chứng minh:** Danh sách thu hồi thiết bị (F5) và Agent tự dọn sạch khi phụ huynh gỡ máy.
- **Các bước quay:**
  1. Trên Web **Tổng quan**, bấm **Xóa máy** trên thiết bị VM (`POST /enroll/revoke/{device_id}`).
  2. Chuyển ngay sang màn hình VM (để sẵn `services.msc` + thư mục cài Agent + `agent.log`):
     - Trong vòng ≤ 20s, heartbeat nhận `401` kèm header `X-Device-Revoked: 1`.
     - Agent mở khóa máy (nếu đang khóa), dừng toàn bộ worker, xóa sạch dữ liệu cục bộ, gỡ bỏ Windows Service `OGKAgent` và tự xóa cài đặt!

---

## 3. Checklist Kiểm Tra Nhanh Trước Khi Nộp Clip

Đánh dấu kiểm tra để chắc chắn video không bỏ sót bất kỳ phần đã code nào:

| Nhóm | Hạng mục phải có trong clip | Đã quay? |
|---|---|---|
| **NT1–NT6** | Toast khởi động + menu Tray không nút Thoát (NT1); không lưu URL đầy đủ (NT2); Xin thêm giờ & Báo chặn nhầm (NT3); Popup giải thích rõ khi chặn app/web (NT4); màn hình trẻ Tray + Web `child-view` + Audit (NT5); `tongdai111.vn`/`moet.gov.vn` vẫn mở khi khóa máy (NT6) | ☐ |
| **F1 (Thời gian)** | Hạn mức ngày (test 3p + cảnh báo 10/5/1 + ân hạn 60s); Lịch 7×48 khóa `≤ 5s`; **`Win + L` dừng đếm**; **Idle 5 phút (`300s`) dừng đếm**; **Chỉnh lùi đồng hồ 3h không tăng quota**; **Ngân sách nhóm + `study` không trừ quota ngày**; **Nhiệm vụ thưởng giờ (`RewardsPage`)** | ☐ |
| **F2 (Lọc App/Web)** | **Đổi tên `notepad.exe` → `game.exe` vẫn chặn bằng SHA-256** + Whitelist/Blacklist; Popup NT4; DNS Proxy `127.0.0.1:53` chặn domain + subdomain, 0 dương tính giả giáo dục; **SafeSearch CNAME + `AAAA` NODATA**; Firewall/DoH/hosts/VPN | ☐ |
| **F3 (Báo cáo/Riêng tư)** | Biểu đồ ngày/tuần, heatmap 15p, Top 10 App (tên thân thiện), Top 10 Domain (`eTLD+1`); Nút **Xóa toàn bộ dữ liệu** xóa cả Server & `ogk_agent.db` | ☐ |
| **F4 (Điều khiển/Audit)** | Lệnh khẩn WebSocket `< 5s`; Chế độ Offline + sync không trùng (`idempotency_key`); Chữ ký **Ed25519** từ chối sửa policy cục bộ; Audit Log đủ **Giá trị cũ (`old_value`) + Giá trị mới (`new_value`) + IP** | ☐ |
| **F5 (Bảo mật)** | Admin tạo phụ huynh + khóa 5 lần sai + mở khóa; **TOTP 2FA (QR + OTP + Backup code)**; **Phiên `child-view` thật (mã 8 ký tự) + chống IDOR `403`**; ACL `ProgramData` + DPAPI (`*_enc`) + Cert Pinning; **4 loại `DeviceAlert`**; **Kill Tray → Watchdog tự dừng**; **Xóa máy → Tự gỡ** | ☐ |
