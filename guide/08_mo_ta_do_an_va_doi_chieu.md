# 08 — Mô tả Đồ án & Đối chiếu Nghiệm thu (`OpenGuard Kids`)

> **Điều hướng nhanh:** [00 Cấu trúc](./00_cau_truc_thu_muc.md) · [01 Khởi chạy](./01_huong_dan_chay_du_an.md) · [02 Tính năng & Flow](./02_tong_hop_tinh_nang_va_flow.md) · [03 Kiểm thử](./03_huong_dan_test_tinh_nang.md) · [04 Chứng chỉ TLS & Ed25519](./04_cert.md) · [05 Test Alert](./05_test_alert.md) · [06 Phân chia API](./06_phan_chia_api_web_va_agent.md) · [07 Mindmap & Sequence](./07_mindmap_luong_tinh_nang.md) · **08 Đối chiếu đề bài** · [09 Quay clip Demo](./09_huong_dan_quay_clip_demo.md) · [Chi tiết từng module](./cau_truc_thu_muc/giai_thich_chi_tiet_tung_module.md)

## XÂY DỰNG ỨNG DỤNG HỖ TRỢ QUẢN LÝ VIỆC SỬ DỤNG MÁY TÍNH CỦA TRẺ EM

*'Công cụ đồng hành, không phải phần mềm theo dõi lén'*

| Hạng mục | Nội dung |
|---|---|
| Hình thức | Đồ án môn học theo nhóm — 03 sinh viên/nhóm |
| Thời lượng | 07 tuần |
| Nền tảng | Agent trên Windows 10/11 (x64) |
| Công nghệ | Python 3.11+ · FastAPI · SQLite · SQLAlchemy · Uvicorn · pywin32/psutil · React 19 + Vite 6 |
| Trọng tâm đánh giá | Kỹ thuật lập trình hệ thống và mạng |
| Hình thức chấm | Sản phẩm + báo cáo và vấn đáp cá nhân |

---

## 1. Triết lý thiết kế bắt buộc: minh bạch với trẻ

| # | Nguyên tắc | Biểu hiện bắt buộc trong sản phẩm |
|---|---|---|
| NT1 | Trẻ biết mình đang được hỗ trợ | Biểu tượng khay hệ thống luôn hiển thị khi agent chạy; thông báo khi agent khởi động. |
| NT2 | Tối thiểu dữ liệu | Chỉ thu thập siêu dữ liệu sử dụng: tên ứng dụng, tên miền, thời lượng, dấu thời gian. [Không lưu URL đầy đủ, tiêu đề cửa sổ, nội dung gõ phím, ảnh chụp màn hình.] |
| NT3 | Trẻ có tiếng nói | Nút 'Xin thêm giờ' và 'Con nghĩ trang này bị chặn nhầm' gửi yêu cầu tới phụ huynh; mọi yêu cầu được ghi nhận và có phản hồi. |
| NT4 | Mọi hành động phải giải thích được | Khi chặn ứng dụng hoặc trang web, hiển thị lý do và ai đặt ra luật đó; không im lặng hoặc giả vờ lỗi mạng. |
| NT5 | Minh bạch hai chiều | Trẻ được xem cùng bộ báo cáo mà phụ huynh xem (giao diện thân thiện) và xem được nhật ký thay đổi luật của phụ huynh. |
| NT6 | An toàn có ưu tiên tuyệt đối | Danh sách miễn chặn vĩnh viễn: cổng thông tin trường học, Tổng đài quốc gia bảo vệ trẻ em 111, dịch vụ cứu hộ khẩn cấp. Việc khóa máy không bao giờ chặn cuộc gọi khẩn cấp của hệ điều hành... |

**DANH MỤC CẤM** Không hiện thực: (1) đọc nội dung tin nhắn, email, tài liệu; (2) ẩn tiến trình, ẩn dịch vụ, kỹ thuật rootkit hoặc chống gỡ theo kiểu mã độc; (3) gửi dữ liệu tới dịch vụ bên thứ ba; (4) thử nghiệm trên trẻ em thật hoặc trên máy của người khác mà không có sự đồng ý.

---

## 2. Kiến trúc hệ thống

### 2.1. Sơ đồ tổng thể

