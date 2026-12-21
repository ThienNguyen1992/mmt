# Phân vùng 1 — Agent Enforcement (Screen-time, App & Sync): Happy Cases & Demo (`AG-ENF-01`..`09`)

> **Phân vùng:** **Bắt buộc chạy khi Demo / Quay clip Báo cáo Đồ án** · **Số lượng:** `9 / 10` test case tối đa  
> **Xem tiếp Phân vùng 2 (Edge Cases — Có thể Skip):** [tc_agent_enforcement_02_edge_cases.md](./tc_agent_enforcement_02_edge_cases.md)  
> **Lưu ý phân ranh giới:** Thao tác bấm lệnh / lưu Policy trên Web đã ở `parent/` ([PAR-OV-05/06](./../parent/tc_parent_overview_01.md), [PAR-POL-01..03](./../parent/tc_parent_policy_01.md)); mục này kiểm tra **hiệu lực thực thi trên Hyper-V VM**.

## Thông tin môi trường kiểm thử

| Thành phần | Giá trị mẫu | Ghi chú |
| --- | --- | --- |
| Phụ huynh trên Web | `phuhuynh.demo@example.com` / `DemoPassword123!` | Dùng để cấu hình Policy cho máy VM |
| Khoảng kiểm tra `ScreenTimeCounter` | Tick mỗi `1s`, cộng `5s` | Ân hạn `60s`, cảnh báo mốc `10 / 5 / 1` phút |
| Khoảng Idle | `300s` (5 phút) | Dừng cộng giờ khi không thao tác chuột/phím |

---

