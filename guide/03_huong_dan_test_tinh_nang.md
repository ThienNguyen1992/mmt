# 03 — Danh sách Toàn bộ Tính năng & Hướng dẫn Kiểm thử Chi tiết

> **Điều hướng nhanh:** [00 Cấu trúc](./00_cau_truc_thu_muc.md) · [01 Khởi chạy](./01_huong_dan_chay_du_an.md) · [02 Tính năng & Flow](./02_tong_hop_tinh_nang_va_flow.md) · **03 Kiểm thử** · [04 Chứng chỉ TLS & Ed25519](./04_cert.md) · [05 Test Alert](./05_test_alert.md) · [06 Phân chia API](./06_phan_chia_api_web_va_agent.md) · [07 Mindmap & Sequence](./07_mindmap_luong_tinh_nang.md) · [08 Đối chiếu đề bài](./08_mo_ta_do_an_va_doi_chieu.md) · [09 Quay clip Demo](./09_huong_dan_quay_clip_demo.md) · [Chi tiết từng module](./cau_truc_thu_muc/giai_thich_chi_tiet_tung_module.md)

Tài liệu liệt kê toàn bộ tính năng hiện hành của **OpenGuard Kids** cùng **cách check thực tế** trên mô hình **Server (`:8443`) + React Web (`http://localhost:5173`) + Hyper-V VM (Agent/Tray)** và **lệnh test tự động (`pytest`)** khớp đúng tên tệp trong mã nguồn hiện tại.

> **Điều kiện trước khi check thực tế:** Đã hoàn tất các bước khởi động trong [01 — Hướng dẫn Khởi chạy Dự án](./01_huong_dan_chay_du_an.md) (`:8443` chạy, `React :5173` chạy, `Hyper-V VM` đã enroll & đang chạy `OGKAgent` + `OGKAgentTray`).

---

## Nhóm I — Xác thực, Tài khoản, 2FA & Phân quyền (Auth & RBAC)

| # | Tính năng | Cách check thực tế (Web / VM) | Test tự động (`pytest`) |
|---|---|---|---|
| **1** | **Quản trị viên (`admin`) tạo Phụ huynh, Mở khóa & Tạo hồ sơ trẻ** | Đăng nhập `admin.demo@example.com` tại `http://localhost:5173` → vào `AdminPage` tạo tài khoản phụ huynh (mật khẩu ≥ 10 ký tự), tạo hồ sơ trẻ hoặc mở khóa tài khoản bị khóa. Tài khoản `admin` không truy cập được báo cáo/policy của trẻ (`403`). | `openguard-server`: `pytest tests/test_admin_rbac.py tests/test_ogk015_auth.py -v` |
| **2** | **Đăng nhập Phụ huynh, Cookie 12h + CSRF** | Đăng nhập `phuhuynh.demo@example.com` / `DemoPassword123!` tại `http://localhost:5173` → vào **Tổng quan Gia đình**, F5 tải lại vẫn giữ phiên nhờ cookie `ogk_session` + `GET /auth/me`. | `openguard-server`: `pytest tests/test_ogk016_login_rbac.py tests/test_ogk019_csrf.py -v` |
| **3** | **TOTP 2FA cho Phụ huynh (QR SVG + 8 Backup Codes)** | Trong **Tổng quan**, tại thẻ **Bảo mật 2 lớp (TOTP 2FA)** bấm **Kích hoạt TOTP 2FA** → quét QR bằng app Authenticator → nhập mã 6 số để bật và lưu 8 mã khôi phục. Đăng xuất và đăng nhập lại → hệ thống yêu cầu bước 2 nhập OTP / backup code (`/auth/login/totp`). | `openguard-server`: `pytest tests/test_totp_2fa.py -v` |
| **4** | **Chống Brute-Force (khóa 15 phút) & Rate Limit IP** | Nhập sai mật khẩu (hoặc sai OTP 2FA) **5 lần liên tiếp** → bị khóa tạm 15 phút trả HTTP `423` *"Tài khoản đang bị khóa tạm thời..."*. | `openguard-server`: `pytest tests/test_ogk017_lockout.py tests/test_ogk018_rate_limit.py -v` |
| **5** | **Đăng xuất hủy Session phía Server** | Bấm **Đăng xuất** ở thanh bên → quay về màn hình Login; cookie cũ bị thu hồi `revoked=True`, gọi lại `/children/overview` trả `401`. | `openguard-server`: `pytest tests/test_ogk020_logout.py -v` |
| **6** | **Chế độ Trẻ em (`child-view`) thực & Chống IDOR giữa các trẻ** | Trên thẻ bé bấm **Mã Trẻ em** (`POST /auth/child-view-code`) → đăng xuất, chọn tab **Trẻ em (Chỉ đọc)** trên `LoginPage`, nhập mã 8 ký tự (`POST /auth/child-login`) → chỉ xem được *Hôm nay em đã dùng gì*, *Nhiệm vụ thưởng giờ* và *Audit Log* của chính bé đó (truy cập trẻ khác bị chặn `403`). Ngoài ra phụ huynh có thể bấm **Xem như Trẻ** để xem thử nhanh. | `openguard-server`: `pytest tests/test_ogk076_child_view.py -v` |