```text
   MÁY CỦA TRẺ (Windows 10/11)                    MÁY CHỦ (LAN hoặc VPS lab)
 +---------------------------------+           +-------------------------------+
 |  OGK-Agent (Python)             |           |  OGK-Server (FastAPI)         |
 |  +---------------------------+  |  HTTPS    |  +-------------------------+  |
 |  | Windows Service (SYSTEM)  |  |  TLS1.2+  |  | /auth  /enroll  /policy |  |
 |  |  - Policy Enforcer        |<-+---------->+->| /events /commands       |  |
 |  |  - Screen-time Counter    |  | heartbeat |  | /reports /audit         |  |
 |  |  - App Controller         |  | 20s (<=60s)| +-------------------------+  |
 |  |  - DNS Proxy 127.0.0.1:53 |  |           |  |  SQLite + SQLAlchemy    |  |
 |  |  - Local cache (SQLite)   |  | WebSocket |  |  (policy, event, audit) |  |
 |  +---------------------------+  |  lenh gap |  +-------------------------+  |
 |  +---------------------------+  |   (<5s)   +---------------^---------------+
 |  | Tray UI (quyen user)      |  |                           | HTTPS
 |  |  - Dong ho con lai        |  |                  +--------+--------+
 |  |  - Nut 'Xin them gio'     |  |                  | Dashboard phu   |
 |  |  - Man hinh minh bach     |  |                  | huynh (React)   |
 |  +---------------------------+  |                  | Lich - Bao cao  |
 +---------------------------------+                  +-----------------+
        ^ HTTP loopback :17321                         Cau hinh tu xa, moi thiet bi
          (X-IPC-Token)
```

### 2.2. Thành phần và trách nhiệm

| Thành phần | Trách nhiệm chính | Ghi chú kỹ thuật & Thực tế triển khai |
|---|---|---|
| OGK-Agent — Service | Áp dụng chính sách, đếm thời gian, chặn ứng dụng, phân giải DNS có lọc, đệm sự kiện khi mất mạng | Chạy dưới `LocalSystem` (Session 0); dùng `pywin32` (`win32serviceutil`), `psutil`; cấu hình Service Recovery Options của SCM (tự bật lại tối đa 3 lần/24h). |
| OGK-Agent — Tray UI | Giao diện dành cho trẻ: thời gian còn lại, lý do bị chặn, gửi yêu cầu | Chạy trong phiên người dùng; giao tiếp với Service qua **HTTP loopback `127.0.0.1:17321`** kèm header **`X-IPC-Token`** (`acl_hardening` cấp quyền Users Read-Only cho `IPC_DIR`). |
| OGK-Server | Xác thực phụ huynh, quản lý thiết bị/trẻ, phát hành chính sách, nhận sự kiện, tổng hợp báo cáo, ghi nhật ký kiểm toán | FastAPI + Uvicorn + TLS 1.2+; SQLite chế độ WAL (`PRAGMA journal_mode=WAL`); phân trang và giới hạn tần suất (`slowapi`). |
| Dashboard phụ huynh | Cấu hình từ xa: quota, lịch tuần, danh sách ứng dụng/miền, duyệt yêu cầu, xem báo cáo | Yêu cầu đề bài cho phép Jinja2 + HTMX hoặc React nhẹ; **nhóm triển khai React 19 + Vite 6 SPA (`openguard-web`)** có giao diện đáp ứng tốt trên desktop và trình duyệt điện thoại. |
| Kho dữ liệu cục bộ | Bản sao chính sách gần nhất + hàng đợi sự kiện | SQLite (`C:\ProgramData\OpenGuardKids\data\ogk_agent.db`) và `agent_config.json` với ACL chỉ `SYSTEM`/`Administrators` toàn quyền. |

### 2.3. Vòng đời và giao thức

