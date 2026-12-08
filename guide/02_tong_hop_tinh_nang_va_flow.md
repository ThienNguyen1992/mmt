# 02 — Tổng hợp Tính năng & Code Flow Chi tiết

Tài liệu mô tả toàn bộ các nhóm tính năng chính của **OpenGuard Kids** và **luồng xử lý xuyên source code (End-to-End Flow)** từ giao diện/endpoint đến tầng lưu trữ và thực thi.

---

## 1. Tính năng Đăng nhập, Session 12h, RBAC & Chống Brute-Force

- **Chức năng:** Đăng ký phụ huynh (Argon2id), đăng nhập Dashboard/API cấp cookie `ogk_session` (`HttpOnly`, `SameSite=Lax`), khóa tài khoản 15 phút sau 5 lần sai mật khẩu, rate limit theo IP, CSRF double-submit token cho mọi thao tác ghi, và chế độ `child-view` chỉ đọc.
- **Flow chi tiết qua source code (Login):**
  1. Người dùng mở React UI `http://localhost:5173` (`openguard-web/src/App.jsx` gọi `api.me()` → `GET /auth/me` chưa có cookie nên hiện `openguard-web/src/pages/LoginPage.jsx`). *(Hoặc dùng Jinja2 SSR fallback tại `GET /dashboard/login` trong `openguard-server/app/routers/dashboard.py`.)*
  2. Form gửi `api.login(email, password)` (`openguard-web/src/api/client.js`) → Vite proxy (`openguard-web/vite.config.js`) chuyển tiếp `POST /auth/login` sang `https://localhost:8443` (`openguard-server/app/routers/auth.py`).
  3. `auth.py` áp `@limiter.limit(...)` (`openguard-server/app/core/rate_limit.py`), kiểm tra schema `LoginRequest` (`openguard-server/app/schemas/auth.py`).
  4. Truy vấn bảng `Parent` (`openguard-server/app/models/parent.py`) qua `get_db()` (`openguard-server/app/database.py`), kiểm tra `locked_until` (`_register_failed_attempt`), xác thực mật khẩu Argon2id bằng `verify_password()` (`openguard-server/app/core/security.py`).
  5. Sinh token ngẫu nhiên `generate_session_token()`, lưu vào bảng `Session` (`openguard-server/app/models/misc.py`), set cookie `ogk_session` và trả về `csrf_token` (`openguard-server/app/core/csrf.py`) để `client.js` lưu vào `sessionStorage` và tự gắn vào header `X-CSRF-Token` cho mọi request ghi.
  6. Sau khi đăng nhập, `App.jsx` gọi `GET /auth/me` và `OverviewPage.jsx` gọi `GET /children/overview` (`app/routers/dashboard.py`) để hiển thị trẻ & thiết bị; các route bảo vệ dùng `get_current_parent()` / `get_current_session()` (`app/core/deps.py`).

---

## 2. Tính năng Ghép đôi Thiết bị (Enrollment) & Đồng bộ Policy Ký Ed25519

- **Chức năng:** Phụ huynh xác nhận đồng ý (Nghị định 13/2023) để tạo mã ghép đôi 8 ký tự; Agent dùng mã này enroll để nhận `device_id`, `device_secret`, JWT `access_token` / `refresh_token`, và `policy_public_key_pem` (Ed25519). Mọi Policy tải về đều được xác minh chữ ký số chống sửa đổi cục bộ.
- **Flow chi tiết qua source code:**
  1. Trên `OverviewPage.jsx`, phụ huynh tick đồng ý Nghị định 13/2023 và tạo mã ghép đôi → `POST /enroll/create-code` (`openguard-server/app/routers/enroll.py`) lưu vào `EnrollmentCode` (`openguard-server/app/models/enrollment.py`).
  2. Khi chỉnh luật trên `PolicyEditorPage.jsx`, React tải policy hiện tại qua `GET /devices/{device_id}/policy` (`app/routers/dashboard.py`) và lưu thay đổi qua `POST /policy/{device_id}` (`app/routers/policy.py`), đồng thời ghi `AuditLog`.
  3. Agent gửi `POST /enroll/device` kèm mã 8 ký tự & hardware fingerprint (`get_device_fingerprint()` trong `openguard-agent/agent/core/sync_client.py`).
  4. Server tạo bản ghi `Device` (`openguard-server/app/models/device.py`), hash `device_secret` (`app/core/crypto.py`), ký Policy bằng khóa bí mật Ed25519 (`sign_policy()` trong `app/core/security.py` & `app/services/policy_service.py`).
  5. Agent nhận response, lưu token an toàn qua DPAPI (`openguard-agent/agent/core/secure_storage.py`) + config (`agent/core/config.py`) qua TLS 1.2+ SHA-256 Pinning (`agent/core/cert_pinning.py`).
  6. Khi `HeartbeatWorker` / `PolicyEnforcer` (`agent/core/policy_enforcer.py`) kéo `GET /policy/{device_id}` (`app/routers/policy.py`), Agent kiểm tra chữ ký Ed25519 + chống hạ phiên bản (*anti-rollback `version`*) trước khi lưu vào SQLite `ogk_agent.db` (`agent/core/local_store.py`).

