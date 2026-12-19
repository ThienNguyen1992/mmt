# Cấu trúc thư mục `openguard-agent`

Tài liệu mô tả cấu trúc thư mục và vai trò từng tệp trong **OpenGuard Kids Windows Agent** (`Windows Service / AgentRuntime + DNS Proxy 127.0.0.1:53 + App Controller + Firewall + Tray UI`).

## 1. Cây thư mục tổng quan

```text
openguard-agent/
├── .gitignore
├── OGKAgent.spec
├── README.md
├── build_agent.spec
├── conftest.py
├── pyproject.toml
├── pytest.ini
├── requirements-agent.txt
├── requirements-dev.txt
├── agent/
│   ├── __init__.py
│   ├── main.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── account_check.py
│   │   ├── acl_hardening.py
│   │   ├── app_controller.py
│   │   ├── app_display.py
│   │   ├── app_name_registry.py
│   │   ├── backoff.py
│   │   ├── cert_pinning.py
│   │   ├── clock_guard.py
│   │   ├── command_listener.py
│   │   ├── config.py
│   │   ├── event_queue.py
│   │   ├── fail_mode.py
│   │   ├── foreground_app.py
│   │   ├── idle_detector.py
│   │   ├── ipc_server.py
│   │   ├── ipc_token.py
│   │   ├── local_store.py
│   │   ├── logger.py
│   │   ├── network_constants.py
│   │   ├── network_diag.py
│   │   ├── notifier.py
│   │   ├── offline_tracker.py
│   │   ├── policy_enforcer.py
│   │   ├── safety_allowlist.py
│   │   ├── screen_time.py
│   │   ├── secure_storage.py
│   │   ├── session_lock_monitor.py
│   │   ├── sync_client.py
│   │   ├── tray_watchdog.py
│   │   ├── dns_proxy/
│   │   │   ├── __init__.py
│   │   │   ├── blocklist_loader.py
│   │   │   ├── dns_packet.py
│   │   │   ├── doh_upstream.py
│   │   │   ├── domain_matcher.py
│   │   │   ├── netsh_config.py
│   │   │   ├── policy_bridge.py
│   │   │   ├── safesearch.py
│   │   │   ├── server.py
│   │   │   ├── sinkhole.py
│   │   │   ├── upstream_resolver.py
│   │   │   └── worker.py
│   │   └── firewall/
│   │       ├── __init__.py
│   │       ├── dns_lockdown.py
│   │       ├── doh_domain_hook.py
│   │       ├── doh_dot_block.py
│   │       ├── hosts_guard.py
│   │       ├── rule_manager.py
│   │       └── vpn_proxy_detect.py
│   ├── service/
│   │   ├── __init__.py
│   │   ├── agent_runtime.py
│   │   ├── install_service.py
│   │   └── windows_service.py
│   ├── shared_utils/
│   │   ├── __init__.py
│   │   ├── app_names.py
│   │   ├── policy_history.py
│   │   ├── request_limits.py
│   │   └── schedule_utils.py
│   └── tray/
│       ├── __init__.py
│       ├── icon.ico
│       ├── ipc_client.py
│       ├── kid_text.py
│       ├── notification_poller.py
│       ├── popup_ui.py
│       └── tray_app.py
├── deploy/
│   └── openguard_kids_setup.iss
├── flow/
│   └── 01.md
├── scripts/
│   └── generate_tray_icon.py
└── tests/
    ├── packaging/
    └── test_*.py
```

---

## 2. Chi tiết vai trò từng tệp

### Thư mục gốc `openguard-agent/`
- `.gitignore`: Loại trừ `.venv`, thư mục `build/`, `dist/`, cache test và file tạm khỏi Git.
- `OGKAgent.spec`: Cấu hình PyInstaller đóng gói thành 1 file thực thi thống nhất `OGKAgent.exe` (`--enroll`, `--runtime`, `--tray`).
- `build_agent.spec`: Cấu hình PyInstaller đóng gói bộ đôi file thực thi (`OGKAgentService.exe` và `OGKAgentTray.exe`).
- `README.md`: Hướng dẫn cài đặt môi trường dev/build và chạy test/lint cho Agent.
- `conftest.py`: Cấu hình fixture pytest dùng chung (DB cục bộ tạm, config tạm) cho `openguard-agent/tests`.
- `pyproject.toml`: Cấu hình rule kiểm tra định dạng/lint (`black`, `ruff` với `line-length = 100`) và ngưỡng coverage (`>= 70%`).
- `pytest.ini`: Cấu hình mặc định khi chạy `pytest`.
- `requirements-agent.txt`: Danh sách thư viện gọn nhẹ dùng khi build `OGKAgent.exe` bằng PyInstaller.
- `requirements-dev.txt`: Danh sách thư viện đầy đủ cho phát triển và chạy test/lint (`pytest`, `black`, `ruff`...).

