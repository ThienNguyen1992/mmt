# Giải thích Chi tiết Từng Module cho `00_cau_truc_thu_muc` (`OpenGuard Kids`)

> **Điều hướng nhanh:** [00 Cấu trúc](../00_cau_truc_thu_muc.md) · [01 Khởi chạy](../01_huong_dan_chay_du_an.md) · [02 Tính năng & Flow](../02_tong_hop_tinh_nang_va_flow.md) · [03 Kiểm thử](../03_huong_dan_test_tinh_nang.md) · [04 Chứng chỉ TLS & Ed25519](../04_cert.md) · [05 Test Alert](../05_test_alert.md) · [06 Phân chia API](../06_phan_chia_api_web_va_agent.md) · [07 Mindmap & Sequence](../07_mindmap_luong_tinh_nang.md) · [08 Đối chiếu đề bài](../08_mo_ta_do_an_va_doi_chieu.md) · [09 Quay clip Demo](../09_huong_dan_quay_clip_demo.md) · **Chi tiết từng module (`cau_truc_thu_muc/`)**

Nếu [00 — Cấu trúc Thư mục](../00_cau_truc_thu_muc.md) là **bản đồ nhanh** để tra xem tệp nào nằm ở đâu, thì tài liệu này giải thích **sâu và dễ hiểu** cách hoạt động bên trong từng phần: **vì sao cần module đó, cơ chế xử lý từng bước và ví dụ Input → Output thực tế** (hữu ích khi đọc code, sửa lỗi hoặc trả lời vấn đáp).

---

## Phần 1 — Module Dùng chung (`shared_utils/`) & Tiện ích Mạng Agent (`agent/core/`)

> **Kiến trúc 2 mã nguồn độc lập:** Dự án đã loại bỏ package trung gian `openguard-shared` và các file lab không dùng. Bốn module nghiệp vụ dùng chung (`app_names.py`, `policy_history.py`, `request_limits.py`, `schedule_utils.py`) được đặt tại `openguard-server/app/shared_utils/` và `openguard-agent/agent/shared_utils/` (có test `test_shared_utils_stay_in_sync_with_agent` kiểm tra đồng bộ 100%); còn `backoff.py` và `network_constants.py` nằm trực tiếp trong `openguard-agent/agent/core/`.

### 1.1 `app_names.py` (`app/shared_utils/` & `agent/shared_utils/`) — Tên ứng dụng thân thiện (đa tầng fallback)
- **Bài toán:** Nhật ký Agent gửi lên Server chỉ chứa tên tiến trình thô như `msedge.exe` hay `r5apex.exe` (tối giản dữ liệu theo NT2), nhưng báo cáo Web và màn hình trẻ cần hiển thị tên thân thiện.
- **Cơ chế ưu tiên 4 tầng (`resolve_app_display_name`):**
  1. Tra bảng chuẩn `APP_DISPLAY_NAMES` (ví dụ `msedge.exe` → `"Microsoft Edge"`).
  2. Tra `overrides` (`AppDisplayName`) do Agent đã đọc từ máy trẻ gửi lên Server.
  3. Đọc trực tiếp metadata PE `FileDescription` / `ProductName` từ file `.exe` trên Windows (`_read_windows_file_description`).
  4. Fallback làm đẹp tên file thô (`_fallback_pretty_name`): bỏ `.exe`, thay `_`/`-` thành khoảng trắng, viết hoa chữ cái đầu cho từ viết thường.
- **Ví dụ thực tế:**
  - Có trong bảng: `resolve_app_display_name("code.exe")` → `"Visual Studio Code"`.
  - App lạ có PE metadata: `r5apex.exe` → đọc `FileDescription` ra `"Apex Legends"`, sync qua `POST /events/app-names` để Web cũng hiện `"Apex Legends"`.
  - Đổi tên `notepad.exe` thành `game.exe`: PE header bên trong vẫn ghi `"Notepad"` (trong khi `AppController` vẫn chặn đúng dựa trên mã băm SHA-256).
  - Thiếu metadata PE: `my_custom-app.exe` → `"My Custom App"`; `""` → `"Application"`.