---

## 3. Tính năng Quản lý Thời gian (Quota, Lịch 7×48, Grace 60s, ClockGuard & Fail-Closed)

- **Chức năng:** Theo dõi thời lượng sử dụng hàng ngày, tạm dừng khi trẻ Idle (`> 180s`) hoặc khóa màn hình (`Win+L`), cảnh báo minh bạch 10 / 5 / 1 phút, ân hạn 60 giây trước khi `LockWorkStation()`, chống tua đồng hồ Windows (`ClockGuard` dựa trên `GetTickCount64()`), và cơ chế `Fail-Closed` khi mất mạng quá hạn grace.
- **Flow chi tiết qua source code:**
  1. `AgentRuntime` (`openguard-agent/agent/service/agent_runtime.py`) điều phối vòng lặp:
     - Đọc trạng thái Idle/Session từ Tray qua IPC (`agent/core/idle_detector.py`, `agent/core/session_lock_monitor.py`).
     - Lấy giờ an toàn từ `ClockGuard` (`agent/core/clock_guard.py`) — nếu lệch > 120s so với `GetTickCount64()`, từ chối cập nhật và đẩy event `clock_tamper_detected`.
     - Kiểm tra lịch tuần `7×48` (`openguard-shared/shared/schedule_utils.py`) và quota ngày trong `ScreenTimeCounter` (`agent/core/screen_time.py`).
     - Theo dõi offline qua `OfflineTracker` (`agent/core/offline_tracker.py`) + `FailModeEvaluator` (`agent/core/fail_mode.py`).
  2. Khi hết giờ: đẩy cảnh báo qua `agent/core/notifier.py` → Tray đọc `/notifications` hiện popup **Ân hạn 60 giây** → hết 60s gọi khóa màn hình phiên người dùng.
  3. Telemetry được xếp hàng vào SQLite WAL (`agent/core/event_queue.py`) và `EventSyncWorker` (`agent/core/sync_client.py`) đẩy theo batch lên `POST /events/batch` (`openguard-server/app/routers/events.py`) với retry `compute_backoff_with_jitter()` (`openguard-shared/shared/backoff.py`).

---

## 4. Tính năng Kiểm soát Ứng dụng theo SHA-256 & Cửa sổ Minh bạch (AppController)

- **Chức năng:** Chặn/giới hạn app theo thứ tự ưu tiên `hash (SHA-256) > path > name` nhằm chống đổi tên file `.exe` (vd đổi `notepad.exe` thành `game.exe`).
- **Flow chi tiết qua source code:**
  1. `foreground_app.py` / `app_controller.py` (`openguard-agent/agent/core/app_controller.py`) quét tiến trình đang chạy, tính SHA-256 file thực thi.
  2. Đối chiếu với `app_rules` trong `PolicyEnforcer`.
  3. Nếu vi phạm: kết thúc tiến trình và gọi `notifier.py` đẩy thông báo **NT4** (*tên app + lý do + "Luật do Phụ huynh cài đặt"*).

---

## 5. Tính năng DNS Proxy `127.0.0.1:53`, SafeSearch, Emergency Allowlist & Firewall Anti-Bypass