- **Ghép đôi (enrollment):** phụ huynh tạo mã ghép 8 ký tự có hạn `10` phút trên dashboard (bắt buộc tick đồng thuận Nghị định 13/2023); agent gửi mã kèm device fingerprint; server trả `device_id`, cặp token (`access_token` 15 phút, `refresh_token` 30 ngày) và Public Key Ed25519.
- **Nhịp tim (heartbeat):** đặc tả yêu cầu cập nhật chính sách trong vòng `≤ 60` giây; **Agent thực tế cấu hình mặc định `heartbeat_interval_sec = 20` giây** (`agent/core/config.py`) gửi trạng thái, quota đã dùng, `policy_version`, `security_flags` và nhận `pending_commands`; nếu lệch `policy_version` thì gọi `GET /policy/{device_id}`.
- **Lệnh khẩn qua WebSocket:** `lock_now`, `unlock`, `add_minutes`, `wipe_local_cache` đẩy qua `WSS /commands/ws/{device_id}` với độ trễ `< 5` giây.
- **Chế độ ngoại tuyến:** agent áp chính sách đã ký Ed25519 trong `policy_cache`, tiếp tục đếm giờ, đệm sự kiện kèm `idempotency_key`; khi có mạng đồng bộ lô 50 sự kiện mỗi `30` giây chống trùng lặp.
- **Chính sách hết hạn ngoại tuyến:** nhóm lựa chọn chiến lược **`fail-closed` sau `3` ngày (`OFFLINE_GRACE_DAYS = 3`)** ngoại tuyến (`agent/core/fail_mode.py`): giảm 50% quota ngày nhưng vẫn cho phép các tên miền giáo dục và danh sách khẩn cấp NT6.

---

## 3. Đặc tả chức năng & Bảng đối chiếu Nghiệm thu

Ký hiệu: **BẮT BUỘC** = điều kiện cần để được chấm; **NÊN CÓ** = tính vào điểm khá/giỏi; **CÓ THÌ TỐT** = điểm thưởng, không bắt buộc.

### F1. Quản lý thời gian sử dụng

| Mức | Yêu cầu | Tiêu chí nghiệm thu | Đối chiếu với tính năng đã làm |
|---|---|---|---|
| BẮT BUỘC | Hạn mức theo ngày (ví dụ 90 phút), cấu hình riêng cho ngày thường và cuối tuần | Đặt quota 3 phút, hệ thống khóa đúng hạn | **Làm một phần (đủ chức năng, nhập tay số 3):** Server/Agent/Web hỗ trợ `quota_weekday_min` & `quota_weekend_min` (`0–1440` phút) tại `PolicyContent`, `ScreenTimeCounter._get_quota_limit_sec`, `PolicyEditorPage.jsx`, và có test 3 phút (`test_f1_f2_criteria.py`). UI không làm nút preset riêng cho 3 phút mà phụ huynh nhập trực tiếp số `3`. |
| BẮT BUỘC | Lịch tuần cho phép/khóa với độ phân giải 30 phút (ma trận 7×48) | Ngoài khung giờ cho phép, máy bị khóa trong 5 giây | **Đã làm:** Chuỗi 336 slot (`7×48`) trong `app/shared_utils/schedule_utils.py` & `agent/shared_utils/schedule_utils.py`, UI lưới 7×48 tại `PolicyEditorPage.jsx`. `ScreenTimeCounter` kiểm tra lịch mỗi `1s` và Tray poll `/tray/heartbeat` mỗi `1s` rồi gọi `LockWorkStation()`. |
| BẮT BUỘC | Đếm thời gian sử dụng thực: không tính khi máy khóa hoặc không có thao tác quá 5 phút | Sai số ≤ ±30 giây trên mỗi giờ so với đồng hồ bấm tay | **Đã làm:** Loại trừ lúc khóa màn hình (`SessionLockMonitor` WTS lock/unlock + Tray telemetry) và khi không có thao tác quá 5 phút (`idle_detector.py` đặt `IDLE_THRESHOLD_SEC = 300`). |
| BẮT BUỘC | Cảnh báo trước 10, 5 và 1 phút; có khoảng ân hạn 60 giây để trẻ lưu bài | Quan sát được trong demo D1 | **Đã làm:** `screen_time.py` cấu hình `WARNING_MARKS_MIN = [10, 5, 1]` và `GRACE_PERIOD_SEC = 60`, đẩy thông báo qua Tray trước khi `_emit_lock("quota_exceeded")`. |
| BẮT BUỘC | Chống chỉnh đồng hồ hệ thống để kéo dài thời gian | Lùi đồng hồ 3 giờ: quota không được tăng, sự kiện bị ghi nhận | **Đã làm:** `clock_guard.py` (`ClockGuard`) dùng `GetTickCount64`/`time.monotonic` (ngưỡng lệch `120s`), phát hiện cả chỉnh giờ khi đang chạy lẫn qua reboot, ghi sự kiện `quota_warning` (`clock_tamper:...`) và gửi cờ an ninh `clock_tamper_detected` lên dashboard phụ huynh. |
| NÊN CÓ | Ngân sách theo nhóm ứng dụng (ví dụ: học tập không giới hạn, trò chơi 45 phút) | Hai bộ đếm độc lập hoạt động đúng | **Đã làm:** Backend, Agent & Web UI (`PolicyEditorPage.jsx`) đều hỗ trợ `group_quotas_min` (`study`, `game`, `entertainment`, `other`). `ScreenTimeCounter` đếm độc lập theo nhóm, nhóm `study` không giới hạn sẽ được miễn trừ khỏi tổng quota ngày, và `AppController` tự chặn app khi hết quota nhóm. |
| CÓ THÌ TỐT | Cơ chế thưởng giờ khi hoàn thành nhiệm vụ do phụ huynh giao | — | **Đã làm:** Model `RewardTask`, router `/rewards` (`rewards.py`), UI `RewardsPage.jsx` cho cả `parent` (giao nhiệm vụ, duyệt/từ chối, xóa) và `child-view` (đánh dấu hoàn thành); khi phụ huynh duyệt, hệ thống tự đẩy `add_minutes` qua WebSocket xuống Agent và ghi `EventType.override_granted` + `AuditLog`. |

