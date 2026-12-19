# Đề cương Báo cáo Kỹ thuật — OpenGuard Kids (OGK-089)

## Chương 1. Tổng quan, Mục tiêu & Phạm vi Pháp lý
1.1. Đặt vấn đề: bảo vệ trẻ em 6–15 tuổi trên Windows PC tại gia đình.  
1.2. **Phạm vi sử dụng hợp pháp & Danh mục cấm:**  
- Chỉ triển khai trên thiết bị thuộc sở hữu gia đình có sự đồng ý minh bạch của phụ huynh/người giám hộ theo **Nghị định 13/2023/NĐ-CP** (bắt buộc checkbox xác nhận lúc sinh mã ghép đôi `/enroll/create-code`).  
- Tuyên bố 6 nguyên tắc minh bạch **NT1–NT6** & mục **F5 Chống lạm dụng**: không keylogger, không chụp màn hình, không lưu URL đầy đủ (rút gọn eTLD+1), không chạy Service ngầm nếu thiếu Tray icon (`TrayWatchdog`), không ẩn nút gỡ trên Installer khi có quyền phụ huynh.

---

## Chương 2. Kiến trúc Hệ thống & Mô hình Phân tán
2.1. Sơ đồ 2 mã nguồn Python (`openguard-server`, `openguard-agent`) và giao diện Web (`openguard-web`):  
- **Server (`openguard-server`):** FastAPI + SQLite WAL + Uvicorn TLS 1.2+ (`:8443`), non-root Docker (`USER openguard`).  
- **Agent Service (`OGKAgent.exe` — Session 0 `LocalSystem`):** `ScreenTimeCounter`, `ClockGuard`, `AppControllerWorker`, `DNSProxyWorker`, `TrayWatchdog`, `IPCServer` (`127.0.0.1:17321`).  
- **Tray UI (`OGKAgentTray.exe` — Session 1 User):** `pystray` + telemetry bridge vượt Session 0 Isolation (`idle_sec`, `foreground_process`, `LockWorkStation()`), `NotificationPoller` NT4.  
2.2. Giải quyết **Session 0 Isolation** trên Windows: `GetLastInputInfo` & `GetForegroundWindow` trong Service bị cô lập ở Session 0 → Tray UI ở Session 1 gửi telemetry có xác thực `X-IPC-Token` về `127.0.0.1:17321/tray/heartbeat` mỗi 5 giây; nếu không có Tray trong 60s → `TrayWatchdog` dừng giám sát (`stop_enforcement_only()`).

---

## Chương 3. Đặc tả Vòng đời & Giao thức Mạng (Mục 2.3 Đề bài)
3.1. **Enrollment & Phân phối Khóa:** mã 8 ký tự (bỏ `0/O/1/I`, TTL 10 phút) đổi lấy JWT (`15m`), `RefreshToken` (`hash` lưu DB) và `policy_public_key_pem` (Ed25519).  
3.2. **Heartbeat 60s & WebSocket `< 5s`:** Heartbeat cập nhật `last_seen_at` (ngưỡng Online 120s), kiểm tra `server_policy_version`, nhận `pending_commands` nếu vừa offline; kênh `wss://.../commands/ws/{device_id}` đẩy lệnh khẩn (`lock_now`, `unlock`, `add_minutes`, `wipe_local_cache`) tức thời `< 5s`.  
3.3. **Offline Batch Sync & Idempotency:** Agent lưu `pending_events` trong SQLite WAL (`ogk_agent.db`), đồng bộ lô 50 sự kiện với `idempotency_key` (UUIDv4) và exponential backoff (`max 600s`, quarantine sau 10 lần lỗi).  
3.4. **Lập luận bảo vệ Fail-Closed có giới hạn (3 ngày) & NT6 Emergency Allowlist:**  
- `< 3 ngày` mất mạng: giữ nguyên policy cache gần nhất (tránh làm gián đoạn việc học khi mất mạng ngắn hạn).  
- `>= 3 ngày` mất mạng: kích hoạt Fail-Closed có giới hạn — giảm 50% quota (tối thiểu 30 phút), chỉ mở nhóm `education` và **luôn mở `EMERGENCY_ALLOWLIST` (NT6: `tongdai111.vn`, `moet.gov.vn`, `chinhphu.vn`, `edu.vn`)** ngay cả khi thiết bị đang khóa.  
3.5. **DNS Proxy (`127.0.0.1:53`) & SafeSearch:** tự phân tích gói RFC 1035 bằng `struct` (chống vòng lặp con trỏ nén `0xC0`), trả `NXDOMAIN` thay vì giả mạo chứng chỉ HTTPS sinkhole (tránh `ERR_CERT_AUTHORITY_INVALID`), trả `CNAME+A` cho Google/YouTube/Bing/DuckDuckGo và `NODATA` cho `AAAA`/`HTTPS` để chặn bypass IPv6/HTTP3.

---

## Chương 4. An toàn Bảo mật & Minh bạch Dữ liệu (F5 / NT1–NT6)
- Mật khẩu `Argon2id`, lockout 5 lần sai (`423`), rate limit (`429`).  
- Mã hóa `AES-256-GCM` cho PII (`Child.name_enc`, `Device.fingerprint_enc`).  
- Ký `Ed25519` chống sửa `policy_cache` cục bộ trên máy trẻ.  
- Chống CSRF (token gắn `session_token`), chống IDOR (`Child.parent_id == parent.id`), RBAC 3 vai trò (`parent`, `admin`, `child-view`), chống Stored XSS (render bảng bằng `td.textContent`, tuyệt đối không dùng `innerHTML`).  
- Retention 90 ngày tự động (`retention_service.py`) & xóa sạch cả Server lẫn Agent (`POST /privacy/{child_id}/delete-all` + `wipe_local_cache`).

---

## Chương 5. Kiểm thử Định lượng & Đo Hiệu năng
5.1. Tổng hợp kết quả `pytest`: Server (integration, security, acceptance F1/F2, `shared_utils` parity), Agent (screen-time, app controller, DNS 50-domain acceptance, watchdog).  
5.2. Bảng đối chiếu tiêu chí **F1 & F2** (`tests/acceptance/test_f1_f2_criteria.py`): quota 3p + grace 60s, lịch 7×48 ≤ 5s, sai số ≤ ±30s/h, lùi đồng hồ 3h, SHA-256 đổi tên, chặn 50 domain ≥ 95% & 0 FP giáo dục.  
5.3. Kết quả đo hiệu năng thực nghiệm (`OGK-083`): Policy Propagation `<= 60s`, Emergency WS `< 5s`.

---

## Chương 6. Triển khai, Đóng gói & Hướng phát triển
- Docker Compose Server (`:8443` TLS non-root) & Bộ cài Windows (`OGKAgent.exe` + `OGKAgentTray.exe` + Inno Setup ACL).
