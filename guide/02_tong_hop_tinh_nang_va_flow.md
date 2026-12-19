# 02 — Tổng hợp Tính năng & Luồng Hoạt động

> **Điều hướng nhanh:** [00 Cấu trúc](./00_cau_truc_thu_muc.md) · [01 Khởi chạy](./01_huong_dan_chay_du_an.md) · **02 Tính năng & Flow** · [03 Kiểm thử](./03_huong_dan_test_tinh_nang.md) · [04 Chứng chỉ TLS & Ed25519](./04_cert.md) · [05 Test Alert](./05_test_alert.md) · [06 Phân chia API](./06_phan_chia_api_web_va_agent.md) · [07 Mindmap & Sequence](./07_mindmap_luong_tinh_nang.md) · [08 Đối chiếu đề bài](./08_mo_ta_do_an_va_doi_chieu.md) · [09 Quay clip Demo](./09_huong_dan_quay_clip_demo.md) · [Chi tiết từng module](./cau_truc_thu_muc/giai_thich_chi_tiet_tung_module.md)

Tài liệu mô tả dễ hiểu **7 nhóm tính năng chính** của **OpenGuard Kids** và cách dữ liệu luân chuyển xuyên suốt từ giao diện Web phụ huynh đến Windows Agent trên máy tính của trẻ.

```mermaid
flowchart LR
    Web["Web Phụ huynh (:5173)"] -- "HTTPS + Cookie/CSRF" --> Server["Máy chủ FastAPI (:8443)"]
    Server <-- "WebSocket Lệnh khẩn (<5s) & Đồng bộ" --> Svc["Dịch vụ nền OGKAgent (Session 0)"]
    Svc <-- "IPC Loopback :17321 (X-IPC-Token)" --> Tray["Khay hệ thống OGKAgentTray (Session 1)"]
    Svc --> OS["DNS Proxy :53 · Chặn app · Firewall"]
    Tray --> Lock["Khóa màn hình & Popup minh bạch NT4"]
```

---

## Tóm tắt nhanh 7 nhóm tính năng

| # | Tính năng | Giải quyết vấn đề gì? |
|---|---|---|
| **1** | **Đăng nhập & Phân quyền** | Bảo vệ tài khoản cha mẹ (Argon2id + 2FA), chống dò mật khẩu và có phiên `child-view` cho trẻ tự xem minh bạch |
| **2** | **Cài đặt 1 chạm & Luật ký số** | Tải `.zip` cài nhanh không cần Python; ghép đôi an toàn (TLS Pinning + DPAPI); mọi policy đều ký Ed25519 |
| **3** | **Quản lý giờ dùng & Chống tua giờ** | Đếm đúng thời gian trẻ ngồi máy, dừng khi `Win + L` / rời máy, miễn trừ giờ học và chống chỉnh lùi đồng hồ |
| **4** | **Chặn ứng dụng thông minh** | Nhận diện đúng app bằng SHA-256 dù trẻ đổi tên `.exe`, áp dụng ngân sách nhóm và luôn báo rõ lý do bị chặn |
| **5** | **Lọc web & Chống lách luật mạng** | Chặn web xấu tầng DNS, ép SafeSearch, luôn mở trang khẩn cấp NT6 và khóa VPN/DoT/DoH/file `hosts` |
| **6** | **Điều khiển tức thì & Cảnh báo** | Khóa/mở máy hoặc cộng giờ `< 5s`, duyệt đơn xin thêm giờ / báo chặn nhầm và báo động khi dịch vụ bị tắt |
| **7** | **Báo cáo & Quyền riêng tư** | Chỉ ghi tên app/tên miền cấp 2 (không đọc tin nhắn hay URL chi tiết), hỗ trợ xóa sạch dữ liệu tức thì |

---

## 1. Đăng nhập, Bảo mật 2FA, Giữ phiên 12 tiếng & Chế độ Trẻ em

