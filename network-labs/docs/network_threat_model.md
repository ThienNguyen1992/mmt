# Network Threat Model & Protocol Mitigations (OGK-100)

Tài liệu mô hình hóa các mối đe dọa tầng mạng và ứng dụng đối với **OpenGuard Kids**, đối chiếu giữa nguy cơ, cơ chế phòng thủ hiện có và phạm vi mở rộng ở **Epic E11 (Hardening)**.

| # | Mối đe dọa (Threat) | Tầng | Cơ chế giảm thiểu hiện tại | Ghi chú / Hướng siết (E11) |
|---|---|---|---|---|
| 1 | **Nghe lén thụ động (Sniffing)** telemetry & lệnh điều khiển trên LAN/Wi-Fi | L4–L6 | Mã hóa toàn bộ REST + WebSocket bằng **TLS 1.2+** (`minimum_version = ssl.TLSVersion.TLSv1_2`), cấm plain HTTP cho kênh WAN | Kiểm tra cipher suite định kỳ (`tls_inspect.py`) |
| 2 | **MITM / Rogue Root CA Proxy** giải mã HTTPS trên máy học sinh | L6–L7 | **SHA-256 Certificate Pinning** (`verify_server_certificate`, `pinned_cert_sha256` trong `agent_config.json`) | Từ chối handshake ngay khi fingerprint lệch |
| 3 | **Giả mạo Policy (Tampering / Spoofing)** để vô hiệu hóa hạn mức | L7 | Chữ ký số **Ed25519** trên payload Policy (`policy_crypto.py`) kết hợp verify public key lưu cục bộ | Anti-tamper bảo vệ `agent_config.json` bằng ACL + DPAPI |
| 4 | **DoH / DoT Bypass** (trình duyệt gửi DNS qua HTTPS:443 hoặc DoT:853 né DNS Proxy port `53`) | L7 | Agent ghi nhận sự hiện diện Chrome/Edge DoH và cung cấp cấu hình policy hệ thống | **Epic E11**: khóa/tắt DoH Chrome/Edge bằng Registry Policy + chặn port `853` qua WFP/Firewall |
| 5 | **IPv6 (`AAAA`) DNS Leak** né bản ghi chặn `A` trên DNS Proxy | L3/L7 | DNS Proxy xử lý cả `QTYPE_A` (`1`), `QTYPE_AAAA` (`28`) và `QTYPE_HTTPS` (`65`) | Khóa DNS IPv6 về loopback hoặc chặn IPv6 DNS phụ khi kích hoạt bảo vệ |
| 6 | **VPN / Proxy / sửa file `hosts`** để vượt qua bộ lọc tên miền | L3–L7 | Theo dõi tiến trình VPN khả nghi và đồng bộ sự kiện cảnh báo phụ huynh | **Epic E11**: giám sát thay đổi `hosts`, khóa cài đặt VPN trái phép, Service ACL chặt chẽ |
| 7 | **IPC Unauthorized Access** từ tiến trình người dùng khác trên loopback `127.0.0.1:17321` | L4/L7 | Xác thực **X-IPC-Token** lưu trong thư mục `IPC` tách biệt quyền (SYSTEM/Admins Full, Users Read-Only) | Rotate token mỗi phiên dịch vụ, chỉ bind `127.0.0.1` |
| 8 | **JWT Token Replay / Hết hạn khi mất kết nối WS** | L7 | WebSocket close code `4401` tự động kích hoạt `refresh_token_fn` và reconnect với exponential backoff + jitter | Kiểm tra chữ ký + hạn token ở mọi endpoint FastAPI |