### 1.2 `schedule_utils.py`, `request_limits.py` & `policy_history.py` (`app/shared_utils/` & `agent/shared_utils/`)
- **`schedule_utils.py` *(Core Runtime — Server & Agent)*:** Quản lý ma trận lịch tuần `7 ngày × 48 ô` (mỗi ô 30 phút = `336` slot). Server (`app/schemas/policy.py`) dùng `WEEKLY_SLOTS` để kiểm tra độ dài chuỗi lịch, còn Agent (`screen_time.py`) gọi `is_allowed_now()` mỗi `1` giây để khóa máy trong `≤ 5s` nếu ngoài khung giờ.
  - Ví dụ: Thứ Hai `08:30` → `get_current_slot_index()` trả slot `17`; nếu ký tự tại vị trí `17` là `'A'` thì `is_allowed_now()` trả `True`, `'B'` trả `False`.
- **`request_limits.py` *(Core Runtime — Server & Agent)*:** Giới hạn số lượt xin thêm 15 phút trong ngày ở cả `app/routers/events.py` (Server) và `ipc_server.py` (Agent) tùy theo thời gian còn lại trước `24:00`:
  - `<= 23:15`: tối đa `3` lần (`45p`); `23:16..23:30`: `2` lần (`30p`); `23:31..23:45`: `1` lần (`15p`); `> 23:45`: `0` lần.
- **`policy_history.py` *(Core Runtime — Server & Agent)*:** Biến sự khác biệt giữa 2 JSON Policy thành các câu tiếng Việt dễ hiểu cho thẻ *"Bố mẹ đã đổi luật gì?"* (`app/routers/policy.py` và `tray/kid_text.py`).
  - Ví dụ: `quota_weekday_min` từ `90` → `60` và thêm `tiktok.com` → `[('⏰', 'Ngày thường (T2–T6): đổi từ 90 phút thành 60 phút.'), ('🔒', 'Chặn thêm trang web: tiktok.com.')]`.

### 1.3 `backoff.py` & `network_constants.py` (`openguard-agent/agent/core/`)
- **`backoff.py` — Giãn thời gian thử lại có trần + Jitter dương:**
  - Khi Server tắt hoặc rớt mạng, nếu hàng loạt máy trẻ (hoặc các worker `CommandListener`, `SyncClient`) cùng thử lại mỗi 1 giây hoặc thức dậy đúng một tích tắc sẽ gây hiệu ứng *Thundering Herd*.
  - `compute_backoff_with_jitter` tính `base = min(max_sec, base_sec * 2^(attempt - 1))` rồi cộng thêm jitter dương `[0, base * jitter_ratio]`.
  - Ví dụ (`base_sec=5.0, max_sec=300.0, jitter_ratio=0.2`): lần 1 chờ `5.0–6.0s`, lần 3 chờ `20.0–24.0s`, lần 8 chạm trần `300.0–360.0s`.
- **`network_constants.py` — Hằng số IP/Cổng chuẩn:** Tập trung các hằng số dùng thực tế trong Agent (`HTTPS_API_PORT=8443`, `DNS_PROXY_PORT=53`, `IPC_PORT=17321`, `DOH_UPSTREAM_HOST="94.140.14.14"`) cho `dns_proxy/`, `firewall/`, `ipc_server.py`, `network_diag.py` và `tray/`, cùng đặc tả `NetworkComponent` / `NetworkFlow` kiểm thử tại `test_e0_agent_skeleton.py`.

---

## Phần 2 — Backend Server (`openguard-server/app/` & `scripts/`)