### `agent/` & `agent/core/` — Thành phần lõi, bảo mật & đồng bộ
- `agent/__init__.py`: Đánh dấu `agent` là package Python.
- `agent/main.py`: Điểm vào CLI thống nhất cho `OGKAgent.exe` điều phối các chế độ `--enroll`, `--runtime` và `--tray`.
- `agent/core/__init__.py`: Đánh dấu `agent.core` là package Python.
- `agent/core/account_check.py`: Kiểm tra tài khoản Windows của trẻ có thuộc nhóm Administrators (SID `S-1-5-32-544`) hay không.
- `agent/core/acl_hardening.py`: Siết quyền truy cập NTFS (Win32 DACL) tách biệt thư mục `DATA_DIR` chỉ dành cho SYSTEM/Admin và `IPC_DIR` cho phép Users đọc.
- `agent/core/app_controller.py`: Quét tiến trình đang chạy, bảo vệ tiến trình hệ thống, băm SHA-256 và đóng ứng dụng vi phạm chính sách hoặc hết hạn mức nhóm.
- `agent/core/app_display.py`: Tra cứu tên hiển thị thân thiện từ bảng chung hoặc đọc metadata PE của tệp `.exe` đang chạy trên máy trẻ.
- `agent/core/app_name_registry.py`: Đệm cục bộ các tên ứng dụng mới đọc từ `.exe` vào SQLite để đồng bộ lên Server.
- `agent/core/backoff.py`: Tính thời gian chờ thử lại lũy thừa có giới hạn trần kèm jitter ngẫu nhiên dương chống Thundering Herd.
- `agent/core/cert_pinning.py`: Ép chuẩn kết nối TLS 1.2+ và ghim SHA-256 fingerprint chứng chỉ máy chủ cho phiên HTTP để chống tấn công MITM.
- `agent/core/clock_guard.py`: Chống gian lận thời gian bằng cách đối chiếu wall-clock với OS uptime nhằm phát hiện chỉnh lùi giờ trong phiên hoặc qua lần reboot.
- `agent/core/command_listener.py`: Luồng WebSocket nhận lệnh khẩn từ Server (`lock_now`, `unlock`, `add_minutes`, `wipe_local_cache`), hỗ trợ cert pinning và tự làm mới JWT khi mã đóng `4401`.
- `agent/core/config.py`: Đọc ghi cấu hình `agent_config.json` trong `ProgramData` và tự động mã hóa/giải mã token bí mật qua Windows DPAPI.
- `agent/core/event_queue.py`: Quản lý hàng đợi sự kiện ngoại tuyến `pending_events` trong SQLite kèm `idempotency_key` UUIDv4 và bộ đếm thử lại.
- `agent/core/fail_mode.py`: Thực thi cơ chế Fail-Closed có giới hạn sau 3 ngày mất kết nối máy chủ (giảm 50% quota, chỉ mở giáo dục và danh sách khẩn cấp NT6).
- `agent/core/foreground_app.py`: Lấy tên ứng dụng đang ở cửa sổ tiền cảnh Windows, ánh xạ sang nhóm ứng dụng và phát cặp sự kiện `app_start`/`app_stop`.
- `agent/core/idle_detector.py`: Phát hiện thời gian người dùng không thao tác chuột/phím qua telemetry IPC hoặc Win32 `GetLastInputInfo` xử lý tràn tick 32-bit.
- `agent/core/ipc_server.py`: Máy chủ HTTP nội bộ trên `127.0.0.1` xác thực `X-IPC-Token` để trao đổi trạng thái, thông báo, chẩn đoán mạng và trang minh bạch NT2 với Tray UI.
- `agent/core/ipc_token.py`: Sinh mới, đọc và so sánh hằng thời gian (`hmac.compare_digest`) cho token xác thực IPC giữa Service và Tray UI.
- `agent/core/local_store.py`: Quản lý kết nối SQLite `ogk_agent.db` ở chế độ WAL, khởi tạo lược đồ bảng, lưu trạng thái `agent_state` và xóa dữ liệu cục bộ.
- `agent/core/logger.py`: Khởi tạo logger chuẩn ghi đồng thời ra console và tệp xoay vòng `logs/agent.log` trong `DATA_DIR`.
- `agent/core/network_constants.py`: Tập trung hằng số IP/cổng thực tế (`8443`, `53`, `17321`, `94.140.14.14:443`) và mô tả `NetworkComponent`/`NetworkFlow`.
- `agent/core/network_diag.py`: Chẩn đoán mạng cục bộ L2/L3/L4 song song gồm đọc bảng ARP, ping gateway/WAN, kiểm tra cổng TCP máy chủ và phân loại lỗi.
- `agent/core/notifier.py`: Đẩy và rút các thông báo minh bạch (NT1/NT4) trong bảng `notifications` của SQLite để Tray UI hiển thị cho trẻ.
- `agent/core/offline_tracker.py`: Theo dõi số lần lỗi kết nối liên tiếp và mốc thời gian bắt đầu mất mạng `offline_since_iso` để phục vụ Fail-Mode.
- `agent/core/policy_enforcer.py`: Xác thực chữ ký số Ed25519 bằng Public Key, lưu cache và áp dụng policy an toàn trong `policy_cache`.
- `agent/core/safety_allowlist.py`: Danh sách miễn chặn vĩnh viễn theo nguyên tắc an toàn NT6 (tên miền khẩn cấp & tiến trình trợ năng).
- `agent/core/screen_time.py`: Đếm thời gian sử dụng máy theo ngày và nhóm ứng dụng, kiểm tra lịch tuần, phát cảnh báo sắp hết giờ, giai đoạn ân hạn và kích hoạt khóa máy.
- `agent/core/secure_storage.py`: Mã hóa và giải mã chuỗi bí mật bằng Windows DPAPI (`CRYPTPROTECT_LOCAL_MACHINE`) dưới dạng Base64.
- `agent/core/session_lock_monitor.py`: Giám sát trạng thái khóa phiên Windows (`Win+L`, màn hình chờ) qua telemetry IPC hoặc thông điệp Win32 WTS.
- `agent/core/sync_client.py`: Giao tiếp HTTPS với Server để ghép đôi thiết bị, tự làm mới JWT khi `401`, gửi heartbeat 60s, thông báo ngắt kết nối và đẩy lô sự kiện.
- `agent/core/tray_watchdog.py`: Cơ chế chống lạm dụng NT1/F5 theo dõi heartbeat của Tray UI và tự dừng giám sát ngầm nếu Tray bị tắt quá thời hạn.