- **Ý nghĩa:** Phân tách rạch ròi 3 vai trò (`admin`, `parent`, `child-view`): chỉ cha mẹ mới được sửa luật cho con, quản trị viên chỉ quản lý tài khoản, và trẻ có thể tự xem minh bạch hoạt động của mình mà không chỉnh được luật.
- **Cách hoạt động:**
  1. Quản trị viên (`admin`) tạo tài khoản phụ huynh hoặc mở khóa tài khoản bị khóa; phụ huynh đăng nhập bằng email + mật khẩu Argon2id (tối thiểu 10 ký tự khi Admin tạo). Nếu nhập sai mật khẩu (hoặc sai OTP 2FA) `5` lần liên tiếp, hệ thống tạm khóa `15` phút (`HTTP 423`).
  2. Phụ huynh có thể bật **TOTP 2FA** (`TotpCard.jsx`): quét mã QR trên app Authenticator và lưu `8` mã khôi phục dùng 1 lần; khi đã bật 2FA, đăng nhập bắt buộc qua bước 2 xác thực OTP (`POST /auth/login/totp`).
  3. Đăng nhập thành công, trình duyệt giữ phiên qua cookie `HttpOnly` / `Secure` / `SameSite=Lax` trong `12` tiếng và mọi thao tác ghi đều kiểm tra `X-CSRF-Token`.
  4. Phụ huynh có thể bấm **Xem như Trẻ** (xem thử nhanh trên UI) hoặc bấm **Mã Trẻ em** (`POST /auth/child-view-code`) lấy mã 8 ký tự để trẻ tự đăng nhập vào phiên **`child-view` thực** (`POST /auth/child-login`). Backend kiểm tra quyền sở hữu ở tầng truy vấn (`get_owned_child`, chống IDOR): `child-view` chỉ xem được báo cáo, nhiệm vụ thưởng giờ và Audit Log của chính mình.
- **File chính:** `openguard-web/src/pages/LoginPage.jsx` · `openguard-web/src/components/TotpCard.jsx` · `app/routers/auth.py` · `app/routers/admin.py` · `app/core/deps.py` · `app/core/helpers.py` · `app/core/dashboard_auth.py` · `app/core/csrf.py`

---

## 2. Cài đặt 1 chạm & Bảo vệ Luật bằng Chữ ký số

- **Ý nghĩa:** Cha mẹ không cần cài Python hay cấu hình thủ công trên máy con; đồng thời trẻ không thể mở file trên máy để sửa lén luật đã ban hành.
- **Cách hoạt động:**
  1. Trên Web, cha mẹ tick xác nhận đồng ý theo Nghị định 13/2023, lấy **mã ghép đôi 8 ký tự** (hiệu lực `10` phút) và tải file `OpenGuardKids-Agent-Setup.zip` (`GET /enroll/agent-bundle`).
  2. Trên máy trẻ, chạy `setup.bat` bằng quyền Administrator và nhập mã 8 ký tự. Agent kết nối HTTPS qua `cert_pinning` (kiểm tra CA + SHA-256 `server.crt`), nhận JWT + `refresh_token` rồi mã hóa lưu bằng **Windows DPAPI** (`*_enc` trong `agent_config.json`).
  3. Mỗi khi cha mẹ lưu luật mới trên Web, máy chủ chuẩn hóa JSON tất định, ký số **Ed25519** rồi tăng số phiên bản (`version`). Agent tải về xác minh chữ ký bằng `policy_public_key_pem` mới áp dụng và từ chối mọi bản chỉnh sửa trái phép hoặc hạ version.
- **File chính:** `app/routers/enroll.py` · `app/services/policy_service.py` · `app/core/crypto.py` · `agent/core/cert_pinning.py` · `agent/core/policy_enforcer.py` · `agent/core/secure_storage.py` · `agent/core/config.py`

---

## 3. Tính giờ sử dụng, Tạm dừng `Win + L`, Ngân sách nhóm & Thưởng giờ

- **Ý nghĩa:** Đếm công bằng thời gian trẻ thực sự dùng máy, khuyến khích học tập và vẫn an toàn khi trẻ rớt mạng hoặc chỉnh lùi giờ Windows.
- **Cách hoạt động:**
  1. Cứ mỗi `1` giây kiểm tra lịch tuần `7×48` (khóa `≤ 5s` ngoài giờ) và mỗi `5` giây cộng thời gian sử dụng. Nếu trẻ khóa màn hình (**`Win + L`**) hoặc không thao tác chuột/phím từ `5` phút (`300s`) trở lên, bộ đếm tự tạm dừng.
  2. Hỗ trợ **ngân sách riêng theo nhóm ứng dụng** (`group_quotas_min` cho `study`, `game`, `entertainment`, `other`): nếu nhóm `study` (học tập) không đặt giới hạn riêng, thời gian dùng app học tập sẽ **không trừ vào tổng quota ngày**.
  3. Khi sắp hết giờ (`10`, `5`, `1` phút cuối), máy hiện thông báo nhắc nhở; hết giờ sẽ cho trẻ `60` giây ân hạn lưu bài rồi mới khóa màn hình Windows (`LockWorkStation()`).
  4. **Nhiệm vụ thưởng giờ (`RewardTask`):** phụ huynh giao nhiệm vụ trên Web (`RewardsPage.jsx`); trẻ báo hoàn thành → phụ huynh duyệt thì hệ thống tự động đẩy lệnh `add_minutes` xuống máy trẻ.
  5. Nếu trẻ chỉnh lùi đồng hồ hệ thống để gian lận, `ClockGuard` đối chiếu với `GetTickCount64()` phát hiện ngay, giữ nguyên thời gian còn lại, ghi event `quota_warning` và gửi cảnh báo an ninh `clock_tamper_detected` lên Web. Mất mạng quá `3` ngày sẽ siết `Fail-Closed` (giảm 50% quota, giữ trang học tập & NT6).