### 2.1 Bảo mật, Mật mã & Phòng chống IDOR
| Nhóm file | Cơ chế hoạt động cốt lõi | Ví dụ minh họa |
|---|---|---|
| `app/core/crypto.py` & `security.py` | - **Mật khẩu phụ huynh/admin:** băm bằng Argon2id.<br/>- **Dữ liệu nhạy cảm trong DB (`Child.name_enc`, `Device.fingerprint_enc`, `totp_secret_enc`):** mã hóa AES-256-GCM; tái sử dụng khóa & thực thể `AESGCM` qua `@lru_cache`.<br/>- **Chính sách (`Policy`):** chuẩn hóa JSON tất định (`canonical_policy_json`) rồi ký **Ed25519**; Server cache đọc PEM theo `st_mtime_ns`. | `encrypt_aes_gcm("Bé An")` → chuỗi Base64 chứa `12B nonce + ciphertext + tag`; đổi 1 dấu phẩy trong DB khi chưa ký lại → Agent từ chối ngay. |
| `app/core/csrf.py` & `auth.py` | - Đăng nhập đúng cấp cookie phiên `ogk_session` (`HttpOnly`, `Secure`, `SameSite=Lax`, hạn `12h`) qua `_issue_session()`.<br/>- Bật 2FA TOTP → `POST /auth/login` trả `requires_totp=True` + JWT thử thách `5p`, qua bước `/auth/login/totp` kiểm tra OTP 6 số hoặc 1 trong 8 mã backup băm SHA-256.<br/>- Mọi request ghi (`POST`/`DELETE`) phải gửi kèm `X-CSRF-Token` gắn với `session_token`. | Sai mật khẩu hoặc OTP `5` lần liên tiếp → khóa tài khoản `15` phút (`HTTP 423`); gọi API ghi thiếu `X-CSRF-Token` → `HTTP 403`. |
| `app/core/deps.py` & `helpers.py` | - `deps.py` tách 3 luồng xác thực: `get_current_admin`, `get_current_parent`, `get_current_device` (Bearer JWT 15p).<br/>- `helpers.py` cung cấp `get_owned_child()` và `get_owned_device()` kiểm tra quyền sở hữu trực tiếp trong câu truy vấn SQL (chống IDOR), cùng `as_utc_optional()` và `get_client_ip()`. | Tài khoản `admin` gọi `/reports/{id}/daily` → chặn `403`; Phụ huynh A truyền ID máy của Phụ huynh B → `get_owned_device()` trả `404`. |
| `app/core/ws_manager.py` & `commands.py` | - Giữ map kết nối WebSocket theo `device_id`.<br/>- Khi phụ huynh gửi lệnh (`lock_now`, `unlock`, `add_minutes`, `wipe_local_cache`), gọi `enqueue_or_send_command()`: nếu Agent đang online thì đẩy thẳng qua WS (`< 5s`); nếu Agent tạm offline thì đẩy vào hàng đợi `pending_offline` bảo vệ bằng `threading.Lock` (`_queue_lock`, tối đa `100` lệnh/thiết bị) để nhịp heartbeat kế tiếp lấy về. | Máy trẻ đang mất mạng lúc bấm *Mở khóa* → lệnh nằm an toàn trong `pending_offline`, khi trẻ có mạng lại heartbeat sẽ kéo về thực thi ngay. |
| `app/database.py` | Mở SQLite với `PRAGMA journal_mode=WAL`, `foreign_keys=ON` và `busy_timeout`. | Cho phép nhiều request đọc báo cáo song song với tiến trình Server ghi sự kiện mà không báo `database is locked`. |

### 2.2 Xử lý Nghiệp vụ & Tối ưu Truy vấn
- **`app/routers/enroll.py` (`OpenGuardKids-Agent-Setup.zip`):**
  - Sinh mã ghép đôi 8 ký tự (bỏ `0/O`, `1/I`, hạn 10 phút) sau khi phụ huynh xác nhận Nghị định 13/2023.
  - Khi bấm tải Agent, `_is_safe_host()` kiểm tra IP/hostname để chống chèn lệnh vào `setup.bat`, sau đó đóng gói động `.zip` gồm `OGKAgent.exe`, `OGKAgentTray.exe`, `certs/ca.crt`, `certs/server.crt`, `agent_bootstrap.json` và các script `.bat`/`.vbs`.
- **`app/routers/events.py` (`POST /events/batch`):**
  - Tiếp nhận lô tối đa 50–200 event; nạp trước toàn bộ `idempotency_key` đã có trong DB bằng **1 truy vấn `IN (...)`** thay vì query từng dòng, bỏ qua bản ghi trùng lặp (chống đếm 2 lần khi mạng chập chờn).
  - Nếu gặp `EventType.unlock_request` (`extra_time` hoặc `wrong_block`), tự động tạo `ChildRequest` cho phụ huynh duyệt (kèm cache đếm lượt xin thêm giờ theo ngày).