### `agent/core/dns_proxy/` — DNS Proxy cục bộ `127.0.0.1:53` & SafeSearch
- `agent/core/dns_proxy/__init__.py`: Đánh dấu `dns_proxy` là package Python.
- `agent/core/dns_proxy/blocklist_loader.py`: Nạp bảng phân loại tên miền 6 nhóm từ CSV và ánh xạ cấu hình chặn mặc định theo độ tuổi.
- `agent/core/dns_proxy/dns_packet.py`: Phân tích và đóng gói bản tin DNS nhị phân theo chuẩn RFC 1035 bằng module `struct`.
- `agent/core/dns_proxy/doh_upstream.py`: Gửi truy vấn DNS thô qua DNS-over-HTTPS (RFC 8484, TLS 1.2+) để tránh xung đột Firewall.
- `agent/core/dns_proxy/domain_matcher.py`: Chuẩn hóa tên miền (eTLD+1), so khớp tên miền con và quyết định cho phép/chặn theo ưu tiên.
- `agent/core/dns_proxy/netsh_config.py`: Chọn card mạng Internet, sao lưu/khôi phục DNS an toàn và trỏ DNS Windows về `127.0.0.1` qua `netsh`.
- `agent/core/dns_proxy/policy_bridge.py`: Kết nối chính sách runtime, lịch biểu 7×48, FailMode và ghi log eTLD+1 chống trùng cho DNS Proxy.
- `agent/core/dns_proxy/safesearch.py`: Ép buộc SafeSearch (Google, YouTube, Bing, DuckDuckGo) qua CNAME+A và trả NODATA cho AAAA/HTTPS.
- `agent/core/dns_proxy/server.py`: Máy chủ UDP DNS Proxy đa luồng thực thi thứ tự ưu tiên NT6, DoH, khóa máy, SafeSearch, luật và cache.
- `agent/core/dns_proxy/sinkhole.py`: Tạo phản hồi `NXDOMAIN` để chặn tên miền và đẩy thông báo minh bạch NT4 có debounce 15 giây.
- `agent/core/dns_proxy/upstream_resolver.py`: Chuyển tiếp truy vấn DNS hợp lệ ra upstream UDP/TCP hoặc DoH kèm bộ nhớ đệm LRU an toàn luồng.
- `agent/core/dns_proxy/worker.py`: Điều phối vòng đời `DNSProxyServer` cùng cơ chế chuyển hướng và khôi phục DNS card mạng khi tắt/sự cố.