---

## Nhóm II — Hồ sơ, Ghép đôi (Enrollment), Xóa máy & TLS Pinning

| # | Tính năng | Cách check thực tế (Web / VM) | Test tự động (`pytest`) |
|---|---|---|---|
| **7** | **Thêm hồ sơ trẻ (`6-11` / `12-15`)** | Ở cuối trang **Tổng quan**, nhập tên *"Bé Minh"*, chọn `6–11 tuổi` → bấm **Thêm trẻ** → hiện thẻ trẻ mới và ghi Audit Log `create_child`. | `openguard-server`: `pytest tests/test_ogk071_overview.py -v` |
| **8** | **Tạo mã ghép đôi 8 ký tự (Nghị định 13/2023) & Tải bộ cài `.zip`** | Bỏ tick checkbox *"Tôi là cha mẹ/người giám hộ..."* → nút tạo mã bị khóa. Tick lại → bấm **`+ Tạo mã ghép đôi`** nhận mã 8 ký tự (hạn 10 phút) và bấm tải `OpenGuardKids-Agent-Setup.zip`. | `openguard-server`: `pytest tests/test_ogk021_enroll_code.py tests/test_agent_bundle.py tests/test_ogk086_packaging_server.py -v` |
| **9** | **Agent Enroll thiết bị & lưu bảo mật DPAPI** | Chạy `setup.bat` (Run as administrator) trong Hyper-V VM và nhập mã 8 ký tự → nhận `device_id`, JWT, refresh token, `policy_public_key_pem`; trên React UI hiện thiết bị **`Trực tuyến`** chấm xanh lá. | `openguard-server`: `pytest tests/test_ogk022_enroll_device.py -v` · `openguard-agent`: `pytest tests/test_ogk038_dpapi.py tests/test_ogk022_sync_enroll.py -v` |
| **10** | **Auto-Refresh Token, Xóa máy (`Revoke`) & Tự gỡ cài đặt** | Trên Web bấm **Xóa máy** (`POST /enroll/revoke/{device_id}`) → thiết bị bị thu hồi token; ở nhịp heartbeat tiếp theo Agent nhận `401` + `X-Device-Revoked: 1`, tự mở khóa máy, dừng thực thi và chạy `trigger_self_uninstall()`. | `openguard-server`: `pytest tests/test_ogk023_refresh_revoke.py -v` · `openguard-agent`: `pytest tests/test_ogk023_auto_refresh.py -v` |
| **11** | **TLS 1.2+ & SHA-256 Certificate Pinning (chống MITM)** | Agent ghim `SHA-256` của `certs/server.crt` cho cả HTTPS và WSS; đổi `pinned_cert_path` sang chứng chỉ khác → Agent từ chối kết nối ngay. | `openguard-agent`: `pytest tests/test_ogk024_cert_pinning.py -v` · `openguard-server`: `pytest tests/test_ogk024_generate_lab_certs.py -v` |

---

## Nhóm III — Chính sách Ed25519, Quota, Thưởng giờ & Chống Gian lận

