# Phân vùng 2 — Agent Enforcement (Screen-time, App & Sync): Edge Cases (`AG-ENF-EDGE-01`..`10`)

> **Phân vùng:** **Chi tiết / Biên sâu — Có thể Skip khi demo nhanh; chạy đối chiếu khi Thầy hỏi kỹ** · **Số lượng:** `10 / 10` test case tối đa  
> **Xem Phân vùng 1 (Happy Cases & Demo):** [tc_agent_enforcement_01.md](./tc_agent_enforcement_01.md)

## Thông tin tham chiếu

| Thành phần | Giá trị / Lệnh | Ghi chú |
| --- | --- | --- |
| Offline Fail-Closed threshold | `< 3 ngày` giữ nguyên · `>= 3 ngày` siết 50% | `FailModeEvaluator` & `OfflineTracker` |
| Event Queue | Bảng `pending_events` trong `ogk_agent.db` | Batch 50 event, `idempotency_key` UUIDv4 |

---

### AG-ENF-EDGE-01 — Ngoại tuyến `< 3 ngày` vs `>= 3 ngày` kích hoạt *Fail-Closed có giới hạn*

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Mất mạng dưới 3 ngày vẫn học bình thường theo cache; mất mạng ≥ 3 ngày giảm 50% quota (tối thiểu 30p) & chỉ mở nhóm giáo dục + NT6 |
| **Điều kiện tiên quyết** | - VM có `policy_cache` hợp lệ (ví dụ `quota = 60` phút) và chạy test tự động hoặc chỉnh `offline_since_iso` trong `ogk_agent.db` lùi 73 giờ. |
| **Dữ liệu kiểm thử** | - **Case A:** Mất mạng `12 giờ` (`< 3 ngày`)<br>- **Case B:** Mất mạng `73 giờ` (`>= 3 ngày`) |
| **Các bước thực hiện** | 1. *(Case A)* Ngắt mạng VM ngắn hạn → kiểm tra quota và truy cập web/app theo cache cũ.<br>2. *(Case B)* Thiết lập `offline_since_iso` lùi `>= 72h` (hoặc chạy `pytest tests/test_ogk043_fail_mode.py`) → kiểm tra quota hiệu lực và DNS Proxy. |
| **Kết quả mong đợi** | - **Case A:** Giữ nguyên policy cache gần nhất (không làm gián đoạn việc học).<br>- **Case B:** `FailModeEvaluator` giảm 50% quota (`60p → 30p`), DNS Proxy chỉ cho phép nhóm `education` và danh sách khẩn cấp **NT6**. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-ENF-EDGE-02 — Đệm hàng đợi Ngoại tuyến (`pending_events`), Retry Backoff+Jitter & Chống trùng Idempotency

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Sự kiện phát sinh lúc mất mạng được lưu vào `ogk_agent.db` và đồng bộ lên Server không mất, không trùng khi có mạng lại |
| **Điều kiện tiên quyết** | - Agent đang chạy trên VM. |
| **Dữ liệu kiểm thử** | - Ngắt mạng VM trong 2 phút, mở một số app/web rồi bật mạng lại |
| **Các bước thực hiện** | 1. Tắt card mạng VM, mở `notepad.exe`/`msedge.exe` khoảng 1 phút.<br>2. Xem `agent.log` thấy backoff + jitter khi thử kết nối.<br>3. Bật lại card mạng VM và kiểm tra Báo cáo trên Web (và đối chiếu `idempotency_key`). |
| **Kết quả mong đợi** | - Sự kiện được đệm trong `pending_events(synced=0)` kèm UUIDv4 `idempotency_key`.<br>- Khi kết nối lại, `EventSyncWorker` đẩy batch 50 event lên `/events/batch`, đánh dấu `synced=1` và Server chống trùng chính xác. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-ENF-EDGE-03 — Chống tua đồng hồ qua lần Khởi động lại VM (Reboot Clock Tamper)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Phát hiện gian lận kể cả khi trẻ tắt máy, chỉnh lùi giờ trong BIOS/Windows rồi mới bật lại |
| **Điều kiện tiên quyết** | - VM đã chạy Agent và lưu mốc thời gian trong `agent_state` (`ogk_agent.db`). |
| **Dữ liệu kiểm thử** | - Dừng VM, chỉnh lùi giờ hệ thống sâu hơn mốc đã lưu cuối cùng trong DB |
| **Các bước thực hiện** | 1. Chỉnh lùi đồng hồ VM khi Service đang tắt hoặc trước khi khởi động lại.<br>2. Bật lại Service `OGKAgent` → kiểm tra quota & `agent.log` (hoặc chạy `pytest tests/test_clock_guard_and_idle.py`). |
| **Kết quả mong đợi** | - `ClockGuard` đối chiếu wall-clock hiện tại với mốc cuối lưu trong SQLite, phát hiện tụt thời gian → giữ nguyên `quota_used_sec` và gửi cảnh báo `clock_tamper_detected`. <br>- **Chỉ nhảy LÙI mới là gian lận.** Đồng hồ nhảy TỚI TRƯỚC (Hyper-V Time Sync / NTP sau khi VM trễ giờ, ví dụ +8h22m) được tin: không báo gian lận, giờ lịch tuần theo kịp ngay, `agent.log` ghi *"Đồng hồ hệ thống nhảy tới trước …"* và có sự kiện `clock_forward_jump`. Test: `pytest tests/test_clock_guard_and_idle.py -v`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-ENF-EDGE-04 — Chuyển ngày qua `00:00` (Active Rollover & Ngày thường ↔ Cuối tuần)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Khi đồng hồ bước qua `00:00` sang ngày mới lúc máy đang chạy, quota tự reset về `0` và áp dụng đúng hạn mức T2–T6 / T7–CN |
| **Điều kiện tiên quyết** | - Đặt `quota_weekday_min = 90`, `quota_weekend_min = 120` (hoặc chạy `pytest tests/test_ogk044_quota_weekday_weekend.py tests/test_ogk046_active_rollover.py`). |
| **Dữ liệu kiểm thử** | - Mô phỏng chuyển ngày từ Thứ Sáu `23:59` sang Thứ Bảy `00:01` |
| **Các bước thực hiện** | 1. Dùng máy trước mốc `23:59` (ví dụ đã dùng 10 phút).<br>2. Khi bước qua `00:00` sang Thứ Bảy, kiểm tra `quota_used_sec` và `quota_limit_min`. |
| **Kết quả mong đợi** | - `ScreenTimeCounter` phát hiện đổi ngày (`_check_day_rollover`), tự reset `quota_used_sec = 0` và chuyển hạn mức từ `90` phút sang `120` phút cuối tuần. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-ENF-EDGE-05 — Bảo vệ Tiến trình Hệ thống & Trợ năng NT6 kể cả ở chế độ `Whitelist`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Dù phụ huynh bật chế độ Whitelist khắt khe, Agent tuyệt đối không kill tiến trình hệ thống Windows hay app trợ năng NT6 |
| **Điều kiện tiên quyết** | - Chuyển `app_rules.mode = "whitelist"` chỉ cho phép `winword.exe`. |
| **Dữ liệu kiểm thử** | - Các tiến trình đang chạy: `explorer.exe`, `csrss.exe`, `OGKAgent.exe`, `OGKAgentTray.exe`, `osk.exe` (bàn phím ảo), `lockapp.exe` |
| **Các bước thực hiện** | 1. Bật chế độ `Whitelist` chỉ giữ `winword.exe` → lưu Policy.<br>2. Mở thử `osk.exe` (On-Screen Keyboard) và kiểm tra `explorer.exe`, `OGKAgentTray.exe` trên VM. |
| **Kết quả mong đợi** | - `AppController` giữ nguyên an toàn mọi tiến trình hệ thống, tiến trình OpenGuard và `safety_allowlist.py` (NT6); không làm sập Windows Desktop. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-ENF-EDGE-06 — Tự động làm mới JWT hết hạn (`401` / WS `4401`) & Cách ly Event lỗi (`quarantine`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-EDGE-06` |
| **Tiêu đề / Tóm tắt** | Access Token hết hạn sau 15 phút tự động đổi mới bằng Refresh Token không gián đoạn; event hỏng không làm tắc hàng đợi |
| **Điều kiện tiên quyết** | - Agent chạy liên tục quá 15 phút (hoặc kiểm chứng qua `pytest tests/test_ogk023_auto_refresh.py tests/test_review_event_poison.py`). |
| **Dữ liệu kiểm thử** | - Access Token hết hạn `15p` |
| **Các bước thực hiện** | 1. Để Agent hoạt động liên tục quá 15 phút và kiểm tra `agent.log` khi gọi Heartbeat / WebSocket.<br>2. Kiểm tra cơ chế `quarantine_events` nếu gặp poison event `4xx`. |
| **Kết quả mong đợi** | - Khi gặp `401` hoặc WS close `4401`, `sync_client` / `command_listener` khóa `Lock` gọi `POST /enroll/refresh`, lưu JWT mới mã hóa DPAPI và tiếp tục gửi/nhận bình thường.<br>- Event lỗi `4xx` bị cách ly sau 10 lần thử để không chặn các event hợp lệ sau nó. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-ENF-EDGE-07 — Theo dõi ứng dụng UWP (`ApplicationFrameHost`) & Từ chối Policy bị sửa lén (Ed25519)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-EDGE-07` |
| **Tiêu đề / Tóm tắt** | Ghi nhận đúng tên ứng dụng UWP thực bên trong `ApplicationFrameHost.exe` và từ chối Policy sai chữ ký Ed25519 |
| **Điều kiện tiên quyết** | - Mở một app UWP trên Windows (ví dụ **Calculator** / **Settings**) trên VM. |
| **Dữ liệu kiểm thử** | - App UWP (Calculator) và kiểm tra đối chiếu chữ ký Ed25519 *(tham chiếu `PAR-POL-EDGE-03`)* |
| **Các bước thực hiện** | 1. Mở app **Calculator** (UWP) trên VM trong 30s rồi chuyển sang cửa sổ khác → xem tên tiến trình ghi nhận ở Báo cáo / `agent.log`.<br>2. Đối chiếu kiểm tra từ chối Policy giả chữ ký (`PAR-POL-EDGE-03`). |
| **Kết quả mong đợi** | - `foreground_app.py` trích xuất được đúng tiến trình con bên trong `ApplicationFrameHost.exe` (ví dụ `calculatorapp.exe`).<br>- Mọi thay đổi thủ công trong `policy_cache` thiếu chữ ký Ed25519 đều bị từ chối. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-ENF-EDGE-08 — Giới hạn thời gian Zoom / App học khi trẻ lạm dụng mở trò chuyện (`group_quotas_min`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-EDGE-08` |
| **Tiêu đề / Tóm tắt** | Kiểm tra 2 cách giới hạn thời gian Zoom nếu trẻ mở Zoom tán gẫu quá lâu: đặt ngân sách nhóm `study` hoặc chuyển `zoom.exe` sang nhóm `other` |
| **Điều kiện tiên quyết** | - Đang mở **Luật & Lịch** trên Web Phụ huynh và VM đang trực tuyến. |
| **Dữ liệu kiểm thử** | - **Cách A:** Đặt `group_quotas_min["study"] = 2` (phút) trong Policy<br>- **Cách B:** Thêm rule `match_type="name"`, `value="zoom.exe"`, `action="allow"`, `group="other"` |
| **Các bước thực hiện** | 1. *(Cách A)* Đặt ngân sách riêng cho nhóm `study` là `2` phút → mở `zoom.exe` trên VM quá `2` phút.<br>2. *(Cách B)* Để trống ngân sách `study` (miễn trừ app học khác), nhưng gắn `zoom.exe` vào nhóm `other` → mở Zoom và theo dõi `quota_used_sec` tổng ngày. |
| **Kết quả mong đợi** | - **Cách A:** Vì `"study" in group_quotas`, `study_unlimited = False` → dùng Zoom vừa bị trừ quota ngày vừa bị `AppController` đóng kèm thông báo NT4 khi hết 2 phút nhóm `study`.<br>- **Cách B:** Dùng `zoom.exe` vẫn trừ vào tổng quota ngày bình thường, trong khi các app học khác trong nhóm `study` vẫn được miễn trừ. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-ENF-EDGE-09 — Trẻ tắt Wi-Fi / ngắt mạng để lách luật chơi game offline (có vs chưa có trong `blacklist`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-EDGE-09` |
| **Tiêu đề / Tóm tắt** | Kiểm tra hiệu lực ngoại tuyến khi trẻ ngắt mạng chơi game offline: game đã vào `blacklist` vẫn bị kill ngay; game chưa vào `blacklist` vẫn bị trừ quota ngày (hoặc bị chặn ngay nếu bật `whitelist`) |
| **Điều kiện tiên quyết** | - VM đã đồng bộ `policy_cache` hợp lệ (ví dụ `quota_weekday_min = 5`, game A nằm trong `blacklist`, game B chưa có trong `app_rules`). |
| **Dữ liệu kiểm thử** | - **Nhánh 1 (`blacklist` — game đã sync):** `game_blocked.exe` đã có rule `action="block"` trong `policy_cache`.<br>- **Nhánh 2 (`blacklist` — game chưa có trong list):** `game_offline.exe` chưa có rule trong `app_rules`.<br>- **Nhánh 3 (`whitelist`):** Chuyển `app_rules.mode = "whitelist"` đã sync xuống VM rồi mới ngắt mạng. |
| **Các bước thực hiện** | 1. Tắt Wi-Fi / ngắt card mạng VM (`OfflineTracker` chuyển sang trạng thái ngoại tuyến).<br>2. *(Nhánh 1)* Mở `game_blocked.exe`.<br>3. *(Nhánh 2)* Mở `game_offline.exe`, giữ cửa sổ foreground chơi liên tục đến khi hết `5` phút quota ngày.<br>4. *(Nhánh 3)* Với policy `whitelist` đã đồng bộ sẵn, ngắt mạng và mở `game_offline.exe` (không nằm trong danh sách cho phép).<br>5. Bật mạng lại cho VM. |
| **Kết quả mong đợi** | - **Nhánh 1:** Dù mất mạng, `AppController.enforce_once()` vẫn đọc `policy_cache` và gọi `terminate_process()` kill `game_blocked.exe` ngay lập tức, hiện thông báo bị chặn trên Tray và lưu event `blocked_app` vào `pending_events`.<br>- **Nhánh 2:** Ở mode `blacklist`, `evaluate_app()` trả `default_allow` nên chưa kill ngay, nhưng `ScreenTimeCounter._tick()` vẫn cộng dồn `quota_used_sec` từng giây và **khóa máy ngay khi hết quota ngày** (nếu ngắt mạng `>= 3` ngày, `FailModeEvaluator` còn cắt 50% quota, tối thiểu 30 phút/ngày).<br>- **Nhánh 3:** Ở mode `whitelist`, `evaluate_app()` trả `whitelist_not_listed` và kill `game_offline.exe` ngay cả khi offline.<br>- Bước 5: Toàn bộ log `blocked_app` và sử dụng trong lúc offline được flush lên Server đầy đủ. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-ENF-EDGE-10 — Hết hạn mức nhóm (Notepad++ 1 phút) chỉ đóng ứng dụng của trẻ, VM không bị treo/crash

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-ENF-EDGE-10` |
| **Tiêu đề / Tóm tắt** | Mọi tiến trình không khớp luật đều thuộc nhóm mặc định `other`. Khi nhóm hết hạn mức, Agent chỉ được đóng ứng dụng người dùng đang có cửa sổ, **không** đóng tiến trình nền của Windows/Hyper-V (SearchHost, vmtoolsd, `rdpclip`, dịch vụ chạy dưới SYSTEM...) |
| **Điều kiện tiên quyết** | - Agent chạy trên VM, Tray online.<br>- Trên Web, policy của máy có luật `notepad++.exe` (cho phép, nhóm `other`) và hạn mức nhóm `other` = `1` phút *(hoặc chế độ Whitelist chỉ liệt kê Notepad++)*. |
| **Dữ liệu kiểm thử** | - Ứng dụng: Notepad++ mở sẵn trên VM, kèm Chrome/Edge và Task Manager để quan sát tiến trình. |
| **Các bước thực hiện** | 1. Mở Notepad++ và thao tác liên tục quá `1 phút`.<br>2. Quan sát Notepad++ và các cửa sổ khác trên VM, Start menu, thanh tìm kiếm, kết nối Hyper-V (enhanced session).<br>3. Mở `agent.log` và tab Báo cáo trên Web. |
| **Kết quả mong đợi** | - Notepad++ bị đóng kèm thông báo NT4 *"Đã dùng hết thời gian của nhóm ứng dụng này"*.<br>- VM **không** treo, không mất kết nối Hyper-V, Start menu/tìm kiếm/đồng hồ vẫn hoạt động; không có tiến trình hệ thống nào bị đóng (Task Manager vẫn đủ `SearchHost`, `ShellExperienceHost`, `vmtoolsd`...).<br>- Việc đóng "ngầm" (hết hạn mức nhóm, Whitelist) chỉ áp dụng cho tiến trình của tài khoản trẻ, có cửa sổ hiển thị và không nằm trong thư mục Windows; tiến trình của SYSTEM/LOCAL SERVICE/Session 0 luôn được bỏ qua.<br>- Test tự động: `openguard-agent: pytest tests/test_app_controller_safe_terminate.py -v` (`6 passed`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