- **`app/services/report_service.py` & `app/routers/privacy.py`:**
  - `get_daily_report()` gộp toàn bộ số liệu tóm tắt ngày, thời lượng theo app và phân bố 24 giờ địa phương (`tz_offset_min`) chỉ trong **1 truy vấn Event** (thay vì 4 truy vấn riêng lẻ).
  - `get_transparency_report()` tổng hợp dữ liệu minh bạch 7 ngày chỉ trong **1 truy vấn Event** (thay vì 10 truy vấn).
  - `delete_all_child_data()` (`POST /privacy/{child_id}/delete-all`) xóa sạch `Event`, `ChildRequest`, `RewardTask`, `DeviceAlert`, `AppDisplayName` và đẩy `wipe_local_cache` xuống Agent; `retention_service.py` tự dọn dữ liệu quá `90` ngày mỗi 24h.
- **`app/routers/dashboard.py` & `admin.py`:**
  - Đã gộp truy vấn theo lô `Child.parent_id.in_(...)` và `Device.child_id.in_(...)` để loại bỏ N+1 query khi tải danh sách gia đình/thiết bị.

---

## Phần 3 — Windows Agent Nền (`openguard-agent/agent/core/` & `service/`)

### 3.1 Bảo vệ Cục bộ, ACL, DPAPI & TLS Pinning
| Module | Vì sao cần & Cơ chế hoạt động | Ví dụ thực tế |
|---|---|---|
| `account_check.py` | Đề bài yêu cầu tài khoản trẻ phải là Standard User. Tray chạy trong User Session đọc `TokenGroups` từ token tiến trình và kiểm tra sự có mặt của SID chuẩn **`S-1-5-32-544`** (`BUILTIN\Administrators`) — bất biến theo mọi ngôn ngữ Windows và chạy được dù UAC bật. | Trẻ đăng nhập bằng tài khoản có quyền Admin → `is_member_of_administrators()` trả `True` → heartbeat gửi cờ `child_account_is_admin` lên Web hiện banner đỏ. |
| `acl_hardening.py` | Tách dữ liệu nhạy cảm khỏi người dùng thường: `DATA_DIR` (`C:\ProgramData\OpenGuardKids\data`) chỉ cấp quyền cho `SYSTEM` & `Administrators` và tắt kế thừa quyền cha; `IPC_DIR` cấp thêm quyền chỉ đọc cho `Users` để Tray lấy `ipc_token.txt`. | User thường mở `dir C:\ProgramData\OpenGuardKids\data` → bị Windows từ chối `Access is denied`, không sửa hay xóa được `ogk_agent.db`. |
| `config.py` & `secure_storage.py` | Token JWT & Refresh Token không bao giờ lưu chữ thô xuống ổ đĩa: `save_config()` mã hóa bằng Windows DPAPI (`CRYPTPROTECT_LOCAL_MACHINE` + `CRYPTPROTECT_UI_FORBIDDEN`), xóa bản thô khỏi dict ghi đĩa. | Trong `agent_config.json` chỉ có `"access_token_enc": "AQAAANCMnd8..."` (Base64 DPAPI), không lộ JWT plaintext. |
| `cert_pinning.py` | Mọi kết nối HTTPS (`PinnedHTTPSAdapter`) và WSS (`CommandListener`) đều ép tối thiểu **TLS 1.2+**, kiểm tra chuỗi `ca.crt` và so khớp trực tiếp **SHA-256 fingerprint** của chứng chỉ `server.crt`. | Nếu có proxy giả mạo / MITM chèn chứng chỉ khác → SHA-256 lệch → Agent ngắt kết nối ngay và ghi log `CẢNH BÁO MITM`. |
| `ipc_token.py` & `ipc_server.py` | Giao tiếp giữa Service (`Session 0`) và Tray (`Session 1`) đi qua `http://127.0.0.1:17321` kèm `X-IPC-Token` (xoay vòng mỗi lần Service chạy, kiểm tra bằng `hmac.compare_digest`). Giới hạn `Content-Length <= 65536` và drain body lỗi để tránh `TCP RST` trên Windows loopback. | Tray gọi `GET /status` lấy `quota_remaining_min`, `is_locked`; trẻ bấm xem nhật ký mở `http://127.0.0.1:17321/transparency?token=...`. |
| `tray_watchdog.py` | Thực thi nguyên tắc **NT1/F5 (không chạy lén)**: nếu Tray UI trong User Session bị kill và mất heartbeat quá `30` giây, Watchdog gọi `stop_enforcement_only()` tạm dừng toàn bộ bộ đếm/chặn. | Chạy `taskkill /F /IM OGKAgentTray.exe` và chờ `30s` → Agent ghi log `CRITICAL` và dừng áp đặt luật cho tới khi Tray bật lại. |

