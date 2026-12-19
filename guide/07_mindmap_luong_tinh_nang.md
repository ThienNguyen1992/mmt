# 07 — Mindmap & Call-Flow Toàn Bộ Tính Năng

> **Điều hướng nhanh:** [00 Cấu trúc](./00_cau_truc_thu_muc.md) · [01 Khởi chạy](./01_huong_dan_chay_du_an.md) · [02 Tính năng & Flow](./02_tong_hop_tinh_nang_va_flow.md) · [03 Kiểm thử](./03_huong_dan_test_tinh_nang.md) · [04 Chứng chỉ TLS & Ed25519](./04_cert.md) · [05 Test Alert](./05_test_alert.md) · [06 Phân chia API](./06_phan_chia_api_web_va_agent.md) · **07 Mindmap & Sequence** · [08 Đối chiếu đề bài](./08_mo_ta_do_an_va_doi_chieu.md) · [09 Quay clip Demo](./09_huong_dan_quay_clip_demo.md) · [Chi tiết từng module](./cau_truc_thu_muc/giai_thich_chi_tiet_tung_module.md)

Tài liệu sắp xếp toàn bộ tính năng theo **trình tự vận hành thực tế** từ Admin → Phụ huynh → Máy trẻ (Agent + Tray), tách nhỏ từng luồng để dễ theo dõi **UI → Router/IPC → Hàm xử lý**.

---

## 🌐 Tổng Quan 4 Giai Đoạn

```mermaid
flowchart LR
    A["1️⃣ Admin<br/>Tạo Phụ huynh & Trẻ"] --> B["2️⃣ Parent Setup<br/>Ghép đôi & Xóa máy"]
    B --> C["3️⃣ Parent Giám sát<br/>Luật, Lệnh, Báo cáo, Duyệt"]
    C --> D["4️⃣ Agent & Tray<br/>Chạy nền & Giao diện trẻ"]
```

---

## 1️⃣ Giai Đoạn 1: Quản Trị Viên (Admin)

> Luồng: Mở [`AdminPage.jsx`](../openguard-web/src/pages/AdminPage.jsx) / [`LoginPage.jsx`](../openguard-web/src/pages/LoginPage.jsx) → gọi [`admin.py`](../openguard-server/app/routers/admin.py) hoặc [`auth.py`](../openguard-server/app/routers/auth.py).

- **1.1 Admin & Parent Login (+ TOTP 2FA)**
  - `LoginPage.jsx` → `POST /auth/login` → [`auth.py`](../openguard-server/app/routers/auth.py): `login()`
    - `as_utc_optional()` (từ [`helpers.py`](../openguard-server/app/core/helpers.py)) / kiểm tra `locked_until` — chặn tài khoản đang bị khóa tạm (`423`)
    - `verify_password()` — đối chiếu mật khẩu Argon2id
    - `_register_failed_attempt()` — tăng đếm sai (sai `5` lần khóa `15` phút)
    - Nếu bật 2FA (`totp_enabled`): trả `requires_totp=True` + `challenge_token` → `POST /auth/login/totp` (`verify_totp_login()` → `_verify_totp_or_backup()`)
    - `_issue_session()` — cấp `session_token` + `csrf_token` và gắn cookie `ogk_session`
- **1.2 Xem danh sách Phụ huynh & Hồ sơ Trẻ**
  - `AdminPage.jsx` → `GET /admin/parents` → [`admin.py`](../openguard-server/app/routers/admin.py): `admin_list_parents()`
    - `Depends(get_current_admin)` → phân trang 10 item/trang + truy vấn gộp `Child.parent_id.in_(...)` & đếm thiết bị từng bé (tránh N+1 query)
- **1.3 Tạo tài khoản Phụ huynh**
  - `AdminPage.jsx` → `POST /admin/parents` → [`admin.py`](../openguard-server/app/routers/admin.py): `admin_create_parent()`
    - Kiểm tra email trùng (`409`) → `hash_password()` → ghi `AuditLog(admin_create_parent)`
- **1.4 Mở khóa Phụ huynh (khi bị khóa do nhập sai mật khẩu)**
  - `AdminPage.jsx` → `POST /admin/parents/{id}/unlock` → [`admin.py`](../openguard-server/app/routers/admin.py): `admin_unlock_parent()`
    - Reset `failed_login_count = 0`, `locked_until = None` → ghi `AuditLog(admin_unlock_parent)`
