# 02 — Kịch bản Chi tiết: Edge Cases, Chống lách luật & Tự bảo vệ (`EC-01` → `EC-10`)

> **Mục tiêu:** Tài liệu kiểm thử biên sâu để quay bổ sung hoặc đối chiếu khi giảng viên hỏi kỹ về bảo mật, chống gian lận, ngoại tuyến và kiến thức mạng.  
> **Lệnh chuẩn bị sẵn trên PowerShell Admin của VM (dùng cho `EC-03`, `EC-04`, `EC-08`, `EC-09`):**
> ```powershell
> # Cửa sổ 1: Theo dõi log Agent
> Get-Content "C:\ProgramData\OpenGuardKids\data\logs\agent.log" -Wait -Tail 25
>
> # Cửa sổ 2: Hàm st đọc trạng thái bộ đếm qua IPC :17321
> $tok = (Get-Content "C:\ProgramData\OpenGuardKids\ipc\ipc_token.txt" -Raw).Trim()
> function st { Invoke-RestMethod -Uri "http://127.0.0.1:17321/status" -Headers @{ "X-IPC-Token" = $tok } | Select-Object -ExpandProperty data }
> ```

---

## EC-01 — Mật khẩu yếu (`< 10` ký tự), Khóa Brute-force (`HTTP 423`) & Mở khóa Admin
* **Tham chiếu:** `ADMIN-DEMO-03`, `AUTH-LOGIN-*`, `ADMIN-DEMO-04`
* **Điều kiện:** Chưa khóa tài khoản `phuhuynh01@example.com`; mở sẵn DevTools → Network trên trình duyệt Host.
* **Các bước chi tiết:**
  1. Ở trang Admin, thử tạo phụ huynh với mật khẩu `1234567` (`7` ký tự).
  2. Đăng xuất Admin → tại màn hình Đăng nhập nhập sai mật khẩu `phuhuynh01@example.com` **5 lần liên tiếp**, rồi nhập thử **lần thứ 6** (kể cả nhập đúng mật khẩu).
  3. Đăng nhập lại **Admin** (`admin@example.com` / `Pass1234!`) → bấm **Mở khóa**.
* **Kết quả cần quan sát:**
  * Bước 1: Hiện lỗi đỏ ngay dưới ô *Mật khẩu tạm* (*"Mật khẩu phải có ít nhất 10 ký tự (hiện có 7 ký tự)."*), không dùng tooltip che nút.
  * Bước 2: Lần thứ 5 đặt `locked_until = now + 15 phút` trong DB; từ lần thứ 6 trở đi server trả ngay **`HTTP 423`** (chặn trước bước kiểm tra mật khẩu).
  * Bước 3: Trang Admin hiện đồng thời **`Đang khóa` + nút `Mở khóa`** (kèm `Chờ đổi mật khẩu` nếu chưa đổi pass); bấm Mở khóa xong `must_change_password` vẫn được giữ nguyên nếu user chưa đổi pass.

---

## EC-02 — Kiểm tra 3 lớp Bảo mật cục bộ trên máy trẻ (ACL, DPAPI, Certificate Pinning)
* **Tham chiếu:** `AG-INS-03`, `AG-INS-04`, `AG-INS-EDGE-03`
* **Điều kiện:** Agent đã cài xong trên VM; mở 1 cửa sổ CMD quyền **Standard User** và 1 PowerShell quyền **Administrator**.
* **Các bước chi tiết:**
  1. Trên CMD **Standard User**: chạy `dir C:\ProgramData\OpenGuardKids\data`.
  2. Trên PowerShell **Administrator**:
     ```powershell
     icacls C:\ProgramData\OpenGuardKids\data
     Get-Content C:\ProgramData\OpenGuardKids\data\agent_config.json
     Get-ChildItem "C:\Program Files\OpenGuardKids\certs"
     ```
* **Kết quả cần quan sát:**
  * Standard User bị Windows chặn **`Access is denied`** (`icacls` chỉ có `SYSTEM` và `Administrators`).
  * `agent_config.json` chỉ lưu `access_token_enc` / `refresh_token_enc` bắt đầu bằng `AQAAANCMnd…` (Windows DPAPI `CRYPTPROTECT_LOCAL_MACHINE`), **không có JWT thô**.
  * Thư mục `certs/` trên VM chỉ chứa `ca.crt` và `server.crt` — **tuyệt đối không có** `ca.key`, `server.key` hay `policy_ed25519_private.pem`.