| # | Tính năng | Cách check thực tế (Web / VM) | Test tự động (`pytest`) |
|---|---|---|---|
| **12** | **Soạn Policy & Ký số Ed25519 (chống sửa cục bộ)** | Mở **Luật & Lịch** (`PolicyEditorPage`) → sửa hạn mức → bấm **Lưu & Áp dụng** → tăng version (`v2`, `v3`...); thử sửa tay JSON policy trong `ogk_agent.db` trên VM → `PolicyEnforcer` từ chối chữ ký sai. | `openguard-server`: `pytest tests/test_ogk025_policy_schema.py tests/test_ogk026_policy_versioning.py tests/test_ogk027_policy_router.py tests/test_ogk072_policy_editor.py -v` · `openguard-agent`: `pytest tests/test_policy_enforcer.py tests/test_ogk030_policy_sync.py -v` |
| **13** | **Hạn mức Ngày, Cảnh báo 10/5/1 phút, Ân hạn 60s & Khóa màn hình** | Đặt `Ngày thường = 3` phút trên React → quan sát Tray UI trong Hyper-V VM hiện cảnh báo mốc phút, đếm ngược **Ân hạn 60 giây**, rồi tự khóa màn hình Windows (`LockWorkStation`). | `openguard-agent`: `pytest tests/test_ogk044_quota_weekday_weekend.py tests/test_ogk049_quota_warnings.py tests/test_ogk050_grace_period.py -v` |
| **14** | **Ngân sách theo nhóm (`group_quotas_min`) & Miễn trừ nhóm `study`** | Trong **Luật & Lịch**, nhập ngân sách nhóm `Trò chơi = 45` phút, để trống nhóm `Học tập` → dùng app nhóm `study` không làm giảm tổng quota ngày, trong khi app nhóm `game` bị chặn khi hết 45 phút. | `openguard-agent`: `pytest tests/test_screen_time.py tests/test_screen_time_session0.py -v` |
| **15** | **Cơ chế thưởng giờ khi hoàn thành nhiệm vụ (F1)** | Vào tab **Nhiệm vụ thưởng giờ** (`RewardsPage`): phụ huynh giao nhiệm vụ `+15` phút → trẻ (`child-view`) bấm **Con đã làm xong** → phụ huynh bấm **Duyệt & Thưởng +15p** → Agent nhận `add_minutes` qua WebSocket, tăng thời gian dùng hôm nay và ghi `override_granted`. | `openguard-server`: `pytest tests/test_reward_tasks.py -v` |
| **16** | **Lịch tuần 7×48 (Cho phép A / Khóa ngoài giờ B)** | Trong **Luật & Lịch**, chuyển ô 30 phút hiện tại sang **Khóa (`B`)** → bấm Lưu → trong vòng `≤ 5s` ngoài khung giờ, Agent khóa màn hình VM; chuyển lại **Cho phép (`A`)** → tự mở khóa. | `openguard-server`: `pytest tests/test_schedule_utils.py -v` · `openguard-agent`: `pytest tests/test_schedule_utils.py tests/test_ogk045_weekly_schedule.py tests/test_lock_latency.py -v` |
| **17** | **Tạm dừng đếm giờ khi Idle (≥ 5 phút = 300s) hoặc khóa máy `Win+L`** | Bấm `Win+L` trong Hyper-V VM hoặc để chuột/phím yên **≥ 5 phút (`300s`)** → `ScreenTimeCounter` tạm dừng cộng thời gian sử dụng; quay lại thao tác mới đếm tiếp. | `openguard-agent`: `pytest tests/test_ogk047_idle_detector.py tests/test_ogk048_session_lock.py -v` |
| **18** | **Chống tua đồng hồ Windows (`ClockGuard` dùng `GetTickCount64`)** | Trong Hyper-V VM, chỉnh đồng hồ Windows lùi lại **3 giờ** trong lúc Agent đang chạy → quota còn lại không tăng, Agent ghi event `quota_warning` (`clock_tamper:...`) và gửi cảnh báo an ninh `clock_tamper_detected` lên Web. | `openguard-agent`: `pytest tests/test_clock_guard_and_idle.py -v` · `openguard-server`: `pytest tests/integration/test_offline_failclosed.py -v` |
| **19** | **Chế độ Ngoại tuyến 3 ngày & `Fail-Closed`** | Ngắt mạng Hyper-V VM → Agent vẫn chạy theo policy trong `ogk_agent.db`, đệm sự kiện với `idempotency_key` để đồng bộ lại khi có mạng; quá 3 ngày siết `Fail-Closed` (50% quota, giữ trang giáo dục & NT6). | `openguard-agent`: `pytest tests/test_ogk041_offline_tracker.py tests/test_ogk042_event_sync_worker.py tests/test_ogk043_fail_mode.py -v` |