### F2. Lọc và kiểm soát ứng dụng/website theo độ tuổi

| Mức | Yêu cầu | Tiêu chí nghiệm thu | Đối chiếu với tính năng đã làm |
|---|---|---|---|
| BẮT BUỘC | Kiểm soát ứng dụng theo danh sách cho phép/chặn, đối chiếu tên tiến trình kèm mã băm SHA-256 của tệp thực thi | Đổi tên `notepad.exe` thành `game.exe` vẫn bị nhận diện đúng | **Đã làm:** Backend (`AppRule` hỗ trợ `match_type: name/path/hash`, `blacklist/whitelist`), Agent (`app_controller.py` tính SHA-256 kèm LRU cache 1024 mục, ưu tiên `hash > path > name`) và Web UI (`PolicyEditorPage.jsx`) đều hỗ trợ chọn chế độ `blacklist`/`whitelist` và thêm/xóa luật `allow`/`block` theo `name`, `path`, `hash` SHA-256. |
| BẮT BUỘC | Khi chặn: kết thúc tiến trình và hiển thị cửa sổ giải thích lý do, không im lặng | Quan sát trong demo | **Đã làm:** `AppController.enforce_once()` gọi `terminate_process()`, đẩy thông báo `blocked_app` kèm lý do và người đặt luật; `NotificationPoller` + `popup_ui.py` hiển thị popup Tkinter giải thích rõ ràng (NT4). |
| BẮT BUỘC | Lọc website bằng DNS proxy cục bộ tại 127.0.0.1:53, hỗ trợ chặn theo tên miền và toàn bộ tên miền con | Chặn ≥ 95% trong bộ 50 tên miền kiểm thử; 0 dương tính giả trên 20 tên miền giáo dục | **Đã làm:** `DNSProxyServer` lắng nghe `127.0.0.1:53` (và `[::1]:53`), `netsh_config.py` đổi/khôi phục DNS hệ thống, `DomainMatcher` lập chỉ mục tra cứu nhanh $O(\text{labels})$ khớp chính xác và mọi subdomain (`q == r or q.endswith("." + r)`), trả `NXDOMAIN` và hiện popup NT4. |
| BẮT BUỘC | Hạ tầng phân loại theo 6 nhóm: giáo dục, giải trí, mạng xã hội, trò chơi, không phù hợp lứa tuổi, chưa phân loại — có chính sách mặc định cho trẻ 6–11 tuổi | Bảng phân loại nộp kèm, tối thiểu 200 mục | **Đã làm:** Đủ 6 nhóm (`education`, `entertainment`, `social_media`, `gaming`, `inappropriate`, `uncategorized`), có preset mặc định cho nhóm `6-11`, và file `openguard-server/data/domain_categories.csv` có **219 mục** (vượt mức tối thiểu 200, kiểm tra qua `scripts/validate_domain_categories.py`). |
| BẮT BUỘC | Cưỡng chế SafeSearch của công cụ tìm kiếm bằng bản ghi DNS (ví dụ ánh xạ sang forcesafesearch) | Kiểm chứng bằng `nslookup` và bằng trình duyệt | **Đã làm:** `safesearch.py` ép `CNAME + A` sang `forcesafesearch.google.com`, `restrictmoderate.youtube.com`, `strict.bing.com`, `safe.duckduckgo.com` và trả `NODATA` cho `AAAA`/`HTTPS` để tránh bypass qua IPv6/HTTP3. |

