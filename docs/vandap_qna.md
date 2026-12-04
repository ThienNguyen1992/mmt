# Bộ Câu hỏi & Trả lời Vấn đáp — OpenGuard Kids (OGK-089)

Tài liệu chuẩn bị trả lời phản biện theo đúng vai trò từng thành viên (`A` Network/Agent, `B` Server/Crypto/Security, `C` Dashboard/Transparency/Acceptance).

---

## Phần A — Mạng máy tính, DNS Proxy & Windows Agent
1. **Hỏi: Vì sao phải tách thành 2 tiến trình `OGKAgent.exe` (Service) và `OGKAgentTray.exe` (Tray UI)?**
   - **Đáp:** Windows Service chạy ở **Session 0** (cô lập giao diện từ Windows Vista+ — *Session 0 Isolation*), nên `GetLastInputInfo`, `GetForegroundWindow`, `LockWorkStation()` và icon `pystray` không thể tương tác trực tiếp với người dùng thật ở **Session 1**. Tách `OGKAgentTray.exe` chạy trong Session 1 giao tiếp loopback `127.0.0.1:17321` kèm `X-IPC-Token` vừa vượt được Session 0 vừa giữ đặc quyền ghi file/firewall ở `LocalSystem` (và bảo vệ NT1 via `TrayWatchdog`).

2. **Hỏi: Vì sao DNS Proxy tự parse bằng `struct` theo RFC 1035 và cần chống vòng lặp con trỏ `0xC0`?**
   - **Đáp:** RFC 1035 §4.1.4 cho phép nén tên miền bằng 2 byte con trỏ (`0xC0xx`). Kẻ tấn công hoặc gói lỗi có thể đặt con trỏ trỏ về chính nó (`0xC0 0x0C` ở offset 12) gây vòng lặp vô hạn làm treo parser (`CPU 100%`). `decode_domain_name()` trong `dns_packet.py` theo dõi tập `visited` và `MAX_COMPRESSION_JUMPS = 16`, phát hiện lặp là ném `DNSParseError` ngay lập tức.

3. **Hỏi: Tại sao khi chặn web lại trả `NXDOMAIN` thay vì chạy web server giả mạo HTTPS trên port 443?**
   - **Đáp:** Trình duyệt hiện đại sử dụng HTTPS + HSTS. Nếu trả IP `127.0.0.1` cho một HTTPS site mà không cài CA gốc vào máy (việc cài MITM Root CA gây rủi ro bảo mật nặng và vi phạm nguyên tắc tối thiểu), trình duyệt báo lỗi `ERR_CERT_AUTHORITY_INVALID` rất khó hiểu. Trả **NXDOMAIN** sạch về mặt giao thức DNS, đồng thời đẩy popup giải thích **NT4** qua Tray UI rõ ràng *tên trang + lý do + "Luật do Phụ huynh đặt"*.

4. **Hỏi: Tại sao cưỡng chế SafeSearch phải trả `NODATA` cho `AAAA` và `HTTPS` (qtype 28 và 65)?**
   - **Đáp:** Nếu chỉ ghi đè bản ghi `A` (IPv4) sang `forcesafesearch.google.com` mà vẫn forward `AAAA` (IPv6) hoặc `HTTPS` (SVCB/HTTP3) ra upstream, trình duyệt sẽ kết nối trực tiếp tới IPv6 thật của Google và bỏ qua SafeSearch. Trả `build_nodata_response()` (`RCODE=NOERROR`, `ancount=0`) ép trình duyệt quay về dùng IPv4 SafeSearch.

5. **Hỏi: `GetLastInputInfo()` có lỗi gì khi máy chạy liên tục nhiều ngày?**
   - **Đáp:** `dwTime` và `GetTickCount()` là số nguyên không dấu 32-bit, tự tràn về 0 sau ~49.7 ngày. Hàm `compute_idle_seconds_32bit()` dùng phép `(now_tick32 - last_input_tick32) & 0xFFFFFFFF` để tránh số âm, còn `ClockGuard` dùng `GetTickCount64()` (64-bit) đối chiếu thời gian uptime.