---

## Nhóm IV — Kiểm soát Ứng dụng, DNS Proxy & Firewall Anti-Bypass (Hyper-V VM)

| # | Tính năng | Cách check thực tế (Hyper-V VM) | Test tự động (`pytest`) |
|---|---|---|---|
| **20** | **Chặn App theo SHA-256 > Path > Name & Whitelist/Blacklist + Popup NT4** | Trên `PolicyEditorPage`, chọn chế độ `Blacklist`/`Whitelist` và thêm luật theo **SHA-256 Hash** (64 hex) của `notepad.exe` → copy thành `game.exe` trên VM rồi mở → `AppController` đóng ngay `game.exe` và Tray hiện popup **NT4**. | `openguard-agent`: `pytest tests/test_app_controller.py tests/test_ogk054_process_scan.py tests/test_ogk055_file_hash.py tests/test_ogk056_rule_matching.py tests/test_ogk057_blocked_app_notify.py -v` |
| **21** | **DNS Proxy `127.0.0.1:53` (6 danh mục + Custom Allow/Block + Custom Categories)** | Chạy `nslookup <blocked-domain> 127.0.0.1` trong VM → trả `NXDOMAIN` + popup NT4; thử `hocmai.vn` (`custom_allowed`) → phân giải IP bình thường. | `openguard-agent`: `pytest tests/test_ogk064_domain_categories.py tests/test_ogk065_sinkhole.py tests/test_dns_packet_and_matcher.py -v` · `openguard-server`: `pytest tests/test_policy_custom_categories.py -v` |
| **22** | **Ép SafeSearch & chặn leak IPv6 (`AAAA`/`HTTPS` NODATA)** | Trong VM chạy `nslookup www.google.com 127.0.0.1` → trả `CNAME forcesafesearch.google.com`. Chạy `nslookup -type=AAAA www.google.com 127.0.0.1` → trả `NODATA`. | `openguard-agent`: `pytest tests/test_safesearch_and_nt6.py -v` |
| **23** | **Danh sách khẩn cấp NT6 (luôn mở khi máy bị khóa)** | Khi VM đang bị khóa, chạy `nslookup tongdai111.vn 127.0.0.1` hoặc `moet.gov.vn` → vẫn phân giải IP bình thường. | `openguard-agent`: `pytest tests/test_dns_evasion.py tests/test_safety_allowlist.py -v` |
| **24** | **Firewall Lockdown `OpenGuardKids_*`, chặn DoT/DoH, bảo vệ `hosts`, phát hiện VPN** | Bật `DNSLockdown` + `DoHDoTBlocker`: chặn DNS ra cổng 53 ngoài, chặn DoT 853/DoH, bảo vệ `hosts` và phát hiện VPN/Proxy (`Wintun`/`openvpn.exe`). | `openguard-agent`: `pytest tests/test_firewall_rule_manager.py tests/test_dns_lockdown.py tests/test_doh_upstream.py tests/test_doh_dot_block.py tests/test_vpn_proxy_detect.py -v` |

---

## Nhóm V — Điều khiển Thời gian thực, Cảnh báo, Minh bạch & Quyền riêng tư