**Quy định về dữ liệu kiểm thử:** bộ 50 tên miền phải dùng địa chỉ công khai, an toàn (ví dụ các miền example, miền của trường học, báo điện tử). Tuyệt đối không sử dụng, truy cập hay đính kèm tên miền có nội dung người lớn để 'thử nghiệm'. Nhóm nào nộp danh sách như vậy sẽ bị trừ điểm.

### F3. Ghi nhận và báo cáo hoạt động (minh bạch)

- BẮT BUỘC — Lược đồ sự kiện chỉ gồm: `ts`, `device_id`, `child_id`, `type`, `subject`, `duration_sec`, `policy_id`. Trong đó `type` thuộc `{app_start, app_stop, domain_query, blocked_app, blocked_domain, quota_warning, locked, unlock_request, override_granted}`. Trường `subject` là tên ứng dụng hoặc tên miền cấp hai, không phải URL đầy đủ.
  - **Đối chiếu:** **Đã làm.** Model `Event` (`app/models/event.py`) và schema `EventItem` (`app/schemas/event.py`) có đúng 7 trường nghiệp vụ + `idempotency_key`, đủ đúng 9 `EventType` theo spec, kèm validator cấm URL đầy đủ/path/query/fragment. Agent (`screen_time.py`) gửi toàn bộ cảnh báo hết nhóm/chỉnh giờ qua `quota_warning` hợp lệ với Server.
- BẮT BUỘC — Dashboard phụ huynh: biểu đồ thời lượng theo ngày và theo tuần, top 10 ứng dụng, top 10 tên miền, số lần bị chặn, danh sách yêu cầu của trẻ.
  - **Đối chiếu:** **Đã làm.** API `app/routers/reports.py` (`/daily`, `/weekly`, `/top-apps`, `/top-domains`, `/blocked`, `/activity-slots`), `report_service.py` (tổng hợp đơn truy vấn qua `get_daily_report()`) và `app/routers/requests.py`; giao diện `ReportsPage.jsx` + `UsageBarChart.jsx` + `RequestsPage.jsx` hiển thị đầy đủ biểu đồ ngày/tuần, top 10 app/domain, số lần chặn và duyệt yêu cầu.
- BẮT BUỘC — Màn hình 'Hôm nay em đã dùng gì' cho trẻ, hiển thị cùng dữ liệu bằng ngôn ngữ đơn giản và hình ảnh minh họa.
  - **Đối chiếu:** **Đã làm.** Có cả trên Agent (`popup_ui.py` cửa sổ *"Hôm nay em đã dùng gì?"* + trang `/transparency` trong `kid_text.py`) và trên Web (`KidTodayCard.jsx` trong `ReportsPage.jsx` dùng chung API `/reports/...`).
- BẮT BUỘC — Thời hạn lưu trữ 90 ngày, có tác vụ tự động xóa; nút 'Xóa toàn bộ dữ liệu của con tôi' xóa đồng thời trên server và trong bộ đệm của agent.
  - **Đối chiếu:** **Đã làm.** `retention_service.py` (`DEFAULT_RETENTION_DAYS = 90`, chạy định kỳ mỗi 24h trong `main.py`); nút xóa tại `ReportsPage.jsx` gọi `POST /privacy/{child_id}/delete-all` (`app/routers/privacy.py`) xóa DB server và đẩy lệnh `wipe_local_cache` xuống `ogk_agent.db`.
- BẮT BUỘC — Tệp `PRIVACY.md` dạng bảng: mỗi trường dữ liệu ↔ mục đích ↔ thời hạn lưu ↔ ai xem được. Trường nào không giải thích được mục đích thì phải loại khỏi lược đồ.
  - **Đối chiếu:** **Đã làm.** File [PRIVACY.md](../PRIVACY.md) trình bày đầy đủ dạng bảng cho toàn bộ bảng Server DB, SQLite cục bộ và dữ liệu RAM (được kiểm tra tự động qua `tests/test_ogk013_privacy_doc.py`).