### `agent/core/firewall/` — Chống lách luật Firewall, DoH/DoT, Hosts & VPN
- `agent/core/firewall/__init__.py`: Đánh dấu `firewall` là package Python.
- `agent/core/firewall/dns_lockdown.py`: Khóa cổng DNS `53` chiều đi trên Firewall, tắt DoH trình duyệt qua Registry và gắn DoH upstream.
- `agent/core/firewall/doh_domain_hook.py`: Nhận diện và chèn các tên miền bootstrap DoH công cộng vào danh sách chặn của DNS Proxy.
- `agent/core/firewall/doh_dot_block.py`: Tạo và quản lý các rule Windows Firewall chặn DoT (`TCP/853`) và IP bootstrap DoH (`TCP/UDP 443`).
- `agent/core/firewall/hosts_guard.py`: Theo dõi mã băm SHA-256 và phát hiện các bản ghi ghi đè tên miền tĩnh trong tệp `hosts` Windows.
- `agent/core/firewall/rule_manager.py`: Quản lý rule Windows Firewall mang tiền tố `OpenGuardKids_` lũy đẳng và hỗ trợ rollback giao dịch.
- `agent/core/firewall/vpn_proxy_detect.py`: Quét phát hiện card VPN/tiến trình proxy minh bạch và đọc nhật ký gói tin bị chặn từ `pfirewall.log`.

### `agent/service/` — Điều phối Runtime & Windows Service
- `agent/service/__init__.py`: Đánh dấu `agent.service` là package Python.
- `agent/service/agent_runtime.py`: Bộ điều phối vòng đời trung tâm của Agent kết nối IPC, mạng, đồng bộ sự kiện và các worker thực thi.
- `agent/service/install_service.py`: Cài đặt, cấu hình khôi phục tự động SCM và gỡ bỏ Windows Service `OGKAgent`.
- `agent/service/windows_service.py`: Điểm khởi chạy Windows Service `OGKAgent` qua `pywin32`, giới hạn tự khởi động lại và chế độ console.

### `agent/shared_utils/` — Tiện ích dùng chung đồng bộ bản sao với Server
- `agent/shared_utils/__init__.py`: Đánh dấu package và re-export các hàm lịch tuần `schedule_utils`.
- `agent/shared_utils/app_names.py`: Ánh xạ tên `.exe` sang tên thân thiện, đọc Windows PE `FileDescription`/`ProductName` và fallback tên đẹp.
- `agent/shared_utils/policy_history.py`: So sánh 2 phiên bản Policy sinh câu tóm tắt tiếng Việt cho trang `/transparency`.
- `agent/shared_utils/request_limits.py`: Tính số lượt xin thêm 15 phút tối đa còn lại trước `24:00` cho endpoint `/request-extra-time` của IPC.
- `agent/shared_utils/schedule_utils.py`: Kiểm tra slot lịch tuần 7×48 (`WEEKLY_SLOTS = 336`) mỗi `1s` trong `ScreenTimeCounter` và `DNSPolicyBridge`.