### 3.2 Quản lý Thời gian, Chống Gian lận & Ngoại tuyến
- **`screen_time.py` + `idle_detector.py` + `session_lock_monitor.py`:**
  - Mỗi **1 giây** kiểm tra lịch tuần `7×48` (`outside_weekly_schedule` khóa trong `≤ 5s`); mỗi **5 giây** (`TICK_INTERVAL_SEC = 5`) cộng dồn thời gian dùng.
  - Vì Service chạy ở Session 0 không nhìn thấy chuột/phím của người dùng thật, Tray ở User Session gửi telemetry mỗi giây qua `POST /tray/heartbeat` báo trạng thái khóa **`Win + L`** (`SessionLockMonitor`), thời gian rảnh (`IdleDetector`: `>= 300s` = 5 phút thì dừng trừ giờ) và app foreground.
  - Nếu app đang dùng thuộc nhóm **`study`** (và phụ huynh không đặt giới hạn riêng cho nhóm `study`), bộ đếm chỉ cộng vào nhóm `study` và **miễn trừ khỏi tổng quota ngày**.
  - Trước khi hết giờ: nhắc tại các mốc **`10`, `5`, `1`** phút; hết giờ cho **`60` giây ân hạn** để trẻ lưu bài rồi mới yêu cầu Tray gọi `LockWorkStation()`.
- **`clock_guard.py` (Chống tua đồng hồ):**
  - Lưu neo `(wall_clock, GetTickCount64_uptime)` xuống `agent_state` trong SQLite (`ogk_agent.db`).
  - Mỗi lần `check()`, nếu thời gian hệ thống lệch khỏi thời gian tính theo `uptime` quá **`120s`** (kể cả khi trẻ chỉnh giờ lúc máy đã tắt qua reboot), `ClockGuard` phát hiện ngay, giữ nguyên quota còn lại theo mốc an toàn `_safe_now()`, ghi `Event(quota_warning)` và bật cờ `clock_tamper_detected`.
- **`offline_tracker.py` + `fail_mode.py` + `event_queue.py`:**
  - Mỗi sự kiện khi mất mạng được xếp vào bảng `pending_events` kèm `idempotency_key` UUIDv4 (`EventSyncWorker` đồng bộ lô 50 event mỗi `30s`; sự kiện lỗi `4xx` vĩnh viễn bị `quarantine_events()` cách ly để không kẹt hàng đợi).
  - Mất kết nối `< 3 ngày`: áp dụng nguyên vẹn policy đã ký Ed25519 trong `policy_cache`.
  - Mất kết nối **`>= 3 ngày`**: `FailModeEvaluator` kích hoạt `Fail-Closed` có giới hạn — giảm **50%** quota (tối thiểu `30p/ngày`), giữ mở nhóm `education` và danh sách khẩn cấp NT6 (`tongdai111.vn`, `moet.gov.vn`, `chinhphu.vn`, `edu.vn`).

### 3.3 Kiểm soát Ứng dụng (`app_controller.py` & `foreground_app.py`)
- Quét tiến trình đang chạy mỗi `3` giây (`AppControllerWorker`), bỏ qua các tiến trình hệ thống Windows và chính OpenGuard (`is_protected_process`).
- So khớp luật theo thứ tự ưu tiên **`SHA-256 Hash → Đường dẫn file → Tên tiến trình .exe`**, hỗ trợ cả chế độ `Blacklist` và `Whitelist` cùng ngân sách nhóm (`group_quotas_min`).
- Dùng cache LRU `_hash_cache` (tối đa `1024` mục theo khóa `(path, st_mtime_ns, st_size)`) để không phải đọc lại cả file `.exe` từ ổ đĩa ở mỗi chu kỳ 3 giây.
- Với ứng dụng Microsoft Store/UWP (nằm trong khung `ApplicationFrameHost.exe`), `foreground_app.py` dò tiến trình con thực (`resolve_uwp_child_pid` / `match_core_window_by_title`) để nhận diện đúng tên ứng dụng.