- **File chính:** `agent/core/screen_time.py` · `agent/core/idle_detector.py` · `agent/core/session_lock_monitor.py` · `agent/core/clock_guard.py` · `agent/core/fail_mode.py` · `agent/core/offline_tracker.py` · `app/routers/rewards.py`

---

## 4. Chặn Ứng dụng theo SHA-256, Đường dẫn & Whitelist

- **Ý nghĩa:** Ngăn trẻ đổi tên `game.exe` thành `word.exe` để qua mặt bộ lọc, đồng thời cho phép phụ huynh chọn chế độ chỉ cho phép theo danh sách (`Whitelist`) hoặc chặn theo danh sách (`Blacklist`).
- **Cách hoạt động:**
  1. Trên Web (`PolicyEditorPage.jsx`), phụ huynh chọn chế độ `Blacklist` hoặc `Whitelist` và thêm luật `allow`/`block` theo **Mã SHA-256 (64 hex)**, **Đường dẫn**, hoặc **Tên tiến trình `.exe`**.
  2. Agent liên tục quét tiến trình (mỗi `3` giây, dùng `_hash_cache` LRU 1024 mục để giảm I/O ổ đĩa), ưu tiên đối chiếu **Mã SHA-256 → Đường dẫn cài đặt → Tên file**, kết hợp kiểm tra ngân sách nhóm (`group_quotas_min`).
  3. Nếu ứng dụng vi phạm hoặc hết giờ nhóm, Agent tự đóng tiến trình và đẩy thông báo qua IPC để Tray UI hiện popup giải thích rõ lý do theo nguyên tắc minh bạch **NT4**.
- **File chính:** `openguard-web/src/pages/PolicyEditorPage.jsx` · `agent/core/app_controller.py` · `agent/core/foreground_app.py` · `agent/core/app_name_registry.py` · `agent/core/notifier.py`

---

## 5. Lọc Web, Ép SafeSearch & Ngăn lách luật Mạng

- **Ý nghĩa:** Chặn các trang web không phù hợp ngay từ tầng tên miền (DNS) và bịt các kẽ hở như đổi DNS thủ công, dùng DoT/DoH, sửa file `hosts` hay bật VPN.
- **Cách hoạt động:**
  1. Khi chạy, dịch vụ nền tự chuyển DNS của máy trẻ về `127.0.0.1` (cổng `53`) để mọi yêu cầu phân giải tên miền đi qua DNS Proxy nội bộ của Agent.
  2. Quy trình xử lý truy vấn DNS diễn ra theo thứ tự ưu tiên:
     - **Trang khẩn cấp NT6** (`tongdai111.vn`, `moet.gov.vn`...) → **Luôn cho phép**, kể cả lúc máy đang bị khóa.
     - **Tên miền DoH lách luật** hoặc **máy đang trong trạng thái khóa** → **Chặn ngay** (`NXDOMAIN`).
     - **Công cụ tìm kiếm** (Google, YouTube, Bing, DuckDuckGo) → **Ép bật SafeSearch** (CNAME an toàn + chặn `AAAA`/`HTTPS` NODATA).
     - **Danh sách cho phép / chặn** (`DomainMatcher` đã đánh index) theo 6 nhóm chủ đề và tùy chỉnh của cha mẹ → Chặn thì trả `NXDOMAIN` qua `DomainSinkhole` và hiện popup NT4.
  3. Tường lửa Windows (`OpenGuardKids_*`) đồng thời khóa DNS cổng `53` đi ra ngoài, chặn DNS mã hóa (`DoT 853`, `DoH`), canh chừng file `hosts` và phát hiện khi trẻ bật VPN/proxy (`vpn_proxy_detect.py`).