- **1.5 Tạo Hồ sơ Trẻ**
  - `AdminPage.jsx` → `POST /admin/children` → [`admin.py`](../openguard-server/app/routers/admin.py): `admin_create_child()`
    - Kiểm tra trùng tên bé → chuẩn hóa `age_group` (`6-11` / `12-15`) → ghi `AuditLog(admin_create_child)`

---

## 2️⃣ Giai Đoạn 2: Phụ Huynh Setup, Ghép Đôi & Xóa Máy

### 🔄 Sơ đồ tuần tự: Ghép đôi & Xóa máy

```mermaid
sequenceDiagram
    actor Parent as 👨‍👩‍👧 Web (OverviewPage)
    participant Server as ⚙️ Server (enroll.py)
    participant Agent as 💻 Agent (sync_client / runtime)

    Note over Parent,Server: 1. Tạo mã & Tải bộ cài
    Parent->>Server: POST /enroll/create-code -> create_enrollment_code()
    Server-->>Parent: Trả mã 8 ký tự (còn hạn thì trả lại mã cũ)
    Parent->>Server: GET /enroll/agent-bundle -> download_agent_bundle()
    Server-->>Parent: OpenGuardKids-Agent-Setup.zip

    Note over Agent,Server: 2. Cài đặt & Ghép đôi trên máy trẻ
    Agent->>Server: POST /enroll/device -> enroll_device()
    Server-->>Agent: device_id + access_token (JWT) + refresh_token + policy_public_key_pem

    Note over Parent,Agent: 3. Khi Phụ huynh Xóa máy
    Parent->>Server: POST /enroll/revoke/{id} -> revoke_device()
    Server-->>Parent: device.is_active=False, RefreshToken.revoked=True
    Agent->>Server: POST /policy/heartbeat/{id} (HeartbeatWorker.tick_once)
    Server-->>Agent: 401 + Header X-Device-Revoked: 1
    Agent->>Agent: handle_device_removed() -> mở khóa, dừng, xóa data, trigger_self_uninstall()
```

### 📌 Chi tiết từng hàm đi qua
- **2.1 Parent Login / 2FA Setup / Kiểm tra phiên / Logout**
  - `POST /auth/login` & `POST /auth/login/totp` ([`auth.py`](../openguard-server/app/routers/auth.py): `login()`, `verify_totp_login()` → `_issue_session()`)
  - [`TotpCard.jsx`](../openguard-web/src/components/TotpCard.jsx) → `GET /auth/totp/status`, `POST /auth/totp/setup`, `POST /auth/totp/enable`, `POST /auth/totp/disable`
  - `GET /auth/me` ([`dashboard.py`](../openguard-server/app/routers/dashboard.py): `api_me()`) → `get_current_viewer()`
  - `POST /auth/logout` ([`auth.py`](../openguard-server/app/routers/auth.py): `logout()`) → `revoked = True`
- **2.2 Tổng quan & Chế độ Trẻ em (Child View — xem thử & đăng nhập thật)**
  - [`OverviewPage.jsx`](../openguard-web/src/pages/OverviewPage.jsx) → `GET /children/overview` ([`dashboard.py`](../openguard-server/app/routers/dashboard.py): `api_overview()`)
    - Truy vấn gộp thiết bị active (`Device.child_id.in_(...)`, `Device.is_active == True`) → `_is_device_online(last_seen_at)` → `_fetch_unread_alerts()`
  - **Xem thử nhanh:** nút **Xem như Trẻ** trên `OverviewPage.jsx` bật chế độ xem thử ở `App.jsx`.
  - **Phiên `child-view` thật:** nút **Mã Trẻ em** (`POST /auth/child-view-code`) → trẻ nhập mã 8 ký tự trên `LoginPage.jsx` (`POST /auth/child-login` → `child_login()`) nhận cookie `role="child-view"` gắn `child_id` (chống IDOR tại `reports.py`, `audit_service.py`, `rewards.py`).
- **2.3 Ghép đôi máy trẻ (`--enroll`)**
  - `setup.bat` → [`main.py`](../openguard-agent/agent/main.py): `run_enroll_mode()` → [`sync_client.py`](../openguard-agent/agent/core/sync_client.py): `enroll()` → `POST /enroll/device` ([`enroll.py`](../openguard-server/app/routers/enroll.py): `enroll_device()`)