### F4. Agent, bảng điều khiển và cấu hình từ xa

- BẮT BUỘC — Mô hình dữ liệu hỗ trợ 1 phụ huynh : n trẻ : m thiết bị.
  - **Đối chiếu:** **Đã làm.** Quan hệ `Parent` → `Child` (`parent_id`) → `Device` (`child_id`) trong `app/models/`.
- BẮT BUỘC — Thay đổi chính sách trên dashboard có hiệu lực trên máy trẻ trong vòng 60 giây; lệnh khẩn (khóa ngay, cộng giờ) trong vòng 5 giây.
  - **Đối chiếu:** **Đã làm.** Heartbeat Agent mặc định `20s` (`< 60s`), tự pull `GET /policy/{device_id}` khi lệch version; lệnh khẩn (`lock_now`, `unlock`, `add_minutes`, `wipe_local_cache`) đẩy tức thời qua WebSocket (`/commands/ws/{device_id}`, `ws_manager.py`, `command_listener.py`).
- BẮT BUỘC — Chính sách có đánh số phiên bản và ký hiệu toàn vẹn (HMAC hoặc chữ ký) để agent từ chối chính sách bị sửa đổi.
  - **Đối chiếu:** **Đã làm.** Versioning tăng dần theo thiết bị (`policy_service.py`); dùng chữ ký số **Ed25519** (`crypto.py:sign_ed25519`, Agent kiểm chứng bằng Public Key trong `policy_enforcer.py`, từ chối nếu sai chữ ký).
- BẮT BUỘC — Nhật ký kiểm toán mọi thay đổi: ai, lúc nào, từ địa chỉ IP nào, giá trị cũ và mới. Trẻ được quyền xem nhật ký này (nguyên tắc NT5).
  - **Đối chiếu:** **Đã làm.** `AuditLog` (`app/models/audit.py`) ghi đủ `actor_role`, `action`, `ip_address`, `old_value`, `new_value`, `created_at`; `GET /audit` và bảng `AuditPage.jsx` hiển thị đầy đủ cả cột **Giá trị cũ** và **Giá trị mới** cho cả `parent` và `child-view` (trẻ đăng nhập bằng mã 8 ký tự `/auth/child-login` hoặc xem qua Agent Tray `/transparency`).

### F5. Bảo mật và quyền riêng tư

