# Wireshark Packet Analysis & Oral Defense Guide (OGK-101)

Hướng dẫn thực hành bắt gói tin bằng **Wireshark + Npcap** trên Windows (bao gồm giao diện Loopback `Npcap Loopback Adapter`) và bộ câu hỏi vấn đáp phản biện đồ án Mạng Máy Tính.

---

## 1. Bộ lọc Wireshark trọng tâm (Display Filters)

| Mục tiêu kiểm tra | Wireshark Display Filter | Điểm cần quan sát |
|---|---|---|
| **DNS Proxy (Port 53)** | `udp.port == 53 or tcp.port == 53` | Transaction ID khớp query/response, `Flags.Response`, `RCODE` (`NOERROR` vs `NXDOMAIN`), TTL giảm khi trả từ cache |
| **Agent API & WebSocket (`8443`)** | `tcp.port == 8443` | TCP 3-way handshake (`SYN`, `SYN-ACK`, `ACK`), retransmission khi chạy Clumsy drop 30%, TCP window & RTT |
| **TLS 1.2/1.3 Handshake** | `tls.handshake` | `ClientHello` (SNI, supported versions), `ServerHello`, X.509 Certificate SHA-256 khớp pinned fingerprint |
| **WebSocket Frames (sau giải mã/non-TLS test)** | `websocket` | `GET /ws/commands` -> `101 Switching Protocols` -> `Upgrade: websocket`, Opcode `0x1` Text (client->server luôn có `Mask=1`), Ping/Pong |
| **Local IPC Session 0 ↔ Tray** | `tcp.port == 17321` | HTTP request trên `127.0.0.1` kèm header `X-IPC-Token` |

---

## 2. Bộ câu hỏi vấn đáp & Trả lời nhanh (Nhóm A / B / C)

### Nhóm A — Tầng Giao vận (TCP / UDP / WebSocket)
1. **Tại sao OpenGuard Kids dùng WebSocket cho lệnh `lock_now` mà không dùng HTTP Short-Polling?**
   - WebSocket giữ một kết nối TCP+TLS bền vững, server đẩy lệnh ngay `< 1s` thay vì đợi chu kỳ poll, đồng thời loại bỏ lặp lại TLS handshake và HTTP headers.
2. **Tại sao `HeartbeatWorker` và `CommandListener` đều phải dùng Exponential Backoff + Jitter?**
   - Tránh *Thundering Herd* (hàng nghìn Agent reconnect đúng cùng 1 giây sau khi Server khởi động lại) thông qua giãn cách hàm mũ + thành phần ngẫu nhiên `[0, 0.2 * base]`.
3. **Khi gói DNS vượt 512 bytes trên UDP thì điều gì xảy ra?**
   - Server/Resolver đặt cờ `TC=1` (Truncated); client tự động fallback sang TCP port `53` hoặc đàm phán kích thước lớn hơn qua **EDNS0** (`4096 bytes`).

### Nhóm B — Tầng Mạng & Chẩn đoán sự cố (IP / ARP / ICMP / NAT)
4. **Hàm `run_full_diagnostics()` phân biệt mất Wi-Fi nội bộ với chết Server 8443 như thế nào?**
   - Ping song song Default Gateway (L3 LAN) + `8.8.8.8` (WAN) + kết nối TCP tới `server_host:server_port`. Nếu Gateway fail -> `lan_down`; Gateway OK nhưng `8.8.8.8` fail -> `wan_down`; cả hai OK nhưng port `8443` fail -> `server_down`.
5. **Tại sao phải kiểm tra conflict UDP port 53 trước khi bật Agent DNS Proxy?**
   - Windows có dịch vụ `Dnscache` hoặc ICS dễ chiếm port `53`. `check_port_53_conflict.py` chạy `netstat -ano -p UDP` + `tasklist` giúp phát hiện PID đang chiếm và giải pháp bind đúng loopback `127.0.0.1:53`.

### Nhóm C — An toàn Giao thức & Kiến trúc Bảo vệ (TLS / Pinning / DNS Bypass)
6. **Certificate Pinning khác gì xác thực TLS thông thường qua System Root CA?**
   - Ngay cả khi máy bị cài Rogue Root CA giả mạo hợp lệ theo chain Windows, Agent vẫn đối chiếu SHA-256 fingerprint thực tế của cert server (`cert_pinning.py`) và ngắt handshake nếu sai lệch.
7. **Tại sao vừa dùng TLS vừa ký số Policy bằng Ed25519?**
   - TLS bảo vệ đường truyền (*in-transit*), còn chữ ký **Ed25519** bảo vệ tính toàn vẹn của file Policy cả khi đã lưu trên ổ đĩa (*at-rest*) trước hành vi sửa file cục bộ.
8. **Nếu trình duyệt bật DNS-over-HTTPS (DoH) port 443, DNS Proxy port 53 có chặn được không?**
   - Không, vì query đi thẳng trong luồng HTTPS port `443` tới resolver như `94.140.14.14`. Do đó Threat Model đề xuất tắt DoH qua Browser Policy / WFP ở Epic E11.