---

## EC-03 — Khóa màn hình (`Win + L`) không bị trừ thời gian sử dụng
* **Tham chiếu:** `AG-ENF-02`
* **Điều kiện:** Agent & Tray đang chạy ở tài khoản Standard User trên VM.
* **Các bước chi tiết:**
  1. Chạy `st` trên PowerShell Admin, ghi lại giá trị `quota_used_sec` (ví dụ `X`).
  2. Bấm **`Win + L`** khóa màn hình VM, nhìn đồng hồ góc màn hình đợi đúng **30 giây**.
  3. Đăng nhập lại VM và chạy `st` lần nữa.
* **Kết quả cần quan sát:**
  * Tray báo `"session_locked": true` mỗi `1.0` giây (`TRAY_HEARTBEAT_INTERVAL_SEC`), `ScreenTimeCounter` bỏ qua không cộng tick `5s` khi máy khóa.
  * `quota_used_sec` sau 30 giây gần như giữ nguyên (`X` hoặc lệch tối đa 1 tick `5s` lúc thao tác).

---

## EC-04 — Chống tua lùi đồng hồ hệ thống 3 giờ (`ClockGuard`)
* **Tham chiếu:** `AG-ENF-06`, `AG-ENF-EDGE-03`, `PAR-OV-EDGE-08`
* **Điều kiện:**
  * Trong **Hyper-V Manager** (trên Host): chuột phải VM → *Settings* → *Integration Services* → **bỏ tick `Time synchronization`**.
  * Web Host đang mở trang **Tổng quan** (dễ thấy banner đầu trang).
* **Các bước chi tiết:**
  1. Ghi nhớ số phút còn lại trên Tray VM.
  2. Trên PowerShell Admin của VM chạy lệnh lùi giờ 3 tiếng:
     ```powershell
     Set-Date (Get-Date).AddHours(-3)
     ```
     *(Hoặc vào Windows Settings → tắt `Set time automatically` → Change lùi 3 giờ.)*
  3. Theo dõi Tray, `agent.log` và Web Host trong vòng `≤ 20` giây.
  4. **Ngay sau khi quay xong cảnh này**, trả lại giờ đúng cho VM:
     ```powershell
     Set-Date (Get-Date).AddHours(3)
     ```
     và bật lại *Time synchronization* / *Set time automatically*.
* **Kết quả cần quan sát (3 điểm đồng thời):**
  * Thời gian còn lại trên Tray **không tăng thêm**.
  * `agent.log` ghi nhận `ClockGuard` phát hiện độ lệch `> 120s` (dựa vào `GetTickCount64()` / monotonic anchor).
  * Đầu trang Web Host bật banner đỏ **CẢNH BÁO AN NINH** (`clock_tamper_detected`).

---

## EC-05 — Chống lách lọc web: IPv6, DoH trình duyệt, DNS `8.8.8.8` & File `hosts`
* **Tham chiếu:** `AG-NET-03`, `AG-NET-05`, `AG-NET-06`, `AG-NET-EDGE-01`
* **Điều kiện:** Agent đang chạy trên VM, DNS Proxy lắng nghe `127.0.0.1:53`.
* **Các bước chi tiết:**
  1. Trên CMD VM chạy lần lượt:
     ```bat
     ipconfig /all
     nslookup -type=AAAA www.google.com 127.0.0.1
     nslookup google.com 8.8.8.8
     ```
  2. Mở Chrome/Edge trên VM vào `chrome://policy` hoặc `chrome://settings/security`.
  3. *(Tùy chọn)* Mở `wf.msc` xem các rule `OpenGuardKids_*`; hoặc dùng PowerShell Admin thêm 1 dòng giả vào `C:\Windows\System32\drivers\etc\hosts` để kiểm tra `HostsGuard` trong `agent.log` rồi **xóa ngay dòng đó**.
* **Kết quả cần quan sát:**
  * `ipconfig /all` chỉ rõ DNS Server trỏ về `127.0.0.1`.
  * Truy vấn `AAAA` của `www.google.com` trả **NODATA** (ngăn trình duyệt nhảy qua IPv6 né SafeSearch).
  * `nslookup google.com 8.8.8.8` bị **timeout** do Windows Firewall `OpenGuardKids_*` chặn DNS ngoài cổng 53 & DoT/DoH công cộng.
  * `chrome://settings/security` hiển thị *Use secure DNS (DoH)* đã bị khóa tắt theo chính sách hệ thống.