- **2.4 Xóa máy & Tự gỡ cài đặt**
  - `OverviewPage.jsx`: `handleDeleteDevice()` → `POST /enroll/revoke/{id}` ([`enroll.py`](../openguard-server/app/routers/enroll.py): `revoke_device()`)
  - Agent: [`sync_client.py`](../openguard-agent/agent/core/sync_client.py): `HeartbeatWorker.tick_once()` → [`agent_runtime.py`](../openguard-agent/agent/service/agent_runtime.py): `handle_device_removed()` → [`install_service.py`](../openguard-agent/agent/service/install_service.py): `trigger_self_uninstall()`

---

## 3️⃣ Giai Đoạn 3: Phụ Huynh Quản Lý, Điều Khiển & Báo Cáo

| Tính năng | Giao diện | Router / Endpoint | Hàm xử lý cốt lõi |
| :--- | :--- | :--- | :--- |
| **Xem Luật hiện tại** | `PolicyEditorPage.jsx` | `GET /devices/{id}/policy` ([`dashboard.py`](../openguard-server/app/routers/dashboard.py)) | `api_get_device_policy()` → `get_latest_policy()` |
| **Cập nhật Luật, Nhóm & SHA-256** | `PolicyEditorPage.jsx` | `POST /policy/{id}` ([`policy.py`](../openguard-server/app/routers/policy.py)) | `update_policy()` → `sign_policy()` (Ed25519); Agent tự kéo ở nhịp heartbeat 20s |
| **Lịch sử đổi Policy** | `PolicyEditorPage.jsx` | `GET /policy/{id}/history` ([`policy.py`](../openguard-server/app/routers/policy.py)) | `get_policy_history()` → phân trang lịch sử thay đổi |
| **Khóa / Mở / +15 phút** | `OverviewPage.jsx` | `POST /commands/send/{id}` ([`commands.py`](../openguard-server/app/routers/commands.py)) | `send_emergency_command()` → `manager.enqueue_or_send_command()` (WS hoặc pending queue có khóa `_queue_lock`) |
| **Báo cáo sử dụng** | `ReportsPage.jsx` | `GET /reports/{child_id}/*` ([`reports.py`](../openguard-server/app/routers/reports.py)) | `authorize_child_report_access()` → [`report_service.py`](../openguard-server/app/services/report_service.py) (`get_daily_report()` tổng hợp 1 truy vấn) |
| **Duyệt / Từ chối yêu cầu** | `RequestsPage.jsx` | `GET /requests/api`, `POST /requests/{id}/respond` ([`requests.py`](../openguard-server/app/routers/requests.py)) | `list_requests_json()` (`is_extra_time_expired`), `respond_child_request()` (`add_minutes` / `sign_policy()`) |
| **Nhiệm vụ thưởng giờ** | `RewardsPage.jsx` | `GET/POST /rewards`, `POST /rewards/{id}/submit\|review` ([`rewards.py`](../openguard-server/app/routers/rewards.py)) | `create_reward_task()`, `submit_reward_task()`, `review_reward_task()` (tự đẩy `add_minutes`) |
| **Cảnh báo thiết bị** | `App.jsx` | `GET /devices/alerts`, `POST /devices/alerts/{id}/ack` ([`dashboard.py`](../openguard-server/app/routers/dashboard.py)) | `api_list_device_alerts()`, `api_ack_device_alert()` |
| **Nhật ký Audit** | `AuditPage.jsx` | `GET /audit` ([`audit.py`](../openguard-server/app/routers/audit.py)) | `get_audit_logs()` (chỉ đọc, hiển thị `old_value` + `new_value`, lọc `child-view`) |
| **Xóa data & Xuất JSON** | `ReportsPage.jsx` | `POST /privacy/{id}/delete-all`, `GET /dashboard/transparency/{id}/export.json` ([`privacy.py`](../openguard-server/app/routers/privacy.py)) | `delete_all_child_data()` (+ gửi `wipe_local_cache`), `export_transparency_json()` (`get_transparency_report()`) |

---

## 4️⃣ Giai Đoạn 4: Agent & Tray UI Trên Máy Trẻ

### ⚙️ 4.1 Luồng chạy nền trong Windows Service (`OGKAgent`)

