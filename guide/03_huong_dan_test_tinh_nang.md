# 03 — Danh sách Toàn bộ Tính năng & Hướng dẫn Kiểm thử Chi tiết (28 Tính năng)

Tài liệu liệt kê **đầy đủ 100% tính năng** của hệ thống OpenGuard Kids (từ **E0 → E12** + React UI) cùng **cách check thực tế** trên mô hình **WSL (Server) + Windows Host (React `http://localhost:5173`) + Hyper-V VM (Agent/Tray)** và **lệnh test tự động (`pytest`)**.

> **Điều kiện trước khi check thực tế:** Đã hoàn tất 5 bước khởi động trong [01_huong_dan_chay_du_an.md](file:///c:/Users/ad/Documents/working/university/MMT/openguard-kids/guide/01_huong_dan_chay_du_an.md) (`WSL :8443` chạy, `React :5173` chạy, `Hyper-V VM` đã enroll & đang chạy `agent_runtime` + `tray_app`).

---

## Nhóm I — Xác thực, Tài khoản & Phân quyền (Auth & RBAC)

| # | Tính năng | Cách check thực tế (Web / VM) | Test tự động (`pytest`) |
|---|---|---|---|
| **1** | **Phân quyền Admin vs Phụ huynh & Tạo tài khoản Phụ huynh** | Đăng nhập `admin@example.com` / `AdminPassword123!` tại `http://localhost:5173` → vào màn **Quản trị hệ thống** (tạo tài khoản Phụ huynh & tạo hồ sơ bé cho Phụ huynh; không có quyền tải Agent/khóa máy/xem báo cáo). | `openguard-server`: `pytest tests/test_admin_rbac.py -v` |
| **2** | **Đăng nhập Phụ huynh & Cookie 12h + CSRF** | Đăng nhập `phuhuynh.demo@example.com` / `DemoPassword123!` tại `http://localhost:5173` → vào được **Tổng quan Gia đình**, F5 tải lại vẫn giữ phiên (nhờ cookie `ogk_session` + `/auth/me`). | `openguard-server`: `pytest tests/test_ogk016_login_rbac.py tests/test_ogk019_csrf.py -v` |
| **3** | **Chống Brute-Force (khóa 15 phút) & Rate Limit IP** | Tạo 1 user test, nhập sai mật khẩu **5 lần liên tiếp** → từ lần khóa báo HTTP `423` *"Tài khoản đang bị khóa tạm thời..."*. | `openguard-server`: `pytest tests/test_ogk017_lockout.py tests/test_ogk018_rate_limit.py -v` |
| **4** | **Đăng xuất hủy Session phía Server** | Bấm **Đăng xuất** góc phải trên React UI → quay về màn hình Login; thử gọi lại `/children/overview` bị trả `401`. | `openguard-server`: `pytest tests/test_ogk020_logout.py -v` |
| **5** | **Chế độ Trẻ em (`child-view`) chỉ đọc** | Trên thẻ trẻ bấm **Chế độ Trẻ em** → badge đổi thành `child-view`, ẩn hết nút sửa luật / khóa máy / xóa dữ liệu; chỉ xem được **Tổng quan**, **Báo cáo**, **Audit Log**. | `openguard-server`: `pytest tests/test_ogk076_child_view.py -v` |

---

## Nhóm II — Hồ sơ, Ghép đôi (Enrollment) & Truyền thông TLS An toàn

| # | Tính năng | Cách check thực tế (Web / VM) | Test tự động (`pytest`) |
|---|---|---|---|
| **6** | **Thêm hồ sơ trẻ (`6-11` / `12-15`)** | Ở cuối trang **Tổng quan**, nhập tên *"Bé Minh"*, chọn `6-11 tuổi` → bấm **Thêm trẻ** → hiện thẻ trẻ mới ngay và ghi Audit Log `create_child`. | `openguard-server`: `pytest tests/test_ogk071_dashboard_overview.py -v` |
| **7** | **Tạo mã ghép đôi 8 ký tự (Nghị định 13/2023)** | Bỏ tick checkbox *"Tôi là cha mẹ/người giám hộ..."* rồi bấm **+ Mã ghép đôi** → bị chặn báo lỗi. Tick lại rồi bấm → sinh banner mã 8 ký tự có hạn 10 phút (`POST /enroll/create-code`). | `openguard-server`: `pytest tests/test_ogk021_enroll_code.py -v` |
| **8** | **Agent Enroll thiết bị & lưu bảo mật DPAPI** | Chạy lệnh `enroll(...)` trong Hyper-V VM bằng mã 8 ký tự → nhận `device_id`, `access_token`, `refresh_token`, `policy_public_key_pem`; trên React UI hiện thiết bị **Online** xanh lá. | `openguard-server`: `pytest tests/test_ogk022_enroll.py -v` |
| **9** | **Auto-Refresh Token & Thu hồi thiết bị (`Revoke`)** | Khi JWT hết hạn hoặc nhận WS `4401`, Agent tự gọi `/enroll/refresh` dưới Lock đa luồng; khi gọi `/enroll/revoke/{device_id}`, thiết bị bị ngắt quyền đồng bộ. | `openguard-server`: `test_ogk023_refresh_revoke.py` · `openguard-agent`: `test_ogk023_auto_refresh.py` |
| **10** | **TLS 1.2+ & SHA-256 Certificate Pinning (chống MITM)** | Chạy `tls_inspect.py` kiểm tra server `:8443` → xác nhận TLS 1.2+/1.3 và SHA-256 khớp `server.crt`; đổi `pinned_cert_sha256` sang chuỗi sai → Agent từ chối kết nối ngay. | `openguard-agent`: `test_ogk024_cert_pinning.py` · `network-labs`: `test_tls_inspect.py` |

---

## Nhóm III — Chính sách Ed25519, Quota Thời gian & Chống Gian lận

| # | Tính năng | Cách check thực tế (Web / VM) | Test tự động (`pytest`) |
|---|---|---|---|
| **11** | **Soạn Policy & Ký số Ed25519 (chống sửa cục bộ)** | Bấm **Luật & Lịch** ở thiết bị trong React → sửa hạn mức → bấm **Lưu & Ký Ed25519** → tăng version (`v2`, `v3`...); thử sửa tay JSON policy trong `ogk_agent.db` trên VM → `PolicyEnforcer` từ chối chữ ký sai. | `openguard-server`: `test_ogk025_policy_ed25519.py` · `openguard-agent`: `test_ogk026_policy_enforcer.py` |
| **12** | **Hạn mức Ngày, Cảnh báo 10/5/1 phút, Ân hạn 60s & Khóa màn hình** | Đặt `Hạn mức ngày thường = 2` (hoặc `1`) phút trên React → quan sát Tray UI trong Hyper-V VM hiện cảnh báo mốc phút, đếm ngược **Ân hạn 60 giây**, rồi tự khóa màn hình Windows trong VM (`LockWorkStation`). | `openguard-agent`: `pytest -k "screen_time or quota" -v` |
| **13** | **Lịch tuần 7×48 (Cho phép A / Khóa ngoài giờ B)** | Trong **Luật & Lịch**, click chuyển ô 30 phút hiện tại sang màu **Đỏ (`B`)** → bấm Lưu → sau 1 nhịp heartbeat/sync, Agent chuyển sang trạng thái `LOCKED` trong VM; chuyển lại **Xanh (`A`)** → tự mở khóa. | `openguard-shared`: `test_schedule_utils.py` · `openguard-agent`: `pytest -k "schedule" -v` |
| **14** | **Tạm dừng đếm giờ khi Idle (>180s) hoặc khóa máy `Win+L`** | Bấm `Win+L` trong Hyper-V VM (hoặc để chuột yên > 180s) → `ScreenTimeCounter` tạm dừng cộng thời gian sử dụng; đăng nhập lại VM mới tiếp tục đếm. | `openguard-agent`: `pytest -k "idle or session_lock" -v` |
| **15** | **Chống tua đồng hồ Windows (`ClockGuard` dùng `GetTickCount64`)** | Trong Hyper-V VM, chỉnh đồng hồ Windows lùi lại **3 giờ** trong lúc Agent đang chạy → kiểm tra log Agent báo `clock_tamper_detected`, bộ đếm quota không bị reset tăng thêm giờ. | `openguard-agent`: `pytest -k "clock_guard" -v` |
| **16** | **Chế độ Ngoại tuyến 3 ngày & `Fail-Closed`** | Ngắt mạng Hyper-V VM (hoặc tắt Server WSL) → Agent vẫn chạy theo policy lưu trong `ogk_agent.db`, tự sync lại event trong SQLite queue khi có mạng (`compute_backoff_with_jitter`); quá 3 ngày siết `Fail-Closed`. | `openguard-agent`: `pytest -k "offline or fail_mode" -v` |

---

## Nhóm IV — Kiểm soát Ứng dụng, DNS Proxy & Firewall Anti-Bypass (Hyper-V VM)

| # | Tính năng | Cách check thực tế (Hyper-V VM) | Test tự động (`pytest`) |
|---|---|---|---|
| **17** | **Chặn App theo SHA-256 > Path > Name (chống đổi tên `.exe`) + Popup NT4** | Trong Hyper-V VM copy `C:\Windows\System32\notepad.exe` thành `game.exe`, thêm rule chặn SHA-256 của `notepad.exe` vào policy → mở `game.exe` → `AppController` tự đóng `game.exe` và Tray hiện popup **NT4** *"Luật do Phụ huynh cài đặt"*. *(Bao gồm cả giới hạn `group_quotas_min`.)* | `openguard-agent`: `pytest -k "app_controller or ogk05" -v` |
| **18** | **DNS Proxy `127.0.0.1:53` (chặn 6 danh mục + Custom Allow/Block)** | Trong Hyper-V VM chạy `nslookup example-blocked.test 127.0.0.1` → trả về `Non-existent domain` (`NXDOMAIN`) + popup NT4 kèm nút *"Báo chặn nhầm"*; thử `hocmai.vn` (`custom_allowed`) → phân giải IP bình thường. | `openguard-agent`: `pytest -k "dns_proxy or safesearch" -v` |
| **19** | **Ép SafeSearch & chặn leak IPv6 (`AAAA`/`HTTPS` NODATA)** | Trong VM chạy `nslookup www.google.com 127.0.0.1` → trả về `CNAME forcesafesearch.google.com` (`216.239.38.120`). Chạy `nslookup -type=AAAA www.google.com 127.0.0.1` → trả `NODATA`. | `openguard-agent`: `pytest -k "safesearch" -v` |
| **20** | **Danh sách khẩn cấp NT6 (luôn mở khi máy bị khóa)** | Khi VM đang bị khóa (`Khóa ngay`), chạy `nslookup tongdai111.vn 127.0.0.1` hoặc `moet.gov.vn` → vẫn phân giải IP thành công bình thường. | `openguard-agent`: `pytest tests/test_dns_evasion.py -v` |
| **21** | **Firewall Lockdown `OpenGuardKids_*`, chặn DoT/DoH, bảo vệ `hosts`, phát hiện VPN** | Trong VM bật `DNSLockdown` + `DoHDoTBlocker` (quyền Admin): chạy `nslookup facebook.com 8.8.8.8` → bị DROP (`pfirewall.log`), DNS Proxy vẫn chạy mượt qua `DoHUpstreamClient`; kiểm tra `netsh advfirewall firewall show rule name=all \| findstr OpenGuardKids_`; chèn dòng vào `hosts` → `scan_hosts_overrides()` bắt ngay; bật VPN `Wintun`/`openvpn.exe` → `VpnProxyMonitor` báo alert. | `openguard-agent`: `pytest tests/test_firewall_rule_manager.py tests/test_dns_lockdown.py tests/test_doh_upstream.py tests/test_doh_dot_block.py tests/test_vpn_proxy_detect.py tests/test_dns_evasion.py -v` |

---

## Nhóm V — Điều khiển Thời gian thực, Minh bạch & Quyền riêng tư

| # | Tính năng | Cách check thực tế (Web / VM) | Test tự động (`pytest`) |
|---|---|---|---|
| **22** | **Lệnh khẩn WebSocket `< 5s` (`Khóa ngay`, `Mở khóa`, `+15 phút`)** | Trên React **Tổng quan**, bấm **Khóa ngay** → trong vài giây màn hình Hyper-V VM tự khóa (`LockWorkStation`); mở khóa VM rồi bấm **Mở khóa** / **+15 phút** → Tray hiện thông báo mở khóa / cộng giờ. | `openguard-server`: `pytest -k "command" -v` · `network-labs`: `measure_emergency_latency.py` |
| **23** | **Trẻ xin thêm giờ / Báo chặn nhầm & Phụ huynh duyệt (NT3)** | Từ Tray UI trong VM bấm **"Xin thêm giờ"** hoặc **"Báo chặn nhầm"** → trên React mở tab **Yêu cầu NT3** bấm **Duyệt** → tự đẩy WS `add_minutes` hoặc mở domain xuống VM. | `openguard-server`: `pytest -k "request" -v` |
| **24** | **IPC Loopback Session 0 ↔ Tray UI (`:17321` + `X-IPC-Token`) & Diagnostics** | Tray UI đọc trạng thái, thông báo và trang minh bạch qua `127.0.0.1:17321`; gọi thiếu `X-IPC-Token` trả `401`; gọi `GET /diagnostics` trả kết quả Gateway/WAN/Server/ARP. | `openguard-agent`: `pytest tests/test_ogk039_ipc_server.py -v` · `network-labs`: `test_diagnostics_ipc.py` |
| **25** | **Tray Watchdog (NT1/F5 — không nút Thoát)** | Chuột phải vào icon Tray trong VM → xác nhận **không có nút Thoát/Exit**; thử `taskkill /F /IM OGKAgentTray.exe` trong VM → Service ghi log `CRITICAL` và dừng enforcement theo chính sách minh bạch. | `openguard-agent`: `pytest -k "watchdog" -v` |
| **26** | **Báo cáo ngày/tuần, Top App, Top Domain (eTLD+1) & Minh bạch NT2** | Trên React bấm **Báo cáo** → xem tổng phút hôm nay, Top App, Top Domain (chỉ tên miền cấp 2, không lộ URL/tin nhắn); trên Tray mở *"Hôm nay em đã dùng gì"* → khớp số liệu với phụ huynh. | `openguard-server`: `pytest -k "report" -v` |
| **27** | **Audit Log chỉ đọc & chống XSS** | Mở tab **Audit Log** trên React → xem đầy đủ lịch sử `create_child`, `update_policy`, `override_granted`, `ip_address`; thử tên app chứa `<script>alert(1)</script>` → render an toàn bằng text, không chạy JS. | `openguard-server`: `pytest -k "audit" -v` |
| **28** | **Xóa toàn bộ dữ liệu trẻ F3 (`Wipe`) & Retention 90 ngày** | Trong trang **Báo cáo**, bấm nút đỏ **Xóa toàn bộ dữ liệu của con tôi** → xác nhận → toàn bộ `Event` & `ChildRequest` trên Server về `0`, đồng thời WS gửi `wipe_local_cache` xóa sạch `ogk_agent.db` trong Hyper-V VM. | `openguard-server`: `pytest -k "privacy or retention or wipe" -v` |

---

## Nhóm VI — Giáo cụ Mạng Máy Tính (`network-labs`, E10 & E12)

Để kiểm tra các bài lab chuyên sâu môn MMT (TCP 3-way handshake, UDP vs TCP, RFC 1035 DNS dump, MTU 1500/512, WS frame RFC 6455, JSON vs Binary overhead, Raw Socket, Subnetting FLSM/VLSM `/25`, NAT Port Forwarding, Checklist nghiệm thu E0–E12):

```bash
cd openguard-kids/openguard-shared && ./.venv/Scripts/pytest.exe -v
cd ../network-labs && ./.venv/Scripts/pytest.exe -v
```

---

## Nhóm VII — Kiểm thử nhanh API qua Postman

Import [OpenGuard_Kids.postman_collection.json](../postman/OpenGuard_Kids.postman_collection.json) (xem hướng dẫn chi tiết tại [postman/README.md](../postman/README.md)), tắt `Enable SSL certificate verification`, chạy `POST /auth/login` (`phuhuynh.demo@example.com` / `DemoPassword123!`) → `GET /children/overview` để tự động lưu biến và test toàn bộ 30 API mẫu.