| Hạng mục | Yêu cầu tối thiểu | Đối chiếu với tính năng đã làm |
|---|---|---|
| Xác thực phụ huynh | Băm mật khẩu bằng Argon2id hoặc scrypt (passlib); tối thiểu 10 ký tự; khóa tạm 15 phút sau 5 lần sai; giới hạn tần suất theo IP. TOTP hai yếu tố là điểm cộng. | **Đã làm:** Argon2id (`security.py`), mật khẩu tối thiểu 10 ký tự (`RegisterRequest` + `AdminPage.jsx`), khóa 15 phút sau 5 lần sai (`auth.py`), IP rate limit bằng SlowAPI (`rate_limit.py`), và **TOTP 2FA** (`pyotp`, mã hóa secret AES-256-GCM, QR SVG, 8 backup codes 1 lần, `/auth/totp/*` & `/auth/login/totp` + `TotpCard.jsx`). |
| Phiên làm việc | Cookie HttpOnly, Secure, SameSite=Lax; hạn phiên 12 giờ; đăng xuất hủy phiên phía máy chủ; chống CSRF cho mọi thao tác ghi. | **Đã làm:** Cookie `HttpOnly`, `Secure`, `SameSite=Lax`, `max_age=12h` (`auth.py`), bảng `sessions` thu hồi khi `/auth/logout`, chống CSRF bằng `URLSafeTimedSerializer` + header `X-CSRF-Token` (`app/core/csrf.py`). |
| Kênh truyền | TLS 1.2+ (có thể dùng CA tự ký trong môi trường phòng lab); agent ghim chứng chỉ (certificate pinning) và từ chối kết nối khi không khớp. | **Đã làm:** Server chạy Uvicorn HTTPS (`generate_lab_certs.py`); Agent ép `TLSv1_2` và ghim SHA-256 certificate fingerprint cho cả HTTPS (`PinnedHTTPSAdapter`) và WSS (`command_listener.py`) trong `cert_pinning.py`. |
| Định danh thiết bị | Token truy cập hạn 15 phút + refresh token; gắn với `device_id`; danh sách thu hồi khi gỡ thiết bị. | **Đã làm:** JWT access token `15 phút` + refresh token băm SHA-256 lưu DB (`security.py`), gắn `device_id` (`deps.py:get_current_device`), thu hồi tức thời khi gỡ thiết bị qua `POST /enroll/revoke/{device_id}`. |
| Dữ liệu lưu trữ | Mã hóa trường nhạy cảm bằng AES-GCM; khóa lấy từ biến môi trường hoặc DPAPI, không hardcode; băm bí mật thiết bị. | **Đã làm:** Server mã hóa `Child.name_enc` và `Device.fingerprint_enc` bằng AES-256-GCM (khóa từ env `AES_GCM_KEY_B64`, cache instance trong `crypto.py`), băm `device_secret` bằng SHA-256; Agent dùng Windows DPAPI (`secure_storage.py`) bảo vệ token (`*_enc`) trong `agent_config.json`. |
| Phân quyền | Ba vai trò: `parent`, `child-view`, `admin`. Bắt buộc kiểm tra quyền sở hữu ở tầng truy vấn để chống IDOR (không chỉ ẩn nút trên giao diện). | **Đã làm:** Tách 3 vai trò `parent`, `child-view`, `admin` ở backend: phụ huynh tạo mã 8 ký tự (`/auth/child-view-code`) để trẻ đăng nhập phiên `child-view` thật (`/auth/child-login`, hỗ trợ trực tiếp trên `LoginPage.jsx`); tầng truy vấn kiểm tra sở hữu qua `helpers.py:get_owned_child` / `get_owned_device` (`404` cho `parent` khác) và ép `viewer.child_id` cho `child-view` trên `reports.py`, `audit_service.py`, `dashboard.py`, `rewards.py` (`403` nếu truy cập chéo). |
| Đặc quyền cục bộ | Tài khoản của trẻ không thuộc nhóm Administrators; thư mục cấu hình của agent đặt ACL chỉ SYSTEM và Administrators được ghi. | **Đã làm:** `acl_hardening.py` dùng `win32security` thiết lập Protected DACL trên `C:\ProgramData\OpenGuardKids\data` chỉ cho `SYSTEM` & `Administrators` toàn quyền, chặn `Users`; Service còn kiểm tra quyền admin của tài khoản trẻ để cảnh báo phụ huynh (`child_account_is_admin`). |
| Chống lạm dụng | Sản phẩm không được có chế độ ẩn. Nếu không thể hiển thị biểu tượng, agent phải tự dừng. Tài liệu phải nêu rõ phạm vi sử dụng hợp pháp. | **Đã làm:** Không có chế độ ẩn, Tray luôn hiển thị (`tray_app.py`), `TrayWatchdog` (`tray_watchdog.py`) tự dừng enforcement (`stop_enforcement_only`) nếu mất heartbeat Tray quá 30s; `PRIVACY.md` nêu rõ phạm vi sử dụng hợp pháp. |

---

## Phụ lục. Bộ dữ liệu kiểm thử gợi ý

| Nhóm | Số lượng | Nguyên tắc chọn |
|---|---|---|
| Giáo dục | 20 | Cổng thông tin trường học, thư viện số, từ điển, nền tảng học trực tuyến — dùng để kiểm tra dương tính giả |
| Giải trí phù hợp lứa tuổi | 10 | Kênh video thiếu nhi, trang truyện tranh giáo dục |
| Mạng xã hội | 8 | Kiểm tra chính sách mặc định cho nhóm 6–11 tuổi |
| Trò chơi trực tuyến | 7 | Kiểm tra ngân sách thời gian theo nhóm ứng dụng |
| Điểm cuối DoH | 5 | Kiểm tra khả năng phát hiện và xử lý DNS-over-HTTPS |
| Tên miền mô phỏng cần chặn | 10 | Bắt buộc dùng tên miền thử nghiệm trung tính hoặc miền do nhóm tự đăng ký; tuyệt đối không dùng nội dung người lớn thật |

---

> **Bước tiếp theo:** Xem kịch bản quay minh chứng toàn bộ bảng đối chiếu trên tại [09 — Hướng dẫn Quay Clip Demo](./09_huong_dan_quay_clip_demo.md).