```mermaid
flowchart TD
    SVC["windows_service.py: OGKAgentService.SvcDoRun()"] --> RT["agent_runtime.py: AgentRuntime.start()"]
    RT --> HB["sync_client.py: HeartbeatWorker.tick_once()<br/>Điểm danh 20s/lần (TLS keep-alive) + tải policy + lệnh chờ"]
    RT --> EV["sync_client.py: EventSyncWorker<br/>Đẩy lô 50 event mỗi 30s lên /events/batch"]
    RT --> WS["command_listener.py: CommandListener.connect_once()<br/>Giữ WebSocket /commands/ws/{id} nhận lệnh tức thì"]
    RT --> ST["screen_time.py: ScreenTimeCounter._tick()<br/>Đếm giờ ngày/nhóm (study miễn quota), check 7x48 & ClockGuard"]
    RT --> DNS["dns_proxy/server.py + domain_matcher.py + firewall/rule_manager.py<br/>Lọc tên miền O(labels), SafeSearch, khóa DoH/DoT"]
```

### 🔄 4.2 Sơ đồ tuần tự: Trẻ xin thêm 15p / Báo chặn nhầm → Ba mẹ duyệt

```mermaid
sequenceDiagram
    actor Kid as 🧒 Trẻ (Tray UI)
    participant IPC as 🔌 IPC Server (127.0.0.1:17321)
    participant Worker as 📤 EventSyncWorker
    participant Server as ⚙️ Server (events / requests)
    actor Parent as 👨‍👩‍👧 Web (RequestsPage)

    Kid->>IPC: Bấm "Xin thêm 15p" hoặc "Báo chặn nhầm" (tray_app.py)
    IPC->>IPC: Ghi Event(unlock_request) vào SQLite (ipc_server.py: do_POST)
    Worker->>Server: POST /events/batch -> ingest_event_batch()
    Server->>Server: Tạo ChildRequest (extra_time hoặc wrong_block)
    Parent->>Server: POST /requests/{id}/respond -> respond_child_request()
    Server-->>IPC: Đẩy add_minutes (WS/Heartbeat) hoặc cập nhật Policy mới
```

### 🖥️ 4.3 Chi tiết từng tính năng trên Tray UI (`OGKAgentTray`)

- **Xem hôm nay còn bao nhiêu phút**
  - [`tray_app.py`](../openguard-agent/agent/tray/tray_app.py): `action_show_status()` → [`ipc_client.py`](../openguard-agent/agent/tray/ipc_client.py): `get_status()` + `get_today_usage()` → [`ipc_server.py`](../openguard-agent/agent/core/ipc_server.py): `do_GET()` → [`agent_runtime.py`](../openguard-agent/agent/service/agent_runtime.py): `get_status_snapshot()` → [`popup_ui.py`](../openguard-agent/agent/tray/popup_ui.py): `show_kid_dashboard_window()`
- **Xem trang Minh bạch (`/transparency`)**
  - [`tray_app.py`](../openguard-agent/agent/tray/tray_app.py): `action_open_transparency()` → mở trình duyệt `http://127.0.0.1:17321/transparency?token=...` → [`ipc_server.py`](../openguard-agent/agent/core/ipc_server.py): `_serve_transparency_html()` (`_query_today_usage`, `_query_today_sites`, `_query_today_blocked`, `_query_policy_history`) → [`kid_text.py`](../openguard-agent/agent/tray/kid_text.py): `render_today_page()`
- **Xin thêm 15 phút**
  - [`tray_app.py`](../openguard-agent/agent/tray/tray_app.py): `action_request_extra_time()` → [`ipc_client.py`](../openguard-agent/agent/tray/ipc_client.py): `request_extra_time(15)` → [`ipc_server.py`](../openguard-agent/agent/core/ipc_server.py): `do_POST(/request-extra-time)` → `EventSyncWorker` → `POST /events/batch` → `ChildRequest(extra_time)`
- **Báo chặn nhầm**
  - [`tray_app.py`](../openguard-agent/agent/tray/tray_app.py): `action_report_wrong_block()` → [`popup_ui.py`](../openguard-agent/agent/tray/popup_ui.py): `show_wrong_block_dialog()` → [`ipc_client.py`](../openguard-agent/agent/tray/ipc_client.py): `report_wrong_block()` → [`ipc_server.py`](../openguard-agent/agent/core/ipc_server.py): `do_POST(/report-wrong-block)` → `EventSyncWorker` → `POST /events/batch` → `ChildRequest(wrong_block)`

---