### AG-ENF-01 — Đếm giờ sử dụng, Cảnh báo `10/5/1` phút, Ân hạn `60s` & Khóa màn hình

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-01` |
| **Tiêu đề / Tóm tắt** | Xác minh máy trẻ đếm đúng thời gian thực, hiện cảnh báo 1 phút cuối, đếm ngược ân hạn 60s rồi khóa màn hình |
| **Điều kiện tiên quyết** | - Đã đặt `Ngày thường = 3` phút trên Web *(tham chiếu `PAR-POL-01`)* và thiết bị trên VM đang trực tuyến. |
| **Dữ liệu kiểm thử** | - **Hạn mức:** `3` phút (`180s`) + **Ân hạn:** `60s` |
| **Các bước thực hiện** | 1. Thao tác liên tục (di chuột/gõ phím) trên Hyper-V VM.<br>2. Theo dõi thông báo Toast và tooltip Tray trong 4 phút.<br>3. Ghi lại thời điểm hết giờ và lúc màn hình Windows tự khóa. |
| **Kết quả mong đợi** | - Khi còn 1 phút: Tray bật cảnh báo sắp hết giờ.<br>- Hết `3` phút: Tray thông báo **60 giây ân hạn** để lưu bài.<br>- Sau đúng `60s` ân hạn (`~4 phút` tổng): Tray gọi `LockWorkStation()` khóa màn hình Windows trên VM. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-ENF-02 — Tạm dừng đếm giờ khi khóa màn hình `Win + L` (`SessionLockMonitor`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-02` |
| **Tiêu đề / Tóm tắt** | Khi trẻ bấm `Win + L` (hoặc khóa màn hình Windows), Agent không trừ thời gian sử dụng |
| **Điều kiện tiên quyết** | - Đang còn hạn mức sử dụng trên VM (ví dụ quota `60` phút). |
| **Dữ liệu kiểm thử** | - Khóa phiên trên VM trong `60 giây` bằng **một trong**: `Win + L` / Start → bấm tên tài khoản → **Lock** / menu Hyper-V **Action → Ctrl+Alt+Delete → Lock** (VM không nhận được `Win + L` khi chạy trong cửa sổ vmconnect) |
| **Các bước thực hiện** | 1. Rê chuột lên Tray xem thời gian đã dùng hiện tại (hoặc kiểm tra `ogk_agent.db`).<br>2. Khóa phiên bằng một cách ở cột Dữ liệu và giữ nguyên trạng thái khóa trong `60 giây`.<br>3. Mở khóa lại Windows và kiểm tra lại số giây đã dùng.<br>4. Mở `agent.log` trên VM và tìm các dòng `Tạm dừng trừ giờ: phiên đang khóa...` / `Tiếp tục trừ giờ...`. |
| **Kết quả mong đợi** | - Telemetry từ Tray / `SessionLockMonitor` báo phiên đang khóa → `ScreenTimeCounter` tạm dừng, `quota_used_sec` **không tăng thêm** trong 60 giây khóa màn hình (kể cả khi Tray đo sai: Service tự đối chiếu cờ khóa của phiên qua WTS).<br>- `agent.log` ghi đúng một dòng *Tạm dừng trừ giờ* khi khóa và một dòng *Tiếp tục trừ giờ* khi mở khóa. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-ENF-03 — Tạm dừng đếm giờ khi không thao tác chuột/phím ≥ 5 phút (`IdleDetector`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-03` |
| **Tiêu đề / Tóm tắt** | Rời khỏi máy không đụng chuột/bàn phím từ `300s` (5 phút) trở lên thì ngừng cộng thời gian |
| **Điều kiện tiên quyết** | - Máy VM đang mở Desktop (không khóa `Win + L`) và còn quota ngày. |
| **Dữ liệu kiểm thử** | - Để yên hoàn toàn chuột/bàn phím trên VM trong `6 phút` (`> 300s`) |
| **Các bước thực hiện** | 1. Ghi nhận thời gian đã dùng hiện tại trên Tray.<br>2. Không tác động bất kỳ chuột/phím nào lên cửa sổ VM trong `6 phút`.<br>3. Quay lại di chuột kiểm tra số phút đã dùng trên Tray / Web. |
| **Kết quả mong đợi** | - Trong 5 phút đầu vẫn đếm bình thường; từ mốc `>= 300s` không thao tác (`GetLastInputInfo`), `IdleDetector` trả `is_idle()=True` và **ngừng cộng quota** cho tới khi trẻ thao tác lại. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-ENF-04 — Thực thi Lưới lịch tuần `7×48` trên VM (Khóa ngoài giờ `≤ 5s`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-04` |
| **Tiêu đề / Tóm tắt** | Kiểm tra Agent khóa máy trong ≤ 5 giây khi khung giờ hiện tại chuyển sang `B` và tự mở khi về `A` |
| **Điều kiện tiên quyết** | - Đã đặt ô 30 phút hiện tại trên Web thành **Khóa (`B`)** *(tham chiếu `PAR-POL-02`)*. |
| **Dữ liệu kiểm thử** | - Lưới `7×48` (`weekly_schedule` ký tự `'B'` ở slot hiện tại) |
| **Các bước thực hiện** | 1. Sau khi Agent đồng bộ policy mới (`≤ 60s` hoặc ngay qua WS), bấm giờ kiểm tra độ trễ từ lúc nhận policy tới lúc màn hình VM khóa.<br>2. Đổi ô đó về **Cho phép (`A`)** trên Web và kiểm tra lại trạng thái khóa trên Tray. |
| **Kết quả mong đợi** | - `ScreenTimeCounter` kiểm tra `is_allowed_now()` mỗi `1s` + Tray heartbeat mỗi `1s` → máy bị khóa trong **`≤ 5s`**.<br>- Khi ô về `'A'`, Agent tự gỡ trạng thái khóa ngoài giờ. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-ENF-05 — Ngân sách theo nhóm App (`game = 45p`) & Miễn trừ nhóm Học tập (`study`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-05` |
| **Tiêu đề / Tóm tắt** | Dùng app học tập (`study` không giới hạn) không trừ tổng quota ngày; hết ngân sách nhóm `game` tự đóng app game |
| **Điều kiện tiên quyết** | - Đã đặt `group_quotas_min: {"game": 2}` (hoặc `45` phút) và để trống `study` *(tham chiếu `PAR-POL-03`)*. |
| **Dữ liệu kiểm thử** | - **App học tập (`study`):** `winword.exe` (hoặc `notepad.exe` nếu gắn nhóm `study`)<br>- **App game (`game`):** app test gắn nhóm `game` |
| **Các bước thực hiện** | 1. Mở app nhóm `study` sử dụng ở cửa sổ tiền cảnh trong `1–2 phút` → quan sát số giây quota ngày còn lại.<br>2. Chuyển sang dùng app nhóm `game` vượt quá ngân sách nhóm đã đặt. |
| **Kết quả mong đợi** | - Khi dùng app nhóm `study`: tổng quota ngày **không bị trừ** (nhưng vẫn ghi nhận thời lượng dùng để thống kê).<br>- Khi hết ngân sách nhóm `game`: `AppController` đóng app game và hiện thông báo hết giờ chơi game, trong khi các app khác vẫn dùng bình thường. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-ENF-06 — Chống chỉnh đồng hồ Windows lùi `3 giờ` (`ClockGuard`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-06` |
| **Tiêu đề / Tóm tắt** | Khi trẻ chỉnh lùi giờ hệ thống 3 giờ để ăn gian quota, Agent giữ nguyên thời gian dùng và báo cảnh báo an ninh |
| **Điều kiện tiên quyết** | - Agent đang chạy trên VM; nhớ tắt đồng bộ giờ tự động Windows nếu muốn chỉnh lùi giờ bằng tay. |
| **Dữ liệu kiểm thử** | - Chỉnh giờ Windows trong VM lùi lại **3 giờ** (`> ngưỡng 120s`) |
| **Các bước thực hiện** | 1. Ghi nhận số phút còn lại hiện tại trên Tray.<br>2. Mở Settings Windows trên VM, chỉnh lùi đồng hồ lại **3 giờ**.<br>3. Đợi 10–20 giây, kiểm tra thời gian còn lại trên Tray và Web Phụ huynh. |
| **Kết quả mong đợi** | - `ClockGuard` đối chiếu `GetTickCount64`/`time.monotonic` phát hiện gian lận (`> 120s`) → **quota còn lại không tăng thêm**, không reset ngày giả.<br>- Ghi sự kiện `quota_warning` (`clock_tamper:...`) và gửi cờ `clock_tamper_detected` hiện banner cảnh báo lên Web. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-ENF-07 — Chặn ứng dụng theo SHA-256 (đổi tên `notepad.exe` → `game.exe`) + Popup NT4

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-07` |
| **Tiêu đề / Tóm tắt** | Xác minh `AppController` quét, băm SHA-256 và đóng `game.exe` dù bị đổi tên, kèm cửa sổ giải thích NT4 |
| **Điều kiện tiên quyết** | - Đã thêm luật chặn SHA-256 của `notepad.exe` *(tham chiếu `PAR-POL-03`)*. |
| **Dữ liệu kiểm thử** | - Copy `C:\Windows\System32\notepad.exe` ra Desktop thành `game.exe` (và thử đổi tên ngược lại thành `winword.exe` — giả danh app học tập) |
| **Các bước thực hiện** | 1. Double-click mở `game.exe` trên Desktop của VM.<br>2. Đổi tên `game.exe` (hoặc file game bị chặn theo SHA-256) thành `winword.exe` rồi mở lại.<br>3. Quan sát phản ứng của hệ thống và thông báo từ Tray. |
| **Kết quả mong đợi** | - Trong 1 chu kỳ quét, `AppController.enforce_once()` đối chiếu SHA-256 khớp luật chặn (`hash > path > name`) → gọi `terminate_process()` đóng ngay tiến trình dù đổi thành `game.exe` hay giả danh `winword.exe`.<br>- `NotificationPoller` bật popup **NT4** giải thích rõ ứng dụng bị chặn do vi phạm quy tắc (kèm sự kiện `blocked_app` gửi về Server). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-ENF-08 — Nhận lệnh WS `< 5s` trên VM & Đồng bộ tên app thật từ PE `.exe`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-08` |
| **Tiêu đề / Tóm tắt** | Kiểm tra phía Agent nhận lệnh khẩn từ Web `< 5s` và tự đọc `FileDescription` của `.exe` lạ đồng bộ lên Báo cáo Web |
| **Điều kiện tiên quyết** | - VM đang trực tuyến; kết nối WebSocket `CommandListener` đang mở. |
| **Dữ liệu kiểm thử** | - Lệnh từ Web (`PAR-OV-05/06`) và mở 1 app không nằm sẵn trong bảng `APP_DISPLAY_NAMES` (có PE `FileDescription`) |
| **Các bước thực hiện** | 1. Trên Web bấm **Khóa ngay** / **+15 phút** *(tham chiếu `PAR-OV-05/06`)* → đo thời gian VM thực thi.<br>2. Mở một ứng dụng ngoài bảng tĩnh trên VM khoảng 15s, rồi xem mục Top App trên Web Báo cáo. |
| **Kết quả mong đợi** | - VM khóa/cộng giờ trong **`< 5s`** và hiện toast thông báo.<br>- `app_name_registry` ghi nhận tên thân thiện đọc từ PE `.exe`, đẩy qua `POST /events/app-names` để Web hiển thị đúng tên ứng dụng. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-ENF-09 — Mở Zoom (`study`) ở nền nhưng mở Game ở cửa sổ tiền cảnh vẫn bị tính giờ

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-09` |
| **Tiêu đề / Tóm tắt** | Chống lách giờ miễn trừ học tập: trẻ mở Zoom/app học chạy nền để che mắt nhưng chơi game ở cửa sổ chính vẫn bị trừ quota |
| **Điều kiện tiên quyết** | - Nhóm `study` (`zoom.exe` / `winword.exe`) đang được miễn trừ tổng quota ngày (không đặt giới hạn trong `group_quotas_min`).<br>- Đang có một game (hoặc app thuộc nhóm `game`/`other`) không bị chặn. |
| **Dữ liệu kiểm thử** | - **App chạy nền:** `zoom.exe` (hoặc `winword.exe`)<br>- **App cửa sổ chính (foreground):** Game / trình duyệt giải trí |
| **Các bước thực hiện** | 1. Mở `zoom.exe` (hoặc `winword.exe`) rồi thu nhỏ hoặc để nằm phía sau.<br>2. Click mở cửa sổ Game lên phía trước (`foreground`) và chơi trong `1–2 phút`.<br>3. Quan sát đồng hồ đếm giây trên tooltip Tray / Mini Dashboard. |
| **Kết quả mong đợi** | - `ScreenTimeCounter` đọc tiến trình **foreground đang active (`_user_fg_process`)** từ Tray → nhận diện `fg_group = "game"` (`study_unlimited = False`).<br>- Tổng quota ngày (`quota_used_sec`) và thời lượng nhóm `game` **vẫn bị trừ đều từng giây**, không bị đánh lừa bởi app học đang mở ngầm. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