---

## EC-06 — Danh mục tùy chỉnh (Custom Category) & Chống trùng lặp
* **Tham chiếu:** `PAR-POL-09`, `PAR-POL-EDGE-06`
* **Điều kiện:** Đang mở trang **Luật & Lịch** trên Web Host.
* **Các bước chi tiết:**
  1. Tạo nhóm tùy chỉnh **"Giải trí thêm"** thêm domain `example.com` và app `mspaint.exe` → **Lưu & Áp dụng**.
  2. Thử tạo thêm 1 nhóm trùng tên `GIẢI TRÍ THÊM` (hoặc `gaming`) và thử nhập trùng `example.com` ở nhóm khác.
  3. Trên VM kiểm tra `nslookup example.com 127.0.0.1` và mở `mspaint.exe`.
  4. **Sau khi test xong:** tắt hoặc xóa nhóm **"Giải trí thêm"** rồi bấm **Lưu & Áp dụng**.
* **Kết quả cần quan sát:**
  * Nhóm trùng tên / trùng domain bị UI & Server chặn (`HTTP 422`).
  * Khi bật nhóm: `example.com` trả `NXDOMAIN`, `mspaint.exe` bị đóng kèm popup.

---

## EC-07 — Chống IDOR & Giới hạn ghi của phiên `child-view` (`403` / `404`)
* **Tham chiếu:** `CV-EDGE-*`, `PAR-OV-EDGE-05`
* **Điều kiện:** Đang đăng nhập phiên ẩn danh `child-view` của `Bé An`.
* **Các bước chi tiết:** Mở DevTools → Console trên tab `child-view`, chạy 2 lệnh:
  ```js
  fetch("/reports/00000000-0000-0000-0000-000000000000/daily", { credentials: "include" })
    .then(r => console.log("Read other child:", r.status));
  fetch("/policy/00000000-0000-0000-0000-000000000000", { method: "POST", credentials: "include" })
    .then(r => console.log("Write policy:", r.status));
  ```
* **Kết quả cần quan sát:**
  * Đọc hồ sơ trẻ khác trả **`403`** (`child-view` chỉ xem được đúng `session.child_id`, với phụ huynh khác gia đình trả **`404`** để chống dò ID).
  * Thao tác ghi từ `child-view` bị từ chối **`403`** ngay từ tầng API/RBAC.

---

## EC-08 — Tắt Wi-Fi / Ngắt mạng chơi game offline (`AG-ENF-EDGE-09` & `AG-ENF-EDGE-02`)
* **Tham chiếu:** `AG-ENF-EDGE-02`, `AG-ENF-EDGE-09`
* **Điều kiện:** Policy có rule chặn SHA-256 `game.exe` (đã đồng bộ xuống `policy_cache` trước khi ngắt mạng); Web không khóa máy.
* **Các bước chi tiết:**
  1. Trên Hyper-V chọn **Disconnect** card mạng của VM (hoặc tắt Wi-Fi trong VM).
  2. Chạy `st` thấy `online : False`.
  3. **Nhánh 1 (game đã vào `blacklist`):** Mở `game.exe` trên Desktop.
  4. **Nhánh 2 (game/app chưa vào `blacklist`):** Mở `wordpad.exe` / app ngoài `study` trong 30–60 giây và chạy `st`.
  5. **Bật lại card mạng** cho VM, đợi `≤ 30s`, chạy `st` và kiểm tra Báo cáo trên Web.
* **Kết quả cần quan sát:**
  * Dù mất mạng: `game.exe` **vẫn bị kill ngay lập tức** tại chỗ + hiện popup NT4 + xếp hàng `blocked_app` vào `pending_events`.
  * App chưa có trong `blacklist` vẫn mở được ở chế độ `blacklist`, nhưng `ScreenTimeCounter` **vẫn trừ `quota_used_sec` bình thường** và khóa máy nếu hết giờ *(còn nếu bật `whitelist` thì bị kill ngay dù offline)*.
  * Trong lúc mất mạng `pending_events` tăng dần; khi có mạng lại `EventSyncWorker` đẩy batch lên Server, `pending_events` về **`0`**, báo cáo trên Web hiển thị **đúng 1 lần** nhờ `idempotency_key` UUIDv4.