## 📂 Danh Sách File Source Agent Để Tracking Nhanh

| Nhóm | File Source Agent | Vai trò chính |
| :--- | :--- | :--- |
| **Entry & Service** | [`openguard-agent/agent/main.py`](../openguard-agent/agent/main.py) | Điểm vào CLI (`--enroll`, `--install`, `--uninstall`, `--runtime`, `--tray`) |
| | [`openguard-agent/agent/service/windows_service.py`](../openguard-agent/agent/service/windows_service.py) | Vòng đời Windows Service `OGKAgent` (`SvcDoRun`, `SvcStop`) |
| | [`openguard-agent/agent/service/agent_runtime.py`](../openguard-agent/agent/service/agent_runtime.py) | Điều phối toàn bộ worker mạng, thực thi, khóa máy & tự gỡ khi bị xóa |
| | [`openguard-agent/agent/service/install_service.py`](../openguard-agent/agent/service/install_service.py) | Cài đặt/gỡ `OGKAgent` Service và `trigger_self_uninstall()` |
| **Mạng & Bảo mật** | [`openguard-agent/agent/core/sync_client.py`](../openguard-agent/agent/core/sync_client.py) | `enroll`, `refresh_access_token`, `HeartbeatWorker` (20s), `EventSyncWorker` (30s) |
| | [`openguard-agent/agent/core/command_listener.py`](../openguard-agent/agent/core/command_listener.py) | Kết nối WebSocket `wss://.../commands/ws/{device_id}` nhận lệnh real-time |
| | [`openguard-agent/agent/core/policy_enforcer.py`](../openguard-agent/agent/core/policy_enforcer.py) | Xác thực chữ ký Ed25519 và lưu đệm `policy_cache` SQLite |
| | [`openguard-agent/agent/core/cert_pinning.py`](../openguard-agent/agent/core/cert_pinning.py) | Ép TLS 1.2+ và kiểm tra SHA-256 Certificate Pinning |
| **Thực thi & Chặn** | [`openguard-agent/agent/core/screen_time.py`](../openguard-agent/agent/core/screen_time.py) | Đếm giờ dùng máy mỗi ngày, reset 00:00, kiểm tra `weekly_schedule` |
| | [`openguard-agent/agent/core/app_controller.py`](../openguard-agent/agent/core/app_controller.py) | Quét tiến trình, đối chiếu `hash > path > name`, chặn & đóng app vi phạm |
| | [`openguard-agent/agent/core/dns_proxy/server.py`](../openguard-agent/agent/core/dns_proxy/server.py) | DNS Proxy `127.0.0.1:53` lọc domain (`DomainMatcher`), SafeSearch, sinkhole |
| | [`openguard-agent/agent/core/dns_proxy/worker.py`](../openguard-agent/agent/core/dns_proxy/worker.py) | Khởi động/dừng DNS Proxy server & cập nhật `netsh` |
| | [`openguard-agent/agent/core/firewall/rule_manager.py`](../openguard-agent/agent/core/firewall/rule_manager.py) | Quản lý rule Firewall, chặn DoH/DoT, khóa DNS & chống lách `hosts` |
| **IPC & Tray UI** | [`openguard-agent/agent/core/ipc_server.py`](../openguard-agent/agent/core/ipc_server.py) | HTTP IPC nội bộ (`127.0.0.1:17321`) phục vụ Tray & `/transparency` |
| | [`openguard-agent/agent/tray/tray_app.py`](../openguard-agent/agent/tray/tray_app.py) | Menu khay hệ thống (`action_show_status`, `action_open_transparency`, xin 15p, báo chặn nhầm) |
| | [`openguard-agent/agent/tray/ipc_client.py`](../openguard-agent/agent/tray/ipc_client.py) | Client gọi IPC từ tiến trình Tray sang Service |
| | [`openguard-agent/agent/tray/popup_ui.py`](../openguard-agent/agent/tray/popup_ui.py) | Cửa sổ popup thông báo, hộp thoại báo chặn nhầm, dashboard cho trẻ |
| | [`openguard-agent/agent/tray/kid_text.py`](../openguard-agent/agent/tray/kid_text.py) | Render HTML trang `/transparency` và thông điệp thân thiện cho trẻ |
| | [`openguard-agent/agent/tray/notification_poller.py`](../openguard-agent/agent/tray/notification_poller.py) | Polling thông báo từ IPC Service để bật popup cho trẻ |