- **Chức năng:** Lọc tên miền tại endpoint bằng UDP DNS Proxy tự viết theo RFC 1035; ép Google/YouTube/Bing/DuckDuckGo SafeSearch (`CNAME` + `AAAA/HTTPS NODATA`); luôn mở khóa cho trang khẩn cấp NT6 (`tongdai111.vn`, `moet.gov.vn`); chặn outbound port `53`, DoT `853`, 5 DoH endpoints, giám sát file `hosts` và VPN/Proxy.
- **Flow chi tiết qua source code:**
  1. `DNSProxyWorker` (`openguard-agent/agent/core/dns_proxy/worker.py`) cấu hình NIC trỏ DNS về `127.0.0.1` (`agent/core/dns_proxy/netsh_config.py`, lưu backup chống crash).
  2. Gói UDP đến `127.0.0.1:53` đi vào `DNSProxyServer.resolve()` (`agent/core/dns_proxy/server.py`) → parse wire bytes bằng `dns_packet.py`.
  3. Thứ tự kiểm tra: **NT6 Emergency** (`is_emergency_domain` trong `agent/core/fail_mode.py`) → **DoH Domain Hook** (`agent/core/firewall/doh_domain_hook.py`) → **Device Locked** (`sinkhole.py` trả `NXDOMAIN`) → **SafeSearch** (`safesearch.py`) → **DomainMatcher** (`domain_matcher.py` + `blocklist_loader.py`) → **LRU Cache / Upstream** (`upstream_resolver.py`).
  4. Khi `DNSLockdown` (`agent/core/firewall/dns_lockdown.py`) bật rule `OpenGuardKids_*` qua `FirewallRuleManager` (`agent/core/firewall/rule_manager.py`) chặn outbound `UDP/TCP 53`, `UpstreamResolver` chuyển sang `DoHUpstreamClient` (`agent/core/dns_proxy/doh_upstream.py`) gửi RFC 8484 qua TLS 1.2+ (`TCP/443` tới `94.140.14.14`).
  5. Song song, `DoHDoTBlocker` (`agent/core/firewall/doh_dot_block.py`), `HostsGuard` (`agent/core/firewall/hosts_guard.py`) và `VpnProxyMonitor` (`agent/core/firewall/vpn_proxy_detect.py`) phát hiện mọi hành vi né luật.

---

## 6. Tính năng Lệnh khẩn WebSocket `< 5s`, Xin thêm giờ (NT3) & IPC Session 0 ↔ Tray UI

- **Chức năng:** Phụ huynh bấm **Khóa ngay** / **Mở khóa** / **Duyệt xin thêm giờ** trên Web → lệnh đẩy tức thì qua WebSocket xuống Agent (`< 5s`); Tray UI giao tiếp an toàn với Service qua HTTP Loopback `127.0.0.1:17321` kèm token `X-IPC-Token`.
- **Flow chi tiết qua source code:**
  1. Phụ huynh bấm **Khóa ngay / Mở khóa / +15 phút** trên `OverviewPage.jsx` (`POST /commands/send/{device_id}`) hoặc duyệt `ChildRequest` trên `RequestsPage.jsx` (`GET /requests/api` → `POST /requests/{request_id}/respond` trong `openguard-server/app/routers/requests.py`).
  2. Server đẩy JSON command qua `ConnectionManager` (`openguard-server/app/core/ws_manager.py`) trên kênh `/commands/ws/{device_id}`.
  3. `CommandListener` (`openguard-agent/agent/core/command_listener.py`) nhận frame WebSocket, gọi callback `on_lock_now` / `on_unlock` / `on_add_minutes` (nếu close code `4401` sẽ tự refresh JWT).
  4. Tray UI (`openguard-agent/agent/tray/tray_app.py`) dùng `IPCClient` (`agent/tray/ipc_client.py`) gọi `GET /status`, `GET /notifications`, `GET /diagnostics` (`agent/core/network_diag.py`), `GET /transparency` tới `IPCServer` (`agent/core/ipc_server.py`) trên `127.0.0.1:17321` xác thực bằng `X-IPC-Token` (`agent/core/ipc_token.py`).

---

## 7. Tính năng Báo cáo, Audit Log & Xóa toàn bộ dữ liệu (F3 Privacy)

- **Chức năng:** Thống kê theo ngày/7 ngày, chống XSS bằng `textContent`, ghi `AuditLog` mọi thay đổi luật, và nút **"Xóa toàn bộ dữ liệu của con tôi"** xóa sạch dữ liệu trên cả Server và Agent (`wipe_local_cache`).
- **Flow chi tiết qua source code:**
  1. React `ReportsPage.jsx` gọi `GET /reports/{child_id}/daily`, `/weekly`, `/top-apps`, `/top-domains`, `/blocked` (`openguard-server/app/routers/reports.py` → `app/services/report_service.py`); `AuditPage.jsx` gọi `GET /audit` (`app/routers/audit.py`).
  2. Phụ huynh bấm xóa dữ liệu trên `ReportsPage.jsx` → `POST /privacy/{child_id}/delete-all` (`openguard-server/app/routers/privacy.py`) xóa `Event`, `ChildRequest`, ghi `AuditLog`, đồng thời gửi lệnh `wipe_local_cache` qua WebSocket xuống Agent để dọn `ogk_agent.db`.