---

## EC-09 — Tự bảo vệ Service, Watchdog không chạy ẩn & Cảnh báo tài khoản Admin
* **Tham chiếu:** `AG-PROT-01`, `AG-PROT-02`, `AG-PROT-03`, `AG-PROT-EDGE-01`
* **Điều kiện:** Đang mở 2 cửa sổ PowerShell Admin trên VM (`agent.log` và lệnh `sc`), Agent & Tray đang chạy bình thường.
* **Các bước chi tiết:**
  1. **Kill nóng Service:** `taskkill /F /IM OGKAgent.exe` → chạy lặp `sc query OGKAgent` mỗi 2 giây.
  2. **Stop chủ động qua Service Manager:** `sc.exe stop OGKAgent` → quan sát Web Host (≤ 5–10s) → chạy lại `sc.exe start OGKAgent`.
  3. **Kill Tray UI (NT1/F5):** `taskkill /F /IM OGKAgentTray.exe` → theo dõi `agent.log` trong `30–60` giây → bật lại bằng `C:\Program Files\OpenGuardKids\start_hidden.bat`.
  4. *(Tùy chọn nếu đổi sang user Admin trên VM)* Đăng nhập tài khoản **Administrator** có `OGKAgentTray.exe` chạy và đợi `≤ 20s`.
* **Kết quả cần quan sát:**
  * Bước 1: Sau ~**10 giây**, Windows SCM Recovery tự khởi động lại `OGKAgent` (`RUNNING`).
  * Bước 2: Web bật ngay banner đỏ **CẢNH BÁO NGẮT KẾT NỐI** (`service_manager_stop`).
  * Bước 3: `TrayWatchdog` phát hiện mất heartbeat từ Tray quá `30s`, ghi log `CRITICAL` và gọi `stop_enforcement_only()` **ngừng thực thi** (không bao giờ chạy ẩn theo dõi lén).
  * Bước 4: Tray kiểm tra SID `S-1-5-32-544`, gửi cờ `child_account_is_admin` lên Web hiện cảnh báo đỏ khuyến cáo chuyển về Standard User.

---

## EC-10 — Các case dài ngày / kiểm chứng bằng Unit Test (trình bày miệng khi vấn đáp)

| Mục | Hành vi hệ thống | File kiểm thử tự động chứng minh |
|---|---|---|
| **Offline `>= 3` ngày (*Fail-closed có giới hạn*)** | `< 3` ngày dùng nguyên `policy_cache`. Từ ngày thứ `>= 3`: giảm 50% `quota` (tối thiểu `30` phút/ngày), DNS chỉ cho phép nhóm `education` + danh sách khẩn cấp **NT6** (`tongdai111.vn`, `moet.gov.vn`...). | `openguard-server/tests/integration/test_offline_failclosed.py`, `openguard-agent/tests/test_ogk043_fail_mode.py` |
| **Không thao tác `>= 5` phút (`Idle = 300s`)** | Tray gửi `idle_sec` từ `GetLastInputInfo`; quá 300s không thao tác chuột/phím thì ngừng trừ quota, thao tác lại thì đếm tiếp. | `openguard-agent/tests/test_ogk047_idle_detector.py`, `test_clock_guard_and_idle.py` |
| **Tự xóa dữ liệu quá 90 ngày (Retention)** | Server dọn định kỳ các bảng `Event`, `AuditLog`, `ChildRequest`, `DeviceAlert`, `RewardTask` cũ hơn 90 ngày. | `openguard-server/tests/test_e8_dashboard_reports.py::test_retention_90_days_deletes_only_expired_records` |
| **Từ chối Policy bị sửa tay (`Ed25519`)** | Mọi thay đổi thủ công trong `policy_cache` thiếu chữ ký hợp lệ từ Private Key của Server đều bị `PolicyEnforcer` từ chối. | `openguard-agent/tests/test_policy_enforcer.py` |
| **Kill Service liên tiếp > 3 lần (`max_restarts_exceeded`)** | Quá 3 lần tự hồi phục liên tiếp SCM dừng restart và Agent gửi cảnh báo `max_restarts_exceeded` lên Web. | `openguard-agent/tests/test_ogk034_windows_service.py` |