---

## Phần 4 — Lọc Web DNS Proxy & Chống Lách Luật (`dns_proxy/` & `firewall/`)

### 4.1 Đường đi của một truy vấn DNS qua `127.0.0.1:53` (`server.py`)
Mọi gói UDP DNS đi vào `DNSProxyServer` (`127.0.0.1:53` và `[::1]:53`) đều đi qua **6 bước quyết định cố định**:
1. **Miễn chặn khẩn cấp NT6 (`safety_allowlist.py`):** Các miền như `tongdai111.vn`, `azota.vn`, `chinhphu.vn` luôn được phép phân giải **ngay cả khi máy đang bị khóa**.
2. **Tên miền DoH bootstrap (`doh_domain_hook.py`):** Chặn `dns.google`, `cloudflare-dns.com`, `dns.quad9.net`... để trình duyệt không tự rẽ qua DNS-over-HTTPS ngoài.
3. **Trạng thái khóa máy (`policy_bridge.py`):** Nếu máy đang bị khóa (hết giờ, ngoài lịch 7×48, lệnh `lock_now`), chặn toàn bộ truy vấn ngoài danh sách NT6.
4. **Ép SafeSearch (`safesearch.py`):** Với Google, YouTube, Bing, DuckDuckGo → trả gói `CNAME + A` ép chế độ an toàn (ví dụ `www.google.com` → `forcesafesearch.google.com` `216.239.38.120`), đồng thời trả **`NODATA`** cho bản ghi `AAAA`/`HTTPS` để chặn lách qua IPv6/HTTP3.
5. **Đối khớp luật (`domain_matcher.py`):**
   - `DomainMatcher` lập chỉ mục nhãn ngược (`_exact_index`, `_keyword_index`) để tra cứu nhanh $O(\text{labels})$ theo thứ tự **`allow > block > category`**.
   - Nếu bị chặn → `DomainSinkhole` (`sinkhole.py`) trả `NXDOMAIN`, đẩy popup NT4 (debounce `15s` tránh spam) và ghi event `blocked_domain` đã rút gọn về `eTLD+1` (ví dụ `sub.docs.google.com.vn` → `google.com.vn`).
6. **Chuyển tiếp Upstream (`upstream_resolver.py` + `doh_upstream.py`):**
   - Kiểm tra LRU cache trong RAM trước; nếu miss thì chuyển tiếp qua kênh **DoH RFC 8484 (`94.140.14.14:443`)** khi bật Firewall Lockdown (hoặc UDP/53 với fallback **TCP/53** khi có cờ cắt ngắn `TC=1`).

### 4.2 Lớp Firewall & Giám sát Chống Vượt Rào (`firewall/`)
| Thành phần | Chặn thủ thuật vượt rào nào? | Cơ chế thực thi |
|---|---|---|
| `netsh_config.py` + `worker.py` | Trẻ đổi DNS thủ công hoặc Agent tắt đột ngột làm hỏng mạng | Lưu bản sao lưu DNS gốc 1 lần vào `local_store` trước khi trỏ DNS về `127.0.0.1`/`::1`; tự khôi phục DNS gốc nếu trước đó crash; tự flush cache Windows khi luật thay đổi. |
| `rule_manager.py` + `dns_lockdown.py` | Gọi thẳng DNS ngoài (như `nslookup google.com 8.8.8.8`) | Tạo các rule `OpenGuardKids_*` chặn UDP/TCP cổng `53` chiều đi (hỗ trợ rollback nếu lỗi giữa chừng) và ghi Registry tắt Secure DNS của Chrome/Edge (`DnsOverHttpsMode='off'`). |
| `doh_dot_block.py` | Dùng DNS-over-TLS (`853`) hoặc kết nối IP máy chủ DoH công cộng (`443`) | Chặn kết nối đi tới `TCP/853` và danh sách IP DoH công cộng trên Windows Firewall. |
| `hosts_guard.py` | Sửa file `C:\Windows\System32\drivers\etc\hosts` để trỏ lén IP | Theo dõi SHA-256 gốc của file `hosts` và quét các dòng ánh xạ tĩnh ngoài `localhost`. |
| `vpn_proxy_detect.py` | Bật VPN (`Wintun`, `openvpn.exe`...) hoặc proxy cục bộ để thoát bộ lọc | Quét adapter VPN qua `netsh` và tiến trình proxy qua `tasklist`; đọc thêm các dòng `DROP` cổng DNS/DoT/DoH trong `pfirewall.log`. |