### `agent/tray/` — Giao diện khay hệ thống (Session 1)
- `agent/tray/__init__.py`: Đánh dấu `agent.tray` là package Python.
- `agent/tray/icon.ico`: Biểu tượng khiên của ứng dụng trên khay hệ thống Windows.
- `agent/tray/ipc_client.py`: Client HTTP loopback giúp Tray UI trong User Session giao tiếp với Service ở Session 0.
- `agent/tray/kid_text.py`: Biến dữ liệu kỹ thuật thành câu tiếng Việt gần gũi, gắn emoji và kết xuất trang HTML `/transparency`.
- `agent/tray/notification_poller.py`: Luồng nền định kỳ thăm dò endpoint `/notifications` và kích hoạt hiển thị cảnh báo NT4 cho trẻ.
- `agent/tray/popup_ui.py`: Định dạng thông báo NT4 và hiển thị Toast pop-up, hộp thoại báo chặn nhầm, chẩn đoán mạng và Mini Dashboard.
- `agent/tray/tray_app.py`: Ứng dụng khay hệ thống `pystray` trong User Session gửi telemetry, cập nhật icon/tooltip và khóa màn hình (`LockWorkStation`).

### `deploy/`, `flow/`, `scripts/` & `tests/`
- `deploy/openguard_kids_setup.iss`: Script Inno Setup tạo trình cài đặt Windows Wizard cho Agent.
- `flow/01.md`: Ghi chú quy trình build spec, chạy Windows Service và kiểm tra Event Viewer (`eventvwr.msc`).
- `scripts/generate_tray_icon.py`: Sinh file `agent/tray/icon.ico` cho ứng dụng khay hệ thống.
- `tests/`: Bộ kiểm thử tự động (`packaging/` và `test_*.py`) kiểm chứng toàn bộ module Agent.

---

## 3. Cấu trúc Gói cài đặt OGK Setup (`OpenGuardKids-Agent-Setup.zip`)

Bộ cài đặt đóng gói sẵn tải từ Web Dashboard (`GET /enroll/agent-bundle`), giải nén trực tiếp trên máy trẻ:

```text
OpenGuardKids-Agent-Setup/
├── certs/
│   ├── ca.crt
│   └── server.crt
├── agent_bootstrap.json
├── OGKAgent.exe
├── OGKAgentTray.exe
├── README_INSTALL.txt
├── run_hidden.vbs
├── setup.bat
├── start_hidden.bat
└── uninstall.bat
```

- `certs/ca.crt`: Chứng chỉ Root CA của Server dùng để xác thực chuỗi tin cậy TLS 1.2+.
- `certs/server.crt`: Chứng chỉ TLS của Server dùng cho kiểm tra Certificate Pinning (SHA-256).
- `agent_bootstrap.json`: Tệp JSON chứa `server_host` và `server_port` mục tiêu khi kết nối lần đầu.
- `OGKAgent.exe`: Tệp thực thi chính của Agent (đảm nhiệm `--enroll`, `--setup-acl`, `--install`, `--uninstall` và chạy Windows Service `OGKAgent`).
- `OGKAgentTray.exe`: Ứng dụng khay hệ thống (System Tray UI) chạy trong phiên người dùng để hiển thị trạng thái, thông báo NT4, gửi telemetry (`Win + L`) và khóa màn hình.
- `README_INSTALL.txt`: Hướng dẫn ngắn các bước giải nén, cài đặt (`setup.bat`) và gỡ cài đặt (`uninstall.bat`).
- `run_hidden.vbs`: Script VBScript hỗ trợ chạy ẩn `OGKAgent.exe` không hiện cửa sổ đen (fallback khi không dùng `OGKAgentTray.exe`).
- `setup.bat`: Script cài đặt 1 chạm (Run as administrator): dừng bản cũ → nhập mã ghép đôi 8 ký tự → siết quyền NTFS (`--setup-acl`) → cài Windows Service `OGKAgent` (`--install`) → đăng ký tự chạy và bật `OGKAgentTray.exe`.
- `start_hidden.bat`: Script bật lại nhanh dịch vụ `OGKAgent` và `OGKAgentTray.exe` ở chế độ chạy ngầm mà không cần ghép đôi lại.
- `uninstall.bat`: Script gỡ bỏ sạch sẽ (Run as administrator): dừng `OGKAgentTray.exe`, gỡ Windows Service `OGKAgent` (`--uninstall`) và xóa cấu hình tự khởi động khỏi Registry/Task Scheduler.