- **File chính:** `agent/core/dns_proxy/server.py` · `agent/core/dns_proxy/domain_matcher.py` · `agent/core/dns_proxy/safesearch.py` · `agent/core/dns_proxy/sinkhole.py` · `agent/core/safety_allowlist.py` · `agent/core/firewall/dns_lockdown.py` · `agent/core/firewall/doh_dot_block.py` · `agent/core/firewall/hosts_guard.py` · `agent/core/firewall/vpn_proxy_detect.py`

---

## 6. Điều khiển từ xa `< 5s`, Xin thêm giờ & Báo động Tắt dịch vụ

- **Ý nghĩa:** Cha mẹ can thiệp tức thì khi cần và nhận cảnh báo ngay nếu trên máy trẻ có ai đó cố tình tắt dịch vụ bảo vệ hoặc dùng quyền Administrator.
- **Cách hoạt động:**
  1. Cha mẹ bấm **Khóa ngay**, **Mở khóa** hoặc **+15 phút** trên Web → lệnh đi qua kênh WebSocket (`ConnectionManager` có hàng đợi offline tối đa `100` lệnh/thiết bị) xuống thẳng máy trẻ trong vài giây.
  2. Khi bấm **Mở khóa**, máy chủ mặc định cộng thêm `5` phút (`UNLOCK_DEFAULT_EXTRA_MINUTES=5` trong `.env`) để trẻ vào máy dùng được ngay mà không bị khóa lại ngay lập tức nếu trước đó vừa hết giờ.
  3. Từ icon dưới khay hệ thống (`OGKAgentTray`), trẻ có thể bấm **Xin thêm giờ** hoặc **Báo chặn nhầm** gửi qua IPC (`127.0.0.1:17321`) về Server cho cha mẹ duyệt; khi duyệt tự động cộng giờ hoặc thêm tên miền vào Whitelist.
  4. Nếu dịch vụ `OGKAgent` bị dừng từ Windows Services (`service_manager_stop`), bị kill quá `3` lần liên tiếp (`max_restarts_exceeded`), tài khoản Windows của trẻ có quyền Administrators (`child_account_is_admin`), hoặc phát hiện chỉnh đồng hồ (`clock_tamper_detected`), Agent báo động ngay lên Web để phụ huynh xử lý.
- **File chính:** `app/routers/commands.py` · `app/core/ws_manager.py` · `app/routers/policy.py` · `app/routers/requests.py` · `agent/core/command_listener.py` · `agent/core/ipc_server.py` · `agent/service/windows_service.py` · `agent/tray/tray_app.py`

---

## 7. Báo cáo Minh bạch, Nhật ký & Xóa sạch Dữ liệu

- **Ý nghĩa:** Giúp cha mẹ nắm thói quen dùng máy của con mà vẫn tôn trọng quyền riêng tư theo Nghị định 13/2023 (không chụp màn hình, không đọc tin nhắn hay lưu URL chi tiết).
- **Cách hoạt động:**
  1. Trang **Báo cáo** hiển thị tổng thời gian dùng theo ngày/tuần (`get_daily_report()` tổng hợp 1 truy vấn SQL), heatmap 15 phút, top ứng dụng (đã ánh xạ tên thân thiện từ `app_display_names`) và top tên miền cấp 2 (ví dụ `youtube.com`).
  2. Mọi thao tác như thêm bé, sửa luật, khóa máy, thưởng giờ, bật/tắt 2FA đều ghi vào **Audit Log** chỉ đọc (hiển thị cả **Giá trị cũ** và **Giá trị mới**) để cả cha mẹ và trẻ cùng đối chiếu minh bạch.
  3. Khi cha mẹ bấm **"Xóa toàn bộ dữ liệu"**, máy chủ xóa sạch lịch sử sự kiện, yêu cầu, nhiệm vụ, cảnh báo, tên app của trẻ và gửi lệnh `wipe_local_cache` xuống dọn sạch bộ đệm `ogk_agent.db` trên máy trẻ (dữ liệu cũ quá `90` ngày cũng tự động được dọn định kỳ).
- **File chính:** `app/routers/reports.py` · `app/services/report_service.py` · `app/routers/audit.py` · `app/routers/privacy.py` · `app/services/retention_service.py`

---

> **Xem chi tiết luồng hàm & sơ đồ tuần tự:** [07 — Mindmap & Sequence Flow](./07_mindmap_luong_tinh_nang.md) · **Kiểm thử từng tính năng:** [03 — Hướng dẫn Kiểm thử](./03_huong_dan_test_tinh_nang.md)