---

## Phần 5 — Windows Service, Tray UI & Frontend Web

### 5.1 Vòng đời Service & Tự gỡ (`windows_service.py`, `install_service.py`, `agent_runtime.py`)
- **`install_service.py`:** Đăng ký service `OGKAgent` chạy dưới tài khoản `LocalSystem`, cấu hình SCM Recovery tự khởi động lại sau `10s` khi bị kill bất thường (`MAX_AUTO_RESTARTS = 3`).
- **`windows_service.py`:** Nếu người dùng tắt service từ Service Manager (`SvcStop`) hoặc kill liên tiếp vượt quá 3 lần, Agent gọi ngay `POST /policy/disconnect/{device_id}` với lý do `service_manager_stop` hoặc `max_restarts_exceeded` để Web hiện banner cảnh báo tức thì.
- **`agent_runtime.py`:** Khi nhận phản hồi `401` kèm header `X-Device-Revoked: 1` (do phụ huynh bấm *Xóa máy* trên Web), `handle_device_removed()` mở khóa màn hình nếu đang khóa, dừng mọi worker, xóa dữ liệu cục bộ và gọi `trigger_self_uninstall()` gỡ sạch Service + Tray.

### 5.2 Giao diện Trẻ em (`tray_app.py`, `popup_ui.py`, `kid_text.py`)
- **`tray_app.py`:** Khởi tạo menu `pystray` chỉ gồm các chức năng minh bạch cho trẻ (*Xem hôm nay còn bao nhiêu phút*, *Hôm nay em đã dùng gì?*, *Xin thêm 15 phút*, *Báo chặn nhầm*, *Kiểm tra mạng*) và **tuyệt đối không có nút Quit/Exit**. Chấm trạng thái icon tự đổi màu theo `/status` và gọi `LockWorkStation()` trực tiếp trong User Session khi nhận `should_lock=True`.
- **`popup_ui.py` & `kid_text.py`:** Chuyển mọi sự kiện kỹ thuật thành câu tiếng Việt gần gũi kèm emoji (ví dụ `code.exe` → 💻, `chrome.exe` → 🌐) trên thẻ Toast góc màn hình, Mini Dashboard làm mới 5s và trang web `/transparency` có phân trang độc lập.

### 5.3 Frontend React (`openguard-web/`)
- **`vite.config.js`:** Khi chạy dev ở cổng `:5173`, tự động chuyển tiếp API/WebSocket tới Server HTTPS `:8443` và bỏ thuộc tính `; Secure` trong cookie `Set-Cookie` để trình duyệt trên Hyper-V VM truy cập `http://<HOST_VETH_IP>:5173` vẫn giữ được phiên đăng nhập.
- **`src/api/client.js`:** Gom toàn bộ API call vào đối tượng `api`, tự đọc `csrf_token` trong `sessionStorage` để gắn `X-CSRF-Token` cho các thao tác ghi (`POST`/`DELETE`) và luôn gửi cookie qua `credentials: "include"`.
- **`App.jsx` & các trang (`pages/*`):** Phân luồng chặt chẽ 3 vai trò (`admin` → `AdminPage`; `parent` → `OverviewPage`, `PolicyEditorPage`, `ReportsPage`, `RequestsPage`, `RewardsPage`, `AuditPage`; `child-view` → chỉ xem ngày hôm nay, nhiệm vụ thưởng giờ và Audit Log của chính mình), kèm vòng lặp poll `/devices/alerts` mỗi 5 giây.

---

> **Xem nhanh danh mục tệp & bảng tra cứu 1 dòng:** [00 — Cấu trúc Thư mục](../00_cau_truc_thu_muc.md)
