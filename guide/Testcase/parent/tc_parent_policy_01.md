# Phân vùng 1 — Parent (Luật, Yêu cầu & Thưởng giờ): Happy Cases & Demo (`PAR-POL-01`..`10`)

> **Phân vùng:** **Bắt buộc chạy khi Demo / Quay clip Báo cáo Đồ án** · **Số lượng:** `10 / 10` test case tối đa  
> **Xem tiếp Phân vùng 2 (Edge Cases — Có thể Skip):** [tc_parent_policy_02_edge_cases.md](./tc_parent_policy_02_edge_cases.md)  
> **URL giao diện:** `http://localhost:5173` · **API:** `/policy/*`, `/requests/*`, `/rewards/*`

## Tài khoản kiểm thử mẫu

| Vai trò | Email (User) | Mật khẩu (Password) | Ghi chú |
| --- | --- | --- | --- |
| Phụ huynh chính | `phuhuynh.demo@example.com` | `DemoPassword123!` | Tài khoản mẫu quản lý Bé An & máy VM |

---

### PAR-POL-01 — Đặt hạn mức ngày (3 phút demo), Cảnh báo 1p, Ân hạn 60s & Ký Ed25519

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-01` |
| **Tiêu đề / Tóm tắt** | Cập nhật hạn mức ngày thường `3` phút trên `PolicyEditorPage`, ký Ed25519 và xác minh máy trẻ khóa đúng hạn |
| **Điều kiện tiên quyết** | - Đang đăng nhập Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`).<br>- Thiết bị trên VM đang trực tuyến.<br>- Lưu policy **không** xóa thời gian trẻ đã dùng hôm nay: số phút còn lại = hạn mức mới − đã dùng. Nếu VM đã dùng quá 3 phút trong ngày thì đặt `Ngày thường = số phút đã dùng + 3` (xem trên Tray). |
| **Dữ liệu kiểm thử** | - **Ngày thường (`quota_weekday_min`):** `3` phút<br>- **Cuối tuần (`quota_weekend_min`):** `120` phút |
| **Các bước thực hiện** | 1. Tại **Tổng quan**, bấm **Luật & Lịch** trên thiết bị của Bé An (`PolicyEditorPage`).<br>2. Nhập `Ngày thường = 3` → bấm **Lưu & Áp dụng**.<br>3. Quan sát VM sử dụng liên tục `3` phút + `60s` ân hạn. |
| **Kết quả mong đợi** | - `POST /policy/{id}` tăng `version`, ký chữ ký số **Ed25519** hợp lệ.<br>- Agent tải policy mới qua Heartbeat/WS (`<= 60s`), xác minh chữ ký Ed25519 thành công.<br>- Còn 1 phút hiện cảnh báo trên Tray; hết 3 phút đếm ngược **ân hạn 60s** rồi tự khóa màn hình VM. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-POL-02 — Chỉnh Lưới lịch tuần `7×48` (Khóa ngoài khung giờ `≤ 5s`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-02` |
| **Tiêu đề / Tóm tắt** | Chuyển ô 30 phút hiện tại trên lưới lịch tuần 7×48 sang Khóa (`B`) và máy trẻ khóa trong vòng `≤ 5s` |
| **Điều kiện tiên quyết** | - Đang mở **Luật & Lịch** (`PolicyEditorPage`), thiết bị đang trực tuyến. |
| **Dữ liệu kiểm thử** | - **Ô lịch 30 phút hiện tại:** Chuyển từ `Cho phép (A)` → `Khóa (B)` |
| **Các bước thực hiện** | 1. Trên lưới lịch `7×48` của `PolicyEditorPage`, click vào ô tương ứng với thứ & giờ hiện tại để đổi sang **Khóa (`B`)**.<br>2. Bấm **Lưu & Áp dụng**.<br>3. Đợi `≤ 5s` sau khi Agent đồng bộ xong policy mới → quan sát VM; sau đó đổi ô lại sang **Cho phép (`A`)** và lưu lại. |
| **Kết quả mong đợi** | - Khi đang ở ô `B`: trong vòng `≤ 5s`, `ScreenTimeCounter` + Tray khóa màn hình VM ngay.<br>- Khi đổi lại ô `A` và lưu: Agent tự mở khóa trở lại khi hết hiệu lực khóa ngoài giờ. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-POL-03 — Chặn App theo SHA-256 Hash (chống đổi tên `.exe`) & Ngân sách nhóm (`study` miễn trừ)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-03` |
| **Tiêu đề / Tóm tắt** | Thêm luật chặn theo mã SHA-256 của `notepad.exe`, đổi tên thành `game.exe` vẫn bị đóng kèm popup NT4 |
| **Điều kiện tiên quyết** | - Đang mở **Luật & Lịch** (`PolicyEditorPage`).<br>- Đã tính SHA-256 (64 hex) của `C:\Windows\System32\notepad.exe` trên VM. |
| **Dữ liệu kiểm thử** | - **App Rule:** `match_type: "hash"`, `value: "<sha256_notepad>"`, `action: "block"`, `group: "game"`<br>- **Ngân sách nhóm:** `game: 45` phút, `study`: để trống (miễn trừ) |
| **Các bước thực hiện** | 1. Trên `PolicyEditorPage`, ở **Kiểm soát Ứng dụng nâng cao** chọn chế độ `Blacklist`, thêm luật `SHA-256 Hash` của `notepad.exe`, nhóm `Trò chơi` (không có ô số phút với luật hash → chặn hẳn); mở **Tùy chọn nâng cao: ngân sách theo nhóm ứng dụng** đặt `Trò chơi = 45` phút → bấm **Lưu & Áp dụng**.<br>2. Trên VM copy `notepad.exe` thành `game.exe` ngoài Desktop rồi mở lên.<br>3. Mở thử `winword.exe` (`study`) đối chiếu bộ đếm quota ngày. |
| **Kết quả mong đợi** | - `AppController` nhận diện đúng `game.exe` trùng SHA-256, kết thúc tiến trình ngay và Tray bật popup **NT4** giải thích rõ lý do.<br>- App nhóm `study` (khi không giới hạn nhóm) không làm trừ tổng quota ngày. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-POL-04 — Lọc Web theo 6 danh mục, Custom Allow/Block & Ép SafeSearch

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-04` |
| **Tiêu đề / Tóm tắt** | Chặn tên miền bằng DNS Proxy `127.0.0.1:53`, mở ngoại lệ `hocmai.vn` và ép SafeSearch Google |
| **Điều kiện tiên quyết** | - Đang mở **Luật & Lịch** (`PolicyEditorPage`), DNS Proxy trên VM đang bật. |
| **Dữ liệu kiểm thử** | - **Nhóm chặn:** `social_media`, `gaming`, `inappropriate`<br>- **Custom Block:** `example-blocked.test`<br>- **Custom Allow:** `hocmai.vn`<br>- **SafeSearch:** Bật (`True`) |
| **Các bước thực hiện** | 1. Trên `PolicyEditorPage`, **tick** các thẻ nhóm cần chặn, thêm `example-blocked.test` vào một thẻ **đang tick** (mục trong thẻ không tick được giữ lại nhưng không áp dụng), điền Custom Allow + bật SafeSearch → bấm **Lưu & Áp dụng**.<br>2. Trên VM chạy `nslookup tiktok.com 127.0.0.1`, `nslookup hocmai.vn 127.0.0.1`, `nslookup www.google.com 127.0.0.1`, `nslookup -type=AAAA www.google.com 127.0.0.1`. |
| **Kết quả mong đợi** | - `tiktok.com` & `example-blocked.test` → trả `NXDOMAIN` + popup NT4.<br>- `hocmai.vn` (ưu tiên `allow > block > category`) → phân giải IP bình thường.<br>- `www.google.com` → trả `CNAME forcesafesearch.google.com`; truy vấn `AAAA` trả `NODATA` chống leak IPv6. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-POL-05 — Xem Lịch sử đổi Policy ở cuối trang Soạn Luật

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-05` |
| **Tiêu đề / Tóm tắt** | Phụ huynh xem danh sách các phiên bản Policy đã lưu kèm tóm tắt tiếng Việt diff giữa các bản |
| **Điều kiện tiên quyết** | - Đã lưu ít nhất 2 phiên bản Policy khác nhau (`PAR-POL-01`..`04`). |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!` |
| **Các bước thực hiện** | 1. Cuộn xuống mục **Lịch sử thay đổi Policy** ở cuối `PolicyEditorPage`.<br>2. Kiểm tra các mục tóm tắt (`v2`, `v3`...) và nút chuyển trang nếu có > 10 bản ghi. |
| **Kết quả mong đợi** | - `GET /policy/{id}/history` trả `HTTP 200` với các câu tiếng Việt dễ hiểu sinh bởi `summarize_policy_change()` (thay đổi giờ, lịch, app, domain, SafeSearch). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-POL-06 — Duyệt đơn "Xin thêm giờ" từ trẻ (NT3) → Tự động cộng phút qua WebSocket

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-06` |
| **Tiêu đề / Tóm tắt** | Trẻ gửi yêu cầu xin thêm 15 phút từ Tray UI, phụ huynh bấm Duyệt để Agent tự cộng +15 phút |
| **Điều kiện tiên quyết** | - Trên Tray UI của VM đã bấm **"Xin thêm 15 phút"** tạo 1 đơn `extra_time` (`status="pending"`). |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!`<br>- **Ghi chú duyệt:** `Học bài ngoan nhé` |
| **Các bước thực hiện** | 1. Trên Web Phụ huynh, mở tab **Yêu cầu từ trẻ** (`RequestsPage`).<br>2. Tại dòng đơn **Xin thêm 15 phút** đang chờ → nhập ghi chú ngắn *(tuỳ chọn)* → bấm **Duyệt** (`POST /requests/{id}/respond`). |
| **Kết quả mong đợi** | - API trả `HTTP 200` (`status: "approved"`), tự động gửi lệnh `add_minutes` (`+15p`) qua WebSocket xuống VM và ghi `AuditLog`.<br>- VM nhận ngay `+15` phút và Tray hiện thông báo phụ huynh đã duyệt. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-POL-07 — Duyệt đơn "Báo chặn nhầm" (NT3) → Tự thêm Whitelist & Ký Policy mới

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-07` |
| **Tiêu đề / Tóm tắt** | Phụ huynh duyệt đơn báo chặn nhầm tên miền → hệ thống tự đưa tên miền vào danh sách cho phép & đẩy Policy mới |
| **Điều kiện tiên quyết** | - Trên VM trẻ mở trang bị chặn (ví dụ `hocmai.vn` khi đang nằm trong blocklist) → bấm nút **"Báo trang bị chặn nhầm"** trên toast NT4. |
| **Dữ liệu kiểm thử** | - **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!`<br>- **Tên miền báo nhầm:** `hocmai.vn` |
| **Các bước thực hiện** | 1. Mở tab **Yêu cầu từ trẻ** (`RequestsPage`).<br>2. Tìm đơn **Báo chặn nhầm** cho `hocmai.vn` → bấm **Duyệt**. |
| **Kết quả mong đợi** | - Server tự thêm `hocmai.vn` vào `custom_allowed_domains` (xóa khỏi `custom_blocked_domains` nếu có), tạo `Policy` phiên bản mới ký **Ed25519**, đồng thời đẩy `sync_policy` qua WS xuống Agent.<br>- Trẻ mở lại `hocmai.vn` trên VM truy cập bình thường. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-POL-08 — Giao & Duyệt "Nhiệm vụ thưởng giờ" (`RewardsPage` → Cộng `+15p`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-08` |
| **Tiêu đề / Tóm tắt** | Phụ huynh giao nhiệm vụ thưởng phút, trẻ báo hoàn thành (`CV-DEMO-04`) và phụ huynh duyệt thưởng tự động |
| **Điều kiện tiên quyết** | - Đang đăng nhập Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`). |
| **Dữ liệu kiểm thử** | - **Bé nhận việc:** Bé An<br>- **Tiêu đề:** `Làm xong 5 bài Toán`<br>- **Số phút thưởng:** `15` |
| **Các bước thực hiện** | 1. Mở tab **Nhiệm vụ thưởng giờ** (`RewardsPage`) → chọn **Bé An**, nhập `Làm xong 5 bài Toán`, `15` phút → bấm **Giao nhiệm vụ**.<br>2. Bên `child-view` (hoặc Tray) trẻ bấm **Con đã làm xong** (`completed_pending`).<br>3. Quay lại Phụ huynh bấm **Duyệt & Thưởng +15p** (`POST /rewards/{id}/review`). |
| **Kết quả mong đợi** | - Nhiệm vụ chuyển trạng thái `approved`, tự đẩy lệnh `add_minutes` (`+15`) qua WebSocket xuống Agent của Bé An, ghi nhận sự kiện `override_granted` và `AuditLog`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-POL-09 — Tạo "Nhóm tùy chỉnh" (Custom Category): Tên miền + Ứng dụng, Bật/Tắt nhóm & Lý do hiển thị cho trẻ

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-09` |
| **Tiêu đề / Tóm tắt** | Phụ huynh tự tạo thêm một nhóm nội dung ngoài 6 nhóm có sẵn, gom nhiều tên miền và ứng dụng vào một nhóm, bật/tắt cả nhóm bằng một ô tick; Agent áp dụng và hiển thị đúng lý do cho trẻ (NT4) |
| **Điều kiện tiên quyết** | - Đang ở **Luật & Lịch** (`PolicyEditorPage`) của Bé An; DNS Proxy và `AppController` trên VM đang chạy.<br>- Trước khi thử, `nslookup example.com 127.0.0.1` trên VM phân giải IP bình thường và `mspaint.exe` mở được. |
| **Dữ liệu kiểm thử** | - **Tên nhóm mới:** `Giải trí thêm`<br>- **Tên miền:** `example.com` — lý do: `Chưa đến giờ giải trí`<br>- **Ứng dụng:** `mspaint.exe` — lý do: `Chưa đến giờ giải trí` |
| **Các bước thực hiện** | 1. Trong thẻ **Lọc Tên miền, Ứng dụng & SafeSearch**, nhập `Giải trí thêm` vào ô *Tên nhóm mới* → bấm **+ Thêm nhóm** → thẻ mới xuất hiện kèm nhãn **Tùy chỉnh** và `0 mục`.<br>2. Trong thẻ vừa tạo, chọn loại **Tên miền** → nhập `example.com` + lý do → thêm; chọn loại **Ứng dụng** → nhập `mspaint.exe` + lý do → thêm (nhãn đổi thành `2 mục`).<br>3. Bấm **Lưu & Áp dụng** → xem *Lịch sử thay đổi luật*: phiên bản tăng, nội dung có `domain_rules.custom_categories`.<br>4. Trên VM: `nslookup example.com 127.0.0.1` → mở `mspaint.exe`.<br>5. Quay lại Web, **bỏ tick** ô của nhóm `Giải trí thêm` → **Lưu & Áp dụng** → lặp lại bước 4.<br>6. Bấm nút **✕** (Xóa nhóm) trên thẻ nhóm → **Lưu & Áp dụng** → kiểm tra lại lịch sử và tải lại trang. |
| **Kết quả mong đợi** | - Bước 3: server lưu `custom_categories = [{id, label: "Giải trí thêm", enabled: true, domains: ["example.com"], apps: ["mspaint.exe"]}]`, ký Ed25519 và tăng `policy_version`; `AuditLog` ghi thay đổi luật.<br>- Bước 4: `nslookup example.com` trả `NXDOMAIN` kèm popup **NT4** nêu đúng lý do `Chưa đến giờ giải trí` và người đặt luật; `mspaint.exe` bị `AppController` đóng ngay cũng kèm popup lý do.<br>- Bước 5: nhóm bị tắt (`enabled=false`) nhưng **vẫn được lưu**; `example.com` phân giải lại bình thường và `mspaint.exe` mở được.<br>- Bước 6: nhóm biến mất khỏi Policy mới; tải lại trang không còn thẻ `Giải trí thêm`; lịch sử vẫn ghi lần tạo/xóa. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### PAR-POL-10 — Máy vừa ghép đôi đã có ngay Policy v1 gắn với trẻ (90/120 phút theo độ tuổi; máy thứ 2 chép policy)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-10` |
| **Tiêu đề / Tóm tắt** | Không có "khoảng trống" sau khi cài: thiết bị mới ghép đôi tự nhận policy v1 đã ký Ed25519, Web và Agent hiển thị cùng hạn mức **Ngày thường 90 phút / Cuối tuần 120 phút** |
| **Điều kiện tiên quyết** | - Tạo hồ sơ trẻ mới (ví dụ `Bé Test`, độ tuổi `6-11`) chưa có thiết bị nào.<br>- Có 1 mã ghép đôi còn hạn cho trẻ đó *(tham chiếu `PAR-OV-03`)*. |
| **Dữ liệu kiểm thử** | - Trẻ `6-11` (và lặp lại với 1 trẻ `12-15`)<br>- Máy thứ 2 của cùng trẻ (VM khác hoặc fingerprint khác) |
| **Các bước thực hiện** | 1. Ghép đôi máy đầu tiên (`setup.bat` + mã 8 ký tự), **không** mở trang Chính sách trước đó.<br>2. Trên Web mở **Chính sách** của máy vừa ghép → xem phiên bản và hạn mức.<br>3. Trên VM chạy `st` (IPC `/status`) xem `quota_remaining_min` và rê chuột lên Tray.<br>4. Mở **Nhật ký Audit** tìm dòng *Tạo chính sách ban đầu khi ghép đôi máy*.<br>5. Đổi Ngày thường của máy 1 thành `45` phút → **Lưu & Áp dụng**, rồi ghép đôi máy thứ 2 cho cùng trẻ và mở Chính sách của máy 2. |
| **Kết quả mong đợi** | - Bước 2: hiện **phiên bản 1** (không phải 0), Ngày thường `90`, Cuối tuần `120`; trẻ `6-11` chặn sẵn `Mạng xã hội` + `Không phù hợp`, trẻ `12-15` chỉ chặn `Không phù hợp`.<br>- Bước 3: Agent đếm theo đúng 90 phút (ngày thường) / 120 phút (cuối tuần) — trùng với Web, không còn chuyện Agent dùng 120/180 khi chưa có policy.<br>- Bước 4: có dòng audit vai trò **Thiết bị**, giá trị mới ghi rõ *"Chính sách mặc định độ tuổi 6-11: Ngày thường 90 phút, Cuối tuần 120 phút"*.<br>- Bước 5: máy 2 nhận **phiên bản 1 với Ngày thường `45` phút** (chép từ máy 1), audit ghi *"Chép chính sách đang dùng ở máy khác của trẻ"*.<br>- Cài lại `setup.bat` trên **cùng** máy: không sinh thêm policy mới.<br>- Test tự động: `openguard-server: pytest tests/test_initial_policy_on_enroll.py -v` (`4 passed`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