| # | Tính năng | Cách check thực tế (Web / VM) | Test tự động (`pytest`) |
|---|---|---|---|
| **25** | **Lệnh khẩn WebSocket `< 5s` (`Khóa ngay`, `Mở khóa`, `+15 phút`)** | Trên React **Tổng quan**, bấm **Khóa ngay** → trong vài giây màn hình VM tự khóa (`LockWorkStation`); bấm **Mở khóa** / **+15 phút** → Tray hiện thông báo mở khóa / cộng giờ. | `openguard-server`: `pytest tests/test_ogk031_ws_commands.py -v` · `openguard-agent`: `pytest tests/test_ogk032_command_listener.py -v` |
| **26** | **Cảnh báo An ninh & Ngắt kết nối (`DeviceAlert` 7 loại)** | Kiểm tra các cờ `child_account_is_admin`, `clock_tamper_detected`, `service_manager_stop`, `max_restarts_exceeded`, `tray_stopped`, `agent_unexpected_exit`, `offline_while_using` theo hướng dẫn ở [05 — Hướng dẫn Kiểm thử Alert](./05_test_alert.md). | `openguard-server`: `pytest tests/test_disconnect_alerts.py -v` · `openguard-agent`: `pytest tests/test_account_check.py -v` |
| **27** | **Trẻ xin thêm giờ / Báo chặn nhầm & Phụ huynh duyệt (NT3)** | Từ Tray UI trong VM bấm **"Xin thêm giờ"** hoặc **"Báo chặn nhầm"** → trên React mở tab **Yêu cầu từ trẻ** bấm **Duyệt** → tự đẩy WS `add_minutes` hoặc thêm tên miền vào Whitelist. | `openguard-server`: `pytest tests/test_ogk077_requests_flow.py -v` |
| **28** | **IPC Loopback Session 0 ↔ Tray UI (`:17321` + `X-IPC-Token`) & Watchdog** | Tray đọc trạng thái, thông báo và trang `/transparency` qua `127.0.0.1:17321`; tắt `OGKAgentTray.exe` → `TrayWatchdog` dừng enforcement sau `30s` theo nguyên tắc NT1/F5. | `openguard-agent`: `pytest tests/test_ogk039_ipc_server.py tests/test_ipc_and_dpapi.py tests/test_tray_watchdog.py tests/test_kid_text.py -v` |
| **29** | **Báo cáo ngày/tuần, Heatmap 15p, Tên app thân thiện & Minh bạch NT2** | Trên React bấm **Báo cáo** → xem tổng phút, heatmap 15 phút, Top App (đã ánh xạ tên thân thiện), Top Domain (`eTLD+1`); trên Tray hoặc `child-view` mở *"Hôm nay em đã dùng gì?"* → khớp cùng số liệu. | `openguard-server`: `pytest tests/test_ogk073_report_service.py tests/test_ogk074_reports_api.py tests/test_ogk075_reports_page.py tests/test_app_names_registry.py -v` |
| **30** | **Audit Log chỉ đọc (`old_value` + `new_value`) & chống XSS** | Mở tab **Nhật ký Audit** trên React → xem cả cột **Giá trị cũ** và **Giá trị mới**, thời gian, vai trò, IP; trẻ ở `child-view` cũng xem được log của mình. | `openguard-server`: `pytest tests/test_ogk076_child_view.py tests/test_ogk072_policy_editor.py -v` |
| **31** | **Xóa toàn bộ dữ liệu trẻ F3 (`Wipe`) & Retention 90 ngày + `PRIVACY.md`** | Trong trang **Báo cáo**, bấm **Xóa toàn bộ dữ liệu** → xóa sạch `Event`, `ChildRequest`, `RewardTask`, `DeviceAlert`, `AppDisplayName` trên Server và đẩy `wipe_local_cache` xóa cache trong `ogk_agent.db`. | `openguard-server`: `pytest tests/test_e8_dashboard_reports.py tests/test_ogk013_privacy_doc.py tests/test_ogk012_api_contract.py -v` |

---

## Nhóm VI — Kiểm thử Nghiệm thu, An ninh & Hồi quy (`Acceptance / Security / Regression`)

```powershell
# 1. Nghiệm thu định lượng F1 & F2, Security Suite, Tài liệu, Shared Utils Parity & Regression (Server)
cd openguard-kids\openguard-server
.\.venv\Scripts\pytest.exe tests/test_schedule_utils.py tests/test_app_names.py tests/acceptance/test_f1_f2_criteria.py tests/security/test_security_suite.py tests/test_ogk089_docs.py tests/test_cleanup_regressions.py -v

# 2. Nghiệm thu lọc DNS 50 domain (>= 95%), Đóng gói EXE & Regression (Agent)
cd ..\openguard-agent
.\.venv\Scripts\pytest.exe tests/test_schedule_utils.py tests/test_app_names.py tests/test_dns_acceptance_50.py tests/packaging/test_ogk087_packaging_agent.py tests/test_cleanup_regressions.py -v
```

---

## Nhóm VII — Kiểm thử nhanh API qua Postman

Import [OpenGuard_Kids.postman_collection.json](../postman/OpenGuard_Kids.postman_collection.json) (xem hướng dẫn chi tiết tại [postman/README.md](../postman/README.md)), tắt `Enable SSL certificate verification`, chạy `POST /auth/login` (`phuhuynh.demo@example.com` / `DemoPassword123!`) → `GET /children/overview` để tự động lưu biến và kiểm thử các API mẫu.
