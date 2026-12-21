# 10 — Flow Quay Video Test Xuyên Suốt (1 clip liền mạch)

> **Điều hướng nhanh:** [09 Quay clip chi tiết](./09_huong_dan_quay_clip_demo.md) · [03 Hướng dẫn test](./03_huong_dan_test_tinh_nang.md) · [Test cases](./Testcase/) · [Liên hệ lý thuyết](./lien_he_do_an_voi_ly_thuyet.md)

Tài liệu này là **kịch bản quay 1 video duy nhất**, đi theo đúng hành trình thật của người dùng:

> Admin tạo tài khoản → Phụ huynh đổi mật khẩu lần đầu + bật 2FA → Đồng thuận & cài Agent trên máy trẻ → Quản lý thời gian → Chặn app / web → Lệnh khẩn & minh bạch với trẻ → Mất mạng → Chống vô hiệu hóa → Xóa dữ liệu & gỡ máy.

- **Tổng thời lượng quay thô:** khoảng **38–45 phút** (đã tính các đoạn chờ). Sau khi dựng (tua nhanh các đoạn chờ 8x–16x) còn khoảng **22–28 phút**.
- **Nguyên tắc:** những mục **cần chờ rất lâu, khó dựng lại, hoặc chỉ chứng minh được bằng lý thuyết/unit test** thì **không quay**. Chúng được gom ở **[Phần cuối — Danh sách báo thầy / nói miệng](#phần-cuối--danh-sách-báo-thầy--nói-miệng)** để bạn chỉ cần nói khi thầy hỏi.
- Mỗi bước ghi theo 3 cột ý: **Làm gì** → **Phải thấy gì trên màn hình** → **Nói gì** (gợi ý, nói ngắn).
- Mã tham chiếu `PAR-…`, `AG-…`, `AUTH-…` là test case tương ứng trong [`guide/Testcase/`](./Testcase/) để đối chiếu khi viết báo cáo.

---

## 0. Chuẩn bị TRƯỚC khi bấm quay

### 0.1. Bố cục màn hình (quan trọng nhất)

Quay **toàn màn hình Host**, trong đó chia 2 vùng để người xem thấy cả hai máy cùng lúc:

| Vùng | Nội dung |
|---|---|
| **Bên trái (~60%)** | Cửa sổ **Hyper-V VM** (máy trẻ), để chế độ cửa sổ, không full-screen. |
| **Bên phải (~40%)** | Trình duyệt Host (Web phụ huynh) + 1 đồng hồ bấm giờ nhỏ (ví dụ đồng hồ của Windows hoặc `time.is`) đặt ở góc. |

Nếu cần cận cảnh VM thì phóng to cửa sổ VM rồi thu lại, đừng đổi kích thước liên tục.

### 0.2. Tài khoản & dữ liệu

| Việc | Giá trị |
|---|---|
| Admin | `admin.demo@example.com` / mật khẩu `ADMIN_PASSWORD` trong `.env` |
| Phụ huynh mới (tạo ngay trong video) | email bất kỳ, ví dụ `demo.phuhuynh1@example.com`; mật khẩu tạm **≥ 10 ký tự** (ví dụ `TamThoi12345!`) |
| Mật khẩu mới phụ huynh đặt lúc bị ép đổi | ví dụ `MatKhauMoi2026!` |
| Hồ sơ trẻ | tên bất kỳ, ví dụ `Bé An` |
| Điện thoại | đã cài sẵn Google/Microsoft Authenticator (để quét QR 2FA) |
| VM | 1 tài khoản **Standard User** (dùng quay chính) + giữ mật khẩu 1 tài khoản **Administrator** |
| File giả | copy `C:\Windows\System32\notepad.exe` → Desktop VM thành **`game.exe`** |

> Nên **dùng tài khoản phụ huynh mới tạo** xuyên suốt video để câu chuyện liền mạch. Báo cáo sẽ chỉ có dữ liệu của chính lần quay này (vài phút) — vẫn đủ để chứng minh biểu đồ, Top App, Top Domain.

### 0.3. Trạng thái ban đầu cần đảm bảo

- Server HTTPS `:8443` và React Web `:5173` đang chạy trên Host (theo [01](./01_huong_dan_chay_du_an.md)).
- VM đã **gỡ sạch** bản cài cũ (không còn service `OGKAgent`), đồng hồ VM khớp Host, `Test-NetConnection <HOST_VETH_IP> -Port 8443` thành công.
- Chứng chỉ TLS đã sinh đúng IP Host hiện tại (`generate_lab_certs.py --ip <HOST_VETH_IP>` — xem [04](./04_cert.md)). **Nếu Host vừa reboot, IP Default Switch có thể đã đổi** → sinh lại trước khi quay.
- Mở sẵn **PowerShell (Run as administrator) trên VM** với 2 lệnh dùng suốt video:

```powershell
# (1) Log Agent theo thời gian thực
Get-Content "C:\ProgramData\OpenGuardKids\data\logs\agent.log" -Wait -Tail 25
```

```powershell
# (2) Trạng thái bộ đếm từ IPC — dùng nhiều lần, nên lưu thành hàm st
$tok = (Get-Content "C:\ProgramData\OpenGuardKids\ipc\ipc_token.txt" -Raw).Trim()
function st { Invoke-RestMethod -Uri "http://127.0.0.1:17321/status" -Headers @{ "X-IPC-Token" = $tok } | Select-Object -ExpandProperty data }
```

> Hai lệnh trên chỉ chạy được **sau khi cài Agent** (Chặng 3). Hãy chuẩn bị sẵn nội dung trong Notepad để dán nhanh.

### 0.4. Quay thử 1 lần (dry-run) — đừng bỏ qua

Trước khi quay thật, chạy thử riêng 3 điểm hay lệch:
1. **Cảnh báo 10/5/1 phút** với hạn mức 3 phút: mốc 10 và 5 phút có thể không hiện vì quota ban đầu đã nhỏ hơn mốc. Nếu muốn thấy đủ 3 mốc thì đặt **12 phút** và tua nhanh phần chờ; còn nếu chỉ muốn nhanh thì đặt **3 phút** và nói miệng 2 mốc đầu (xem mục báo thầy).
2. **Chỉnh lùi giờ VM** (ClockGuard): Hyper-V có thể tự đồng bộ lại giờ → tắt *Time synchronization* trong Integration Services của VM và tắt *Set time automatically* trong Windows trước khi quay.
3. **Pytest trước khi quay**: cả bộ test `openguard-agent` (**240 passed**) và `openguard-server` (**197 passed**, đã bổ sung `GET /reports/{child_id}/current-policy` vào `docs/api_contract.md`) đều chạy xanh toàn bộ. Nếu muốn quay nhanh ở Chặng 13 thì có thể chỉ chạy các file trọng tâm hoặc chạy cả bộ server (`~75s`).

### 0.5. Bảng tổng quan các chặng

| Chặng | Nội dung | Máy | Thời lượng thô |
|---|---|---|---|
| 1 | Admin tạo tài khoản, chống brute-force, ép đổi mật khẩu lần đầu | Web | ~5′ |
| 2 | TOTP 2FA + mã khôi phục | Web + điện thoại | ~3′ |
| 3 | Đồng thuận NĐ 13/2023, tải gói, cài Agent, kiểm tra bảo mật cục bộ | Web + VM | ~7′ |
| 4 | Tray minh bạch (NT1), đếm giờ từng giây, `Win+L`, ClockGuard | VM + Web | ~6′ |
| 5 | Chính sách thời gian: nhóm app `study`/`game`, lịch tuần 7×48 | Web + VM | ~4′ |
| 6 | Chặn ứng dụng SHA-256 + popup NT4 | Web + VM | ~3′ |
| 7 | Lọc web DNS, SafeSearch, danh mục tùy chỉnh, chống lách luật mạng | VM + Web | ~5′ |
| 8 | Hết giờ → ân hạn 60s → khóa; NT6 khi máy khóa; lệnh khẩn `< 5s`; xin thêm giờ / báo chặn nhầm; nhiệm vụ thưởng | Web + VM | ~8′ |
| 9 | `child-view` (mã trẻ), báo cáo, Audit Log, chống IDOR | Web | ~4′ |
| 10 | Mất mạng ngắn: đệm sự kiện & đồng bộ không trùng | VM + Web | ~3′ |
| 11 | Chống vô hiệu hóa: kill service, stop service, kill Tray (Watchdog) | VM + Web | ~4′ |
| 12 | Xóa toàn bộ dữ liệu (F3), Xóa máy → Agent tự gỡ | Web + VM | ~3′ |
| 13 | Chạy test tự động (bằng chứng cuối) & kết thúc | Host | ~2′ |

---

## Chặng 1 — Admin tạo tài khoản, chống brute-force, ép đổi mật khẩu lần đầu *(~5′)*

> Test case: `ADMIN-DEMO-…`, `AUTH-LOGIN-…`, `AUTH-PW-DEMO-…`.

**Bước 1.1 — Admin đăng nhập, tạo tài khoản phụ huynh**
- *Làm gì:* Vào `http://localhost:5173` → đăng nhập **Admin** → trang **Quản trị tài khoản**. Nhập email + mật khẩu tạm **ngắn (< 10 ký tự)** → bấm tạo.
- *Phải thấy:* hệ thống **từ chối** vì mật khẩu quá ngắn. Sửa thành mật khẩu ≥ 10 ký tự → tạo thành công, tài khoản mới xuất hiện trong danh sách.
- *Nói:* "Tài khoản phụ huynh do Admin cấp, mật khẩu phải từ 10 ký tự. Mật khẩu này chỉ là mật khẩu tạm."

**Bước 1.2 — Tạo hồ sơ trẻ cho phụ huynh đó**
- *Làm gì:* Ngay trong trang Admin, thêm 1 hồ sơ trẻ (`Bé An`) cho tài khoản vừa tạo.
- *Phải thấy:* hồ sơ trẻ hiện trong danh sách của phụ huynh.

**Bước 1.3 — Chống brute-force (khóa 15 phút sau 5 lần sai)**
- *Làm gì:* Đăng xuất Admin → ở màn hình đăng nhập, nhập **sai mật khẩu 5 lần liên tiếp** cho tài khoản phụ huynh mới.
- *Phải thấy:* thông báo tài khoản **bị khóa tạm 15 phút** (server trả HTTP `423`). Có thể mở DevTools → Network để quay thấy mã `423`.
- *Nói:* "Sai 5 lần thì khóa 15 phút để chống dò mật khẩu."

**Bước 1.4 — Admin mở khóa**
- *Làm gì:* Đăng nhập lại Admin → ở dòng tài khoản đó bấm **Mở khóa**.
- *Phải thấy:* trạng thái khóa biến mất.

**Bước 1.5 — Phụ huynh đăng nhập lần đầu bị ÉP đổi mật khẩu**
- *Làm gì:* Đăng xuất → đăng nhập phụ huynh bằng **mật khẩu tạm đúng**.
- *Phải thấy:* hệ thống **không vào Tổng quan**, mà chuyển sang màn hình **Đổi mật khẩu** (nút **"Đổi mật khẩu và tiếp tục"**). Thử gõ mật khẩu mới ngắn / trùng mật khẩu cũ → bị từ chối. Nhập `MatKhauMoi2026!` → vào Tổng quan.
- *Nói:* "Vì mật khẩu do Admin đặt nên lần đầu phụ huynh bắt buộc đổi, Admin cũng không biết mật khẩu thật của phụ huynh."
- *(Tùy chọn 10 giây)* Trước khi đổi, đổi thẳng URL sang `/dashboard/...` hoặc gọi 1 API bằng DevTools → bị chặn cho tới khi đổi xong mật khẩu.

---

## Chặng 2 — TOTP 2FA + mã khôi phục *(~3′)*

> Test case: `AUTH-2FA-DEMO-…`.

**Bước 2.1 — Kích hoạt**
- *Làm gì:* Trang **Tổng quan** → thẻ *Bảo mật 2 lớp (TOTP 2FA)* → **Kích hoạt TOTP 2FA** → quét **QR** bằng điện thoại → nhập mã 6 số.
- *Phải thấy:* hiện **8 mã khôi phục dùng 1 lần**. Dừng hình 3 giây cho người xem thấy (không cần đọc to).
- *Nói:* "Mã khôi phục chỉ hiện một lần, dùng khi mất điện thoại."

**Bước 2.2 — Đăng nhập lại có bước 2**
- *Làm gì:* Đăng xuất → đăng nhập → nhập OTP 6 số từ điện thoại.
- *(Tùy chọn)* Lần sau dùng thử **1 mã khôi phục** để đăng nhập, rồi cho thấy mã đó dùng lại bị từ chối.

> **Lưu ý:** 2FA đã bật nên mỗi lần đăng nhập lại phụ huynh về sau đều phải nhập OTP — hãy để điện thoại sẵn.

---

## Chặng 3 — Đồng thuận NĐ 13/2023, tải gói, cài Agent, kiểm tra bảo mật cục bộ *(~7′)*

> Test case: `PAR-OV-03`, `AG-INS-01…05`.

**Bước 3.1 — Đồng thuận bắt buộc**
- *Làm gì:* Tổng quan → mục thêm thiết bị. **Bỏ tick** ô đồng ý Nghị định 13/2023 → bấm **+ Tạo mã ghép đôi**.
- *Phải thấy:* bị chặn. **Tick lại** → bấm tạo → hiện **mã 8 ký tự** kèm đồng hồ đếm ngược 10 phút.
- *Nói:* "Phải có đồng ý của cha mẹ trước khi sinh mã cài đặt. Mã hết hạn sau 10 phút và chỉ dùng được một lần."

**Bước 3.2 — Kiểm tra mạng từ VM (nhanh)**
- *Làm gì:* Trong VM, PowerShell: `Test-NetConnection <HOST_VETH_IP> -Port 8443`.
- *Phải thấy:* `TcpTestSucceeded : True`. *(AG-INS-01)*

**Bước 3.3 — Tải gói & cài**
- *Làm gì:* Trong trình duyệt VM mở `http://<HOST_VETH_IP>:5173`, đăng nhập phụ huynh (có OTP), tải **`OpenGuardKids-Agent-Setup.zip`** → giải nén vào `C:\OpenGuardKids\` → chuột phải `setup.bat` → **Run as administrator** → nhập mã 8 ký tự.
- *Phải thấy:* cài hoàn tất không cần cài Python. *(Nếu SmartScreen hiện cảnh báo: More info → Run anyway; nói luôn đó là vì gói chưa ký số.)*

**Bước 3.4 — Xác nhận Agent hoạt động**
- *Làm gì:* `sc query OGKAgent` (hoặc `services.msc`); nhìn khay hệ thống; sang Web Tổng quan.
- *Phải thấy:* service `RUNNING`, icon khiên trong khay hệ thống, thiết bị hiện **Trực tuyến** trên Web. Từ đây mở 2 cửa sổ PowerShell Admin đã chuẩn bị ở mục 0.3.
- *Thêm 15 giây (PAR-POL-10):* mở **Chính sách** của máy vừa ghép → đã có **phiên bản 1**, Ngày thường **90** / Cuối tuần **120** phút và nhóm chặn theo độ tuổi, dù phụ huynh chưa lưu gì. Tooltip Tray cũng đếm theo đúng 90 phút.
- *Nói:* "Vừa ghép đôi là máy có ngay chính sách mặc định gắn với trẻ, không có khoảng trống không được bảo vệ."

**Bước 3.5 — Bảo mật cục bộ (phần ẩn, quay nhanh ~2 phút)**
1. **ACL:** mở CMD bằng tài khoản **Standard User** → `dir C:\ProgramData\OpenGuardKids\data` → `Access is denied`. Sau đó PowerShell Admin: `icacls C:\ProgramData\OpenGuardKids\data` → chỉ `SYSTEM` và `Administrators`. *(AG-INS-04)*
2. **DPAPI:** Admin mở `C:\ProgramData\OpenGuardKids\data\agent_config.json` → thấy `access_token_enc` / `refresh_token_enc` (chuỗi Base64 bắt đầu `AQAAANCMnd…`), **không có** JWT thô. *(AG-INS-03)*
3. **Certificate Pinning:** mở `C:\OpenGuardKids\certs\` → chỉ có `ca.crt`, `server.crt` — **không có** `ca.key`, `server.key`, `policy_ed25519_private.pem`.
- *Nói:* "Token được mã hóa bằng DPAPI của Windows; thư mục dữ liệu chỉ SYSTEM/Admin đọc được; Agent chỉ tin đúng chứng chỉ của Server (pinning)."

> **Không quay:** sửa tay `policy_cache` để thử chữ ký Ed25519 (rủi ro làm hỏng DB) → để mục báo thầy.

---

## Chặng 4 — Tray minh bạch (NT1), đếm giờ từng giây, `Win+L`, ClockGuard *(~6′)*

> Test case: `AG-TRAY-01…03`, `AG-ENF-02`, `AG-ENF-06`.

**Bước 4.1 — NT1: Tray luôn hiện, không có nút Thoát**
- *Làm gì:* Chuột phải vào icon khiên.
- *Phải thấy:* menu **5 mục tiếng Việt** (`Hôm nay em đã dùng gì?`, `Xem chi tiết trên trình duyệt`, `Xin thêm 15 phút`, `Báo trang bị chặn nhầm`, `Kiểm tra kết nối mạng`) và **không có Thoát / Exit**.
- *Nói:* "Máy trẻ luôn thấy mình đang được giám sát, và trẻ không thể tắt biểu tượng này."

**Bước 4.2 — Đếm giờ có cả giây**
- *Làm gì:* Rê chuột lên icon khiên. Mở **Hôm nay em đã dùng gì?**.
- *Phải thấy:* tooltip kiểu **"Còn 45 phút 7 giây"**; số giây trong cửa sổ cập nhật **mỗi giây**. Cùng lúc chạy `st` ở PowerShell cho thấy `quota_used_sec`, `quota_remaining_min`, `online`, `is_locked`. *(AG-TRAY-02/03)*

**Bước 4.3 — `Win + L` dừng đếm giờ**
- *Làm gì:* Chạy `st` ghi `quota_used_sec = X`. Khóa phiên trong VM (Hyper-V không nhận `Win + L`: dùng Start → bấm tên tài khoản → **Lock**, hoặc menu **Action → Ctrl+Alt+Delete → Lock**), đợi **30 giây** (có đồng hồ góc màn hình), mở khóa lại, chạy `st` lần nữa.
- *Phải thấy:* `quota_used_sec` **gần như không đổi** (chênh tối đa 1 tick ~5s lúc bấm). *(AG-ENF-02)*
- *Nói:* "Khóa màn hình thì không tính thời gian dùng máy."

**Bước 4.4 — ClockGuard: chỉnh lùi đồng hồ 3 giờ**
- *Làm gì:* Ghi số phút còn lại → trong Windows Settings của VM tắt *Set time automatically* → **chỉnh lùi 3 giờ**.
- *Phải thấy (3 điểm):* (1) số phút còn lại **không tăng**; (2) `agent.log` ghi `ClockGuard` phát hiện lệch > 120s; (3) trong ≤ 20s **Web** hiện banner đỏ **CẢNH BÁO AN NINH** (`clock_tamper_detected`). *(AG-ENF-06)*
- ⚠️ **Chỉnh lại giờ đúng ngay sau khi quay xong** rồi bật lại tự động đồng bộ.

---

## Chặng 5 — Chính sách thời gian *(~4′)*

> Test case: `PAR-POL-01…03`, `AG-ENF-01`, `AG-ENF-04`, `AG-ENF-05`, `AG-ENF-09`.

Vào **Chính sách** (`PolicyEditorPage`) của `Bé An`. Chặng 5–7 đều thao tác trên trang này.

**Bước 5.1 — Nhóm app: `study` được miễn trừ, `game` có ngân sách**
- *Làm gì:* Đặt **Ngày thường = 15 phút**; đặt ngân sách nhóm **`game = 1` phút**; để **trống `study`**. Trong *Kiểm soát Ứng dụng nâng cao* thêm rule `Allow` · Tên `.exe` · nhóm `study` cho `wordpad.exe`, và `Allow` · nhóm `game` cho `mspaint.exe` (hoặc `calc.exe`). Bấm **Lưu & Áp dụng**.
- *Làm gì (VM):* mở `wordpad.exe` khoảng 20 giây ở cửa sổ chính → chạy `st` trước và sau → **`quota_used_sec` không tăng**. Mở app nhóm `game` > 1 phút → Agent đóng app và hiện popup *"Nhóm ứng dụng đã hết thời gian hôm nay"*; app `study` vẫn mở được. *(AG-ENF-05)*
- *Nói:* "Học tập không bị trừ vào quota; game có ngân sách riêng."

**Bước 5.2 — Lịch tuần 7×48: khóa trong ≤ 5 giây**
- *Làm gì:* Trên lưới **Lịch tuần 7×48** đổi ô 30 phút **hiện tại** sang **Khóa (`B`)** → **Lưu & Áp dụng**.
- *Phải thấy:* VM tự khóa với lý do ngoài giờ; chạy `st` thấy `lock_reason = outside_weekly_schedule`. Đổi ô lại **Cho phép (`A`)** → VM tự mở khóa. *(AG-ENF-04)*

> Cảnh **hết hạn mức → ân hạn 60 giây → khóa** quay ở **Chặng 8.1** (cần để máy bị khóa phục vụ các cảnh sau).

---

## Chặng 6 — Chặn ứng dụng theo SHA-256 + popup NT4 *(~3′)*

> Test case: `PAR-POL-03`, `AG-ENF-07`.

- *Làm gì (VM):* PowerShell: `(Get-FileHash "C:\Windows\System32\notepad.exe" -Algorithm SHA256).Hash` → copy chuỗi 64 ký tự.
- *Làm gì (Web):* **Kiểm soát Ứng dụng nâng cao** → chọn **Chặn (Block)** + **SHA-256 Hash** → dán mã → lý do *"Không chơi game giờ học"* → **+ Thêm** → **Lưu & Áp dụng**.
- *Làm gì (VM):* mở **`game.exe`** trên Desktop (bản copy `notepad.exe` đã đổi tên).
- *Phải thấy:* sau 1–3 giây `game.exe` **tự đóng** và hiện popup **NT4** ghi rõ **tên ứng dụng, lý do, "Luật do Phụ huynh cài đặt"**. *(Không im lặng chặn.)*
- *Nói:* "Đổi tên file không qua mặt được vì hệ thống nhận diện theo mã băm nội dung, ưu tiên hash > đường dẫn > tên."
- *(Tùy chọn 15s)* Đổi `game.exe` thành `winword.exe` mở lại → vẫn bị chặn (`AG-ENF-07` bước 2).
- *(Tùy chọn)* Chuyển **Whitelist** → mở `calc.exe` bị chặn kèm popup → **chuyển lại Blacklist** (nhớ trả lại).

---

## Chặng 7 — Lọc web DNS, SafeSearch, danh mục tùy chỉnh, chống lách luật *(~5′)*

> Test case: `AG-NET-01…06`, `PAR-POL-09`.

Mở **Wireshark** (lọc `dns`) và CMD trong VM.

**Bước 7.1 — Chặn domain + subdomain, không chặn nhầm giáo dục**
- `nslookup facebook.com 127.0.0.1` và `nslookup m.facebook.com 127.0.0.1` → `Non-existent domain` (NXDOMAIN). Tray hiện popup **NT4** có nút **"Báo trang bị chặn nhầm"**. *(AG-NET-02)*
- `nslookup khanacademy.org 127.0.0.1` → có IP (không dương tính giả).

**Bước 7.2 — SafeSearch + chặn rò IPv6**
- `nslookup www.google.com 127.0.0.1` → `CNAME forcesafesearch.google.com` (`216.239.38.120`).
- `nslookup -type=AAAA www.google.com 127.0.0.1` → **NODATA**.
- Mở Chrome/Edge tìm thử trên Google → xác nhận SafeSearch đang bật/khóa theo chính sách (đề yêu cầu kiểm chứng bằng cả `nslookup` lẫn trình duyệt).
- *Nói:* "Không trả bản ghi AAAA để trình duyệt không chuyển sang IPv6 né SafeSearch." *(AG-NET-03)*

**Bước 7.3 — Danh mục tùy chỉnh (custom category)**
- *Làm gì (Web):* Thêm danh mục **"Giải trí thêm"** với domain `example.com` và ứng dụng `mspaint.exe` → bật → **Lưu & Áp dụng**. *(PAR-POL-09)*
- *Phải thấy (VM):* `nslookup example.com 127.0.0.1` → NXDOMAIN. Mở `mspaint.exe` → bị chặn. Sau đó **tắt hoặc xóa** danh mục này để các chặng sau không bị ảnh hưởng.
- *(Ý nhỏ)* Thử tạo danh mục **trùng tên** → giao diện cảnh báo (server cũng trả `422`).

**Bước 7.4 — Chống lách luật mạng**
- `ipconfig /all` → DNS Server `127.0.0.1` (và `::1`). *(AG-NET-01)*
- Chrome/Edge → `chrome://policy` hoặc `chrome://settings/security` → DoH (**Use secure DNS**) bị tắt theo chính sách. *(AG-NET-05)*
- `nslookup google.com 8.8.8.8` → **timeout** (firewall `OpenGuardKids_*` chặn DNS ra ngoài cổng 53). Có thể mở `wf.msc` cho thấy các rule `OpenGuardKids_*`.
- *(Tùy chọn 30s)* Admin thêm 1 dòng giả vào file `hosts` → `agent.log`/Web báo `HostsGuard` phát hiện. *(AG-NET-EDGE-01)* — nhớ **xóa dòng đó sau khi quay**.

---

## Chặng 8 — Hết giờ → khóa, NT6, lệnh khẩn `< 5s`, xin thêm giờ / báo chặn nhầm, nhiệm vụ thưởng *(~8′)*

> Test case: `AG-ENF-01`, `PAR-OV-05/06`, `AG-ENF-08`, `AG-NET-04`, `AG-TRAY-05/06`.

**Bước 8.1 — Hết hạn mức → cảnh báo → ân hạn 60 giây → khóa**
- *Chuẩn bị ngay trước khi bắt đầu:* trong PowerShell Admin của VM chạy sẵn vòng lặp sau (khi VM khóa thì không gõ lệnh được, nên ghi kết quả ra file để chứng minh NT6 ở bước 8.2):
```powershell
1..40 | ForEach-Object {
  "{0:HH:mm:ss} tongdai111.vn : {1}" -f (Get-Date), ((Resolve-DnsName tongdai111.vn -Server 127.0.0.1 -ErrorAction SilentlyContinue | Select-Object -First 1).IPAddress) | Add-Content C:\ogk_nt6.txt
  "{0:HH:mm:ss} facebook.com  : {1}" -f (Get-Date), ((Resolve-DnsName facebook.com -Server 127.0.0.1 -ErrorAction SilentlyContinue | Select-Object -First 1).IPAddress) | Add-Content C:\ogk_nt6.txt
  Start-Sleep 3
}
```
  Vòng lặp chạy khoảng 4–5 phút (40 lần × 2 truy vấn × ~3 giây). Nếu quay chậm hơn, tăng `1..40` lên `1..80`.
- *Làm gì (Web):* Chính sách → đặt **Ngày thường = 3 phút** (hoặc số phút đã dùng + 3) → **Lưu & Áp dụng**. Thao tác chuột liên tục trên VM.
- *Phải thấy:* cảnh báo mốc phút cuối trên Tray; khi hết giờ hiện **"Hết giờ! Máy sẽ khóa sau 60 giây, hãy lưu bài làm"**; đếm hết 60s → **màn hình tự khóa**. Để đồng hồ góc màn hình cho người xem thấy 60 giây thật.
- *Nói:* "Có ân hạn 60 giây để trẻ lưu bài, không khóa đột ngột."

**Bước 8.2 — NT6: trang khẩn cấp vẫn phân giải được khi máy khóa**
- *Làm gì:* Để máy khóa thêm khoảng 15–20 giây (cho vòng lặp ở 8.1 ghi vài dòng), rồi làm bước 8.3 để mở khóa. Sau khi mở khóa, trong VM chạy `Get-Content C:\ogk_nt6.txt -Tail 12`.
- *Phải thấy:* dòng `tongdai111.vn` **có IP** ngay cả những giây máy đang khóa; dòng `facebook.com` **để trống** (bị chặn). *(AG-NET-04)*
- *Nói:* "Dù máy khóa, trẻ vẫn gọi được tổng đài bảo vệ trẻ em 111 — an toàn của trẻ ưu tiên."

**Bước 8.3 — Lệnh khẩn qua WebSocket**
- *Làm gì (Web, cạnh VM, có đồng hồ):* máy đang khóa do hết giờ → bấm **+15 phút** → VM mở khóa và còn thêm 15 phút; sau đó bấm **Khóa ngay** → VM khóa; bấm **Mở khóa** → VM mở.
- *Phải thấy:* mỗi lệnh có hiệu lực trong **1–3 giây** (`< 5s`). *(PAR-OV-05/06, AG-ENF-08)*

**Bước 8.4 — Trẻ xin thêm giờ**
- *Làm gì (VM):* Tray → **Xin thêm 15 phút**. *(Web):* trang **Yêu cầu từ trẻ** thấy đơn xuất hiện → **Duyệt** → Tray nhận thông báo và thời gian tăng.

**Bước 8.5 — Báo chặn nhầm (NT3)**
- *Làm gì (VM):* Tray → **Báo trang bị chặn nhầm** → nhập `example.org` (hoặc trang đã chặn nhầm). *(Web):* **Duyệt** → trang vào **danh sách cho phép**.
- *Phải thấy:* `nslookup example.org 127.0.0.1` giờ có IP.

**Bước 8.6 — Nhiệm vụ thưởng giờ**
- *Làm gì (Web phụ huynh):* **Nhiệm vụ thưởng giờ** → giao *"Làm xong bài tập Toán"* thưởng **+15 phút**.
- *Làm gì (child-view — đăng nhập ở Chặng 9):* trẻ nhập ghi chú → **Con đã làm xong**. Phụ huynh bấm **Duyệt & Thưởng +15p**.
- *Phải thấy:* trong `< 5s` Tray VM hiện thông báo được thưởng giờ và số phút còn lại tăng 15.

> **Gợi ý sắp xếp:** làm 9.1–9.2 (lấy mã trẻ, đăng nhập `child-view` ở tab ẩn danh) **trước** 8.6 rồi quay 8.6 liền mạch.

---

## Chặng 9 — `child-view` (mã trẻ), báo cáo, Audit Log, chống IDOR *(~4′)*

> Test case: `CV-DEMO-…`, `CV-EDGE-…`, `PAR-REP-…`.

**Bước 9.1 — Lấy mã trẻ**
- *Làm gì:* Tổng quan → **Mã Trẻ em** → hiện mã 8 ký tự.

**Bước 9.2 — Đăng nhập phiên trẻ (tab ẩn danh)**
- *Làm gì:* Tab ẩn danh → `http://localhost:5173` → tab **Trẻ em (Chỉ đọc)** → nhập mã.
- *Phải thấy:* menu **chỉ có** *Hôm nay em đã dùng gì*, *Nhiệm vụ thưởng giờ*, *Nhật ký Audit*; **không có** nút sửa luật, khóa máy hay xóa dữ liệu.

**Bước 9.3 — Số liệu khớp 3 nơi**
- So sánh **Báo cáo phụ huynh** ↔ **child-view** ↔ **Tray → Hôm nay em đã dùng gì?** (hoặc trang `/transparency`): tổng thời gian, Top App (hiện tên thân thiện từ `.exe`), Top Domain (**chỉ tên miền cấp 2** như `khanacademy.org`, không có path/query). Giải thích: thiết kế NT2 — không lưu URL đầy đủ. Nếu có dữ liệu đủ thì chỉ vào biểu đồ theo giờ và heatmap 15 phút.
- *Kiểm tra XSS nhanh (tùy chọn 15s):* không cần; nếu muốn, nhắc bảng render bằng `textContent`.

**Bước 9.4 — Audit Log**
- *Làm gì:* Mở **Nhật ký Audit** (phụ huynh): cột Thời gian, Vai trò, Hành động, **Giá trị cũ**, **Giá trị mới**, IP. Bấm **Xem chi tiết** dòng *Cập nhật Luật & Lịch*.
- *Phải thấy:* giá trị trước/sau khi đổi; có các dòng `Tạo mã ghép đôi`, `Kích hoạt TOTP 2FA`, `Đổi mật khẩu`, `Duyệt & Thưởng giờ nhiệm vụ`.

**Bước 9.5 — Chống IDOR (tab child-view, DevTools Console)**
```js
fetch("/reports/<ID_BE_KHAC>/daily", {credentials:"include"}).then(r => console.log(r.status))
```
- *Phải thấy:* `403`/`404` ngay ở tầng truy vấn (không trả dữ liệu). Thử thêm 1 request ghi `POST /policy/<DEV_ID>` → `403`.
- *Nói:* "Phiên trẻ bị `403` mọi thao tác ghi; id của gia đình khác trả `404` để không lộ sự tồn tại."

---

## Chặng 10 — Mất mạng ngắn: đệm sự kiện & đồng bộ không trùng *(~3′)*

> Test case: `AG-ENF-EDGE-02` (đệm `pending_events` & đồng bộ không trùng), `AG-ENF-EDGE-09` (tắt Wi-Fi chơi game offline); mô tả từng bước ở `guide/09_huong_dan_quay_clip_demo.md` Cảnh 7.

- *Làm gì:* Trong Hyper-V **Disconnect** card mạng của VM (hoặc `Disable-NetAdapter` trong VM). Mở vài ứng dụng thường (không bị chặn) trong VM 30–60 giây. Chạy `st` mỗi lần.
- *Phải thấy:* `online : False`, `pending_events` **tăng dần**; app/web bị chặn **vẫn bị chặn** (policy đệm trong `ogk_agent.db`); Web hiện thiết bị ngoại tuyến.
- *Làm gì:* Bật mạng lại → đợi ≤ 30s → chạy `st`.
- *Phải thấy:* `pending_events` về `0`; trong báo cáo Web các sự kiện hiện **đúng 1 lần** (không đếm trùng nhờ `idempotency_key`).
- *Nói:* "Mất mạng vẫn thực thi chính sách cục bộ, khi có mạng lại gửi bù theo lô, mỗi sự kiện có khóa duy nhất nên không bị trùng."
- *(Tùy chọn 15s)* Bấm **Kiểm tra kết nối mạng** trên Tray lúc đang mất mạng → hiện đúng tầng bị lỗi (Wi-Fi/Router, Internet, máy chủ). Có thể kèm lời nói về chẩn đoán subnet/ARP (xem báo thầy).

> **Chống trùng khi quay:** sau bước này, nhớ chạy lại `st` để đảm bảo `online : True` trước khi sang chặng sau.

---

## Chặng 11 — Chống vô hiệu hóa *(~4′)*

> Test case: `AG-PROT-01`, `AG-PROT-02`, `AG-PROT-EDGE-01`.

**Bước 11.1 — Kill service → tự sống lại**
- *Làm gì (PowerShell Admin trên VM):* `taskkill /F /IM OGKAgent.exe`; chạy `sc query OGKAgent` lặp lại.
- *Phải thấy:* sau khoảng **10 giây** service tự chạy lại (`RUNNING`). *(AG-PROT-01)*

**Bước 11.2 — Stop service từ Service Manager**
- *Làm gì:* `sc.exe stop OGKAgent` (hoặc `services.msc` → Stop).
- *Phải thấy:* Web hiện banner **CẢNH BÁO NGẮT KẾT NỐI** (`service_manager_stop`), thiết bị chuyển ngoại tuyến. Sau đó `sc.exe start OGKAgent` để bật lại. *(AG-PROT-EDGE-01)*

**Bước 11.3 — Kill Tray → Watchdog dừng giám sát**
- *Làm gì:* `taskkill /F /IM OGKAgentTray.exe`; đồng thời theo dõi `agent.log`.
- *Phải thấy:* sau **30–60 giây** log ghi `CRITICAL` từ `TrayWatchdog` và gọi `stop_enforcement_only()` → Agent **ngừng thực thi**. *(AG-PROT-02)*
- *Nói:* "Không có biểu tượng minh bạch thì Agent không giám sát. Tuyệt đối không giám sát lén." Sau đó khởi động lại Tray (`start_hidden.bat`, `AG-PROT-05`) hoặc khởi động lại service.

> **Không quay** ở đây: tài khoản trẻ thuộc nhóm Administrators (`child_account_is_admin`) vì phải đăng xuất / đăng nhập VM — cho vào mục báo thầy (hoặc quay riêng và ghép nếu còn thời gian: đăng nhập VM bằng tài khoản Admin → ≤ 20s Web hiện banner đỏ nhắc chuyển trẻ về Standard).

---

## Chặng 12 — Xóa toàn bộ dữ liệu (F3) & Xóa máy → Agent tự gỡ *(~3′)*

> Test case: `PAR-REP-…`, `AG-PROT-04`.

**Bước 12.1 — Xóa toàn bộ dữ liệu**
- *Làm gì:* Trang **Báo cáo** → nút đỏ **Xóa toàn bộ dữ liệu** → xác nhận.
- *Phải thấy:* báo cáo Web về **0**; bên VM lịch sử cục bộ (`/transparency`, `ogk_agent.db`) cũng sạch nhờ lệnh `wipe_local_cache`.
- *Nói:* "Quyền được xóa dữ liệu của cha mẹ/trẻ, xóa ở cả hai phía."

**Bước 12.2 — Xóa máy**
- *Làm gì:* Tổng quan → **Xóa máy** trên thiết bị VM. Để sẵn `services.msc`, thư mục cài Agent, `agent.log` trong VM.
- *Phải thấy:* trong ≤ 20s heartbeat nhận `401` kèm `X-Device-Revoked: 1`; Agent **mở khóa máy** nếu đang khóa, dừng worker, xóa dữ liệu, **gỡ service `OGKAgent`** và tự xóa cài đặt; DNS Windows được khôi phục (`ipconfig /all`) và các rule `OpenGuardKids_*` bị xóa. *(AG-PROT-04, AG-NET-07)*
- *Phải thấy thêm:* sau tối đa ~30s hai thư mục `C:\Program Files\OpenGuardKids` và `C:\ProgramData\OpenGuardKids` **biến mất hoàn toàn** (Agent thử xóa lại cho tới khi file `.exe` nhả khóa); trên Web, lịch sử web/app của máy đó bị xóa nên cài lại bằng mã mới là trắng như ban đầu.

---

## Chặng 13 — Chạy test tự động (bằng chứng cuối) & kết thúc *(~2′)*

Chạy từ Host (có thể chạy nguyên bộ server vì toàn bộ **197 test** đã pass, hoặc chạy nhanh các file trọng tâm dưới đây để tiết kiệm thời gian quay):

```powershell
cd openguard-agent
.\.venv\Scripts\pytest.exe -o addopts="" -q
```
> Kết quả: toàn bộ test agent đều qua (hiện là **240 passed**).

```powershell
cd openguard-server
.\.venv\Scripts\pytest.exe -o addopts="" -q
```
> Kết quả: toàn bộ test server đều qua (hiện là **197 passed**, mất ~75 giây). Nếu cần quay nhanh hơn chỉ chạy nhóm file trọng tâm:
> `.\.venv\Scripts\pytest.exe -o addopts="" -q tests/test_force_password_change.py tests/test_child_view_restrictions.py tests/test_policy_custom_categories.py tests/test_ogk013_privacy_doc.py tests/integration/test_offline_failclosed.py`

*Lời kết gợi ý:* "Em đã demo xuyên suốt từ cấp tài khoản, cài đặt, quản lý thời gian, lọc web/app, lệnh khẩn, minh bạch với trẻ, đến chống vô hiệu hóa và xóa dữ liệu. Các phần cần thời gian dài hoặc khó dựng lại — cùng tài liệu nộp kèm như `PRIVACY.md`, bảng phân loại ≥ 200 domain 6 nhóm và bộ 50 domain test an toàn — em xin phép trình bày bằng lời và có test tự động đi kèm."

---

## Checklist tick khi quay

| ☐ | Hạng mục |
|---|---|
| ☐ | Mật khẩu < 10 ký tự bị chặn; khóa 5 lần sai (`423`); Admin mở khóa |
| ☐ | **Đăng nhập lần đầu bị ép đổi mật khẩu** |
| ☐ | TOTP: QR + OTP + 8 mã khôi phục + đăng nhập có bước 2 |
| ☐ | Đồng thuận NĐ 13/2023 chặn khi không tick; mã 8 ký tự hết hạn 10 phút |
| ☐ | Cài `setup.bat` (Admin) → service + Tray + **Trực tuyến** |
| ☐ | ACL, DPAPI (`*_enc`), certs không có private key |
| ☐ | Tray 5 mục không có Thoát; **tooltip có giây** |
| ☐ | `Win+L` dừng đếm; ClockGuard + banner an ninh |
| ☐ | Nhóm `study` miễn trừ, `game` hết ngân sách; lịch tuần 7×48 khóa `≤ 5s` |
| ☐ | Hết giờ → cảnh báo → ân hạn 60s → khóa |
| ☐ | `game.exe` (đổi tên `notepad.exe`) bị chặn SHA-256 + popup NT4 |
| ☐ | NXDOMAIN (domain + subdomain), SafeSearch + AAAA NODATA, custom category |
| ☐ | Chống lách: DNS `127.0.0.1`, DoH tắt, `nslookup 8.8.8.8` bị chặn |
| ☐ | NT6 phân giải khi máy khóa; lệnh khẩn `< 5s` |
| ☐ | Xin thêm giờ, báo chặn nhầm, nhiệm vụ thưởng giờ |
| ☐ | `child-view` chỉ đọc, số liệu khớp 3 nơi, Audit `old/new`, IDOR `403` |
| ☐ | Mất mạng → `pending_events` → đồng bộ không trùng |
| ☐ | Kill service tự sống lại, `service_manager_stop`, Watchdog Tray |
| ☐ | Xóa dữ liệu 2 phía; Xóa máy → tự gỡ |
| ☐ | Test tự động chạy xanh |

---

## Phần cuối — Danh sách báo thầy / nói miệng

> **Cách dùng:** những mục dưới đây **không quay** (hoặc chỉ quay nếu còn thời gian). Khi nộp, nói với thầy: *"Các phần sau em không quay vì cần thời gian dài / khó dựng lại, em xin trình bày bằng lời và có test tự động hoặc test case đi kèm."* Khi thầy hỏi lý thuyết, trả lời theo cột **"Nói miệng"**.

### A. Không quay được vì cần thời gian dài hoặc cần nhiều ngày

| # | Mục | Lý do không quay | Nói miệng | Bằng chứng |
|---|---|---|---|---|
| 1 | **Chế độ ngoại tuyến 3 ngày (fail-closed)** | Phải chờ 3 ngày thật | "Nếu máy trẻ mất kết nối tới Server quá 3 ngày thì Agent chuyển sang **fail-closed**: giảm 50% quota và chỉ cho phép nhóm Giáo dục + trang khẩn cấp NT6. Trong 3 ngày đó Agent vẫn dùng policy đã lưu." | `openguard-server/tests/integration/test_offline_failclosed.py`, `openguard-agent/tests/test_ogk041_offline_tracker.py` |
| 2 | **Không thao tác ≥ 5 phút (`IdleDetector = 300s`)** | Phải chờ ≥ 5 phút (chỉ quay riêng + timelapse nếu còn thời gian) | "Nếu không có chuột/phím trong 300 giây thì thời gian không tính vào quota; có thao tác lại thì đếm tiếp." | `openguard-agent/tests/test_ogk047_idle_detector.py`, `test_clock_guard_and_idle.py`; `AG-ENF-03` |
| 3 | **Xóa dữ liệu quá hạn 90 ngày (Retention)** | Cần dữ liệu 90 ngày tuổi | "Server chạy dọn dữ liệu khi khởi động rồi mỗi 24 giờ, xóa sự kiện, audit, yêu cầu của trẻ, cảnh báo thiết bị và nhiệm vụ thưởng cũ hơn 90 ngày." | `pytest tests/test_e8_dashboard_reports.py::test_retention_90_days_deletes_only_expired_records`; `PAR-REP-EDGE-07`; `PRIVACY.md` |
| 4 | **Cảnh báo mốc 10 và 5 phút** *(nếu quay với hạn mức 3 phút)* | Mốc đã vượt ngay từ đầu | "Hệ thống cảnh báo tại 10, 5 và 1 phút còn lại; demo dùng hạn mức 3 phút nên chỉ thấy mốc 1 phút." | `AG-ENF-01` |

### B. Khó demo / rủi ro làm hỏng máy / phải thao tác riêng

| # | Mục | Nói miệng | Bằng chứng |
|---|---|---|---|
| 5 | **Chữ ký Ed25519: sửa tay `policy_cache`** | "Policy từ Server ký bằng Ed25519; Agent chỉ giữ khóa công khai. Nếu sửa file cục bộ mà chữ ký không khớp thì Agent từ chối áp dụng." Chỉ khóa công khai nằm trong gói cài. | `guide/04_cert.md`; test policy signature trong `openguard-agent/tests` |
| 6 | **Kill service quá 3 lần (`max_restarts_exceeded`)** | "Service tự khởi động lại; nếu bị kill liên tiếp quá 3 lần thì báo cảnh báo lên Web." | `AG-PROT-EDGE-02` |
| 7 | **Tài khoản trẻ là Administrators (`child_account_is_admin`)** và ngược lại Standard không báo nhầm | "Agent kiểm tra nhóm `S-1-5-32-544`, nếu trẻ là Admin thì bảo mật yếu nên báo cảnh báo về phụ huynh." | `AG-PROT-03`, `AG-PROT-EDGE-03` |
| 8 | **Reboot VM: Service lên trước đăng nhập, Tray lên sau đăng nhập** | "Service chạy ở LocalSystem tự khởi động cùng Windows, Tray tự lên sau khi trẻ đăng nhập." | `AG-INS-06` |
| 9 | **Đổi IP Host (Default Switch) sau reboot** | "IP Default Switch có thể đổi → phải sinh lại chứng chỉ với `--ip` mới và cập nhật `agent_config.json`. Nút Kiểm tra kết nối mạng của Tray có tính NetID/subnet mask để báo máy chủ nằm ngoài subnet." | `AG-INS-EDGE-05`, `openguard-agent/tests/test_network_diag_subnet.py` |
| 10 | **Xoay vòng `X-IPC-Token` & từ chối IPC trái phép** | "IPC chỉ lắng nghe `127.0.0.1:17321`, bắt buộc header `X-IPC-Token`, token nằm trong thư mục chỉ Admin/SYSTEM ghi." | `AG-PROT-EDGE-04` |
| 11 | **Xóa máy khi VM đang ngoại tuyến** | "Lệnh revoke nằm chờ, khi có mạng lại Agent nhận `401 X-Device-Revoked` và tự gỡ." | `AG-PROT-EDGE-05` |
| 12 | **Cài đè `setup.bat`; gỡ thủ công `uninstall.bat`** | "Cài đè không mất enroll; có script gỡ thủ công." | `AG-INS-EDGE-06`, `AG-PROT-05` |
| 13 | **Phát hiện VPN ảo (`Wintun`), proxy, `pfirewall.log` DROP** | "VpnProxyMonitor phát hiện adapter VPN/tiến trình proxy và báo cảnh báo." | `AG-NET-EDGE-02`, `tests/test_vpn_proxy_detect.py` |

### C. Chi tiết kỹ thuật mạng — nói khi thầy hỏi lý thuyết

| # | Mục | Nói miệng | Liên hệ bài học | Bằng chứng |
|---|---|---|---|---|
| 14 | **DNS proxy xử lý gói tin RFC 1035** | "Agent nghe UDP `127.0.0.1:53`, tự phân tích header + câu hỏi; chặn trả `NXDOMAIN`, SafeSearch trả `CNAME`, IPv6 trả `NODATA`; upstream dùng DoH `94.140.14.14:443`." | Bài 03 Application layer (DNS, socket) | `AG-NET-02/03` |
| 15 | **Chống vòng lặp con trỏ nén `0xC0` & fallback TCP/53 khi `TC=1`** | "Con trỏ nén được giới hạn bước nhảy để không lặp vô hạn; nếu bản tin UDP bị cắt (`TC=1`) thì truy vấn lại bằng TCP." | Bài 03 (DNS), Bài 04 (UDP/TCP) | `AG-NET-EDGE-05` |
| 16 | **Chặn DoT (`TCP/853`) & IP DoH công cộng, chặn tên miền bootstrap DoH** | "Firewall chặn cổng 853 và các IP DoH công cộng trên 443, DNS chỉ đi qua proxy nội bộ." | Bài 10 Firewall | `AG-NET-06`, `AG-NET-EDGE-04` |
| 17 | **Khôi phục DNS gốc sau crash / rollback firewall** | "Agent sao lưu DNS gốc trước khi sửa, khôi phục khi dừng an toàn hoặc sau crash." | Bài 03 (DHCP/DNS) | `AG-NET-07`, `AG-NET-EDGE-06` |
| 18 | **Nghiệm thu bộ 50 tên miền (≥ 95% chặn đúng, 0 dương tính giả giáo dục)** | "Có bộ test 50 tên miền đo tỷ lệ chính xác." | — | `AG-NET-EDGE-07`, `tests/test_dns_acceptance_50.py` |
| 19 | **Gửi sự kiện theo lô + idempotency + backoff** | "Agent gửi tối đa 50 sự kiện/lô, mỗi sự kiện có `idempotency_key`; mất kết nối thì thử lại backoff lũy thừa có jitter tối đa 600 giây." | Bài 04 Transport (truyền tin cậy, ACK/retransmit) | `PAR-REP-…`, test event pipeline |
| 20 | **Kết nối WebSocket do Agent chủ động mở** | "Máy trẻ nằm sau NAT/router nên Server không kết nối vào được; Agent mở WebSocket ra và Server đẩy lệnh khẩn qua đường đó." | Bài 05 Network layer (NAT) | `AG-ENF-08` |
| 21 | **Chẩn đoán mạng: ICMP, ARP, gateway, subnet** | "Tray ping gateway, ping `8.8.8.8`, kiểm tra TCP tới Server, đọc bảng ARP để lấy MAC gateway và tính NetID từ IP + subnet mask để biết Server có cùng subnet không; kết quả phân loại `lan_down / wan_down / server_down / healthy`." | Bài 02b chia subnet, bài 05 ICMP, bài 06a ARP | `AG-TRAY-EDGE-04`, `tests/test_network_diag_subnet.py` |
| 22 | **TLS 1.2+ & Certificate Pinning** | "Server HTTPS `:8443`, Agent chỉ tin CA của dự án (pinning) nên không bị MITM; chứng chỉ có SAN theo IP Host." | Bài 10 Firewall / bảo mật | `guide/04_cert.md`, `AG-INS-03` |
| 23 | **Băm mật khẩu Argon2id, CSRF, cookie phiên, TOTP** | "Mật khẩu băm Argon2id; cookie phiên `ogk_session`; có CSRF token; 2FA bằng TOTP (RFC 6238) qua thư viện `pyotp`." | Bài 10 (tấn công web) | `AUTH-…` |
| 24 | **Phân quyền & mã trạng thái 401/403/404** | "401: chưa đăng nhập; 403: đã đăng nhập nhưng không đủ quyền (vd: tài khoản trẻ); 404: tài nguyên không thuộc gia đình của mình để không lộ sự tồn tại." | — | `tests/test_child_view_restrictions.py` |

### D. Giới hạn của đề tài — nếu thầy hỏi "chưa làm gì?"

Trả lời thẳng thắn, bám theo mục 11 của [`lien_he_do_an_voi_ly_thuyet.md`](./lien_he_do_an_voi_ly_thuyet.md):
- Chưa có cảnh báo **ARP spoofing** (mới chỉ đọc bảng ARP để chẩn đoán và lấy MAC gateway).
- Không tự viết lại các giao thức mạng (TCP/RDT, DHCP, định tuyến RIP/OSPF/BGP, CSMA/CD…); đồ án dùng hạ tầng của hệ điều hành và chỉ áp dụng **ý tưởng** ở tầng ứng dụng (`idempotency_key`, backoff).
- Không tự cài parity/Hamming/CRC; dùng băm SHA-256 và chữ ký Ed25519 ở tầng ứng dụng.

> Các giới hạn khác (ví dụ gói cài chưa ký số, chỉ hỗ trợ Windows) hãy tự đối chiếu với phiên bản cuối trước khi nói với thầy; mình chưa kiểm chứng trong mã nguồn.

---

## Ghi chú dựng video

1. **Phụ đề:** mỗi chặng chèn 1 thanh tiêu đề (ví dụ "Chặng 5 — Chính sách thời gian") + mã test case ở góc.
2. **Tua nhanh:** các đoạn chờ (ân hạn 60 giây, chờ Watchdog, đồng bộ lại sau offline) tua 8x–16x nhưng **giữ đồng hồ ở góc** để chứng minh trung thực.
3. **Che thông tin nhạy cảm:** làm mờ khi quay mật khẩu Admin, QR TOTP, mã khôi phục, mã ghép đôi nếu video nộp công khai.
4. **Âm thanh:** nói ngắn theo cột "Nói" ở mỗi bước, không đọc nguyên văn tài liệu.
5. **Sau khi quay xong:** trả lại giờ Windows, xóa dòng giả trong `hosts`, chuyển chính sách về Blacklist, xóa danh mục tùy chỉnh `Giải trí thêm`.
