# Fault Injection Guide with Clumsy (OGK-098)

Hướng dẫn mô phỏng sự cố mạng (Packet Drop, Lag, Out-of-Order) trên Windows bằng **Clumsy** để kiểm chứng khả năng chịu lỗi của OpenGuard Kids Agent (`OfflineTracker`, `HeartbeatWorker` / `EventSyncWorker` exponential backoff, SQLite WAL offline queue, và `GET /diagnostics` qua IPC).

---

## 1. Cấu hình Clumsy Filter

Chạy Clumsy với quyền Administrator và nhập bộ lọc nhắm đúng traffic Agent ↔ Server (`8443`):

```text
tcp.DstPort == 8443 or tcp.SrcPort == 8443
```

Để kiểm tra thêm DNS fallback hoặc DoH upstream (`443`), có thể mở rộng tạm:

```text
(tcp.DstPort == 8443 or tcp.SrcPort == 8443) or (udp.DstPort == 53 or udp.SrcPort == 53)
```

---

## 2. Ba kịch bản kiểm thử Fault Injection

| Kịch bản | Tham số Clumsy | Hành vi kỳ vọng của Agent | Cách quan sát |
|---|---|---|---|
| **Packet Drop 30%** | Drop = `30%`, Outbound + Inbound | TCP retransmission tăng; một số request sync timeout, Event giữ nguyên trong SQLite `offline_events` với `retry_count` tăng, `compute_backoff_with_jitter` giãn nhịp retry | `GET /diagnostics` (`server_probe`), SQLite `retry_count` |
| **Network Lag 500ms** | Lag = `500 ms` | Latency TLS handshake và API sync tăng ~1000ms RTT; heartbeat/sync vẫn hoàn tất không deadlock UI nhờ Tray tách luồng và timeout rõ ràng | Log `sync_client`, Wireshark RTT delta |
| **Out-of-Order Packets** | Out of order = `20%` | TCP sequence/ACK sắp xếp lại segment đúng thứ tự ứng dụng trước khi giải mã TLS record (hoặc TLS record giữ nguyên tính toàn vẹn HMAC/AEAD) | Wireshark `[TCP Out-Of-Order]` + API payload nguyên vẹn |

---

## 3. Kiểm chứng qua Local IPC `/diagnostics`

Tray UI hoặc script kiểm tra gọi loopback IPC server (`127.0.0.1:17321`):

```http
GET /diagnostics HTTP/1.1
Host: 127.0.0.1:17321
X-IPC-Token: <token trong C:\ProgramData\OpenGuardKids\ipc\ipc_token.txt>
```

Payload trả về từ `handle_diagnostics_request()` / `run_full_diagnostics()`:
- `gateway_probe`: ICMP tới Default Gateway (kiểm tra kết nối LAN/Wi-Fi).
- `internet_probe`: ICMP tới `8.8.8.8` (phân biệt mất Internet/WAN với mất LAN).
- `server_probe`: TCP connect tới `server_host:server_port` (phân biệt server chết hoặc firewall chặn port `8443`).
- `arp_entries`: Bảng ARP cục bộ L2 (`ip`, `mac`, `type`).
- `status`: `healthy` | `lan_down` | `wan_down` | `server_down`.