---

## Phần B — Giao thức Server, Mật mã & An toàn Bảo mật (F5)
6. **Hỏi: Tại sao phải ký `PolicyContent` bằng `Ed25519` khi đã có HTTPS/TLS?**
   - **Đáp:** TLS chỉ bảo vệ gói tin **trên đường truyền** giữa Server và Agent. Trên máy trẻ, `ogk_agent.db` lưu bản cache `policy_cache` để hoạt động khi mất mạng. `Ed25519` đảm bảo **tính toàn vẹn và nguồn gốc đầu cuối (data-at-rest)**: dù kẻ nào sửa tay nội dung trong cache (nếu vượt ACL), `PolicyEnforcer` chỉ giữ Public Key sẽ phát hiện chữ ký sai và từ chối áp dụng ngay.

7. **Hỏi: Cơ chế chống đếm trùng (Idempotency) hoạt động ra sao khi mạng chập chờn?**
   - **Đáp:** Mỗi sự kiện sinh ở Agent mang một `idempotency_key` UUIDv4 duy nhất. Nếu kết nối ngắt ngay sau khi Server lưu xong nhưng Agent chưa kịp nhận HTTP 200, lần retry tiếp theo gửi lại cùng batch → Server kiểm tra `Event.idempotency_key` UNIQUE (`skipped_duplicates`), đảm bảo báo cáo thời lượng `app_stop` không bị nhân đôi.

8. **Hỏi: Phân biệt cách Server chống Stored XSS, CSRF và IDOR?**
   - **Stored XSS:** `reports.html` và `audit.html` tạo node bằng `document.createElement("td")` + gán `td.textContent` (không dùng `innerHTML`).
   - **CSRF:** mọi request ghi yêu cầu `X-CSRF-Token` hoặc hidden form `csrf_token` kiểm tra bằng `validate_csrf_value()` (ký `itsdangerous` gắn chặt với `ogk_session`).
   - **IDOR / RBAC:** mọi truy vấn lọc `Child.parent_id == parent.id` (`404` nếu của nhà khác), còn `child-view` chỉ được đọc đúng `session.child_id` (lệch `403`, không gọi được route ghi).

---

## Phần C — Minh bạch (NT1–NT6) & Chính sách Fail-Closed
9. **Hỏi: Tại sao chọn mô hình `Fail-Closed có giới hạn` sau 3 ngày mất mạng thay vì khóa trắng máy ngay?**
   - **Đáp:** Nếu mất Internet thật do hỏng cáp/nhà mạng, khóa toàn bộ máy sẽ cản trở trẻ làm bài tập offline hoặc truy cập tài nguyên học tập. Chính sách 2 pha giữ nguyên quy tắc 3 ngày đầu, từ ngày thứ 3 giảm 50% thời lượng (tối thiểu 30 phút), chỉ mở nhóm `education` và **luôn cho phép nhóm khẩn cấp NT6** (`tongdai111.vn`, `moet.gov.vn`, `edu.vn`).

10. **Hỏi: Làm sao đảm bảo Agent không trở thành phần mềm gián điệp chạy ẩn trái phép?**
    - **Đáp:** Kết hợp 5 chốt chặn minh bạch: (1) Checkbox đồng ý theo Nghị định 13/2023 khi tạo mã; (2) NT1 Tray thông báo khi khởi động + `TrayWatchdog` tự tắt enforcement nếu Tray mất quá 60s; (3) NT2 không keylogger/screenshot, domain rút gọn về eTLD+1; (4) NT5 màn hình *"Hôm nay em đã dùng gì"* + Audit Log chỉ đọc; (5) Nút *"Xóa toàn bộ dữ liệu của con tôi"* dọn sạch Server DB & gửi `wipe_local_cache` xuống `ogk_agent.db`.
