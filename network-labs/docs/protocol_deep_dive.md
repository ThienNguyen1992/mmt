# Protocol Deep-Dive Reference — OpenGuard Kids (OGK-101)

Tài liệu tổng hợp toàn diện các phân tích giao thức mạng (OSI 7 tầng / TCP-IP 4 tầng) triển khai trong **Epic E10 (OGK-090 → OGK-101)**.

---

## 1. Kiến trúc luồng mạng & OSI Mapping (`OGK-090`)

- **Tài liệu nguồn:** [`network_mapping.md`](./network_mapping.md) & [`shared/network_constants.py`](../../openguard-shared/shared/network_constants.py)
- Hệ thống tách 5 luồng rõ ràng:
  1. `AgentSync` (REST over TLS 1.2+, TCP `8443`) — Heartbeat, Telemetry batch, Policy pull.
  2. `CommandChannel` (WebSocket over TLS, TCP `8443`) — Push command khẩn (`lock_now`, `unlock`, `add_minutes`).
  3. `DNSProxyLocal` (`127.0.0.1:53` UDP/TCP) — Chặn domain/category tại endpoint theo RFC 1035.
  4. `DoHUpstream` (`94.140.14.14:443` TCP/TLS) — Upstream phân giải an toàn.
  5. `LocalIPC` (`127.0.0.1:17321` HTTP + `X-IPC-Token`) — Giao tiếp Session 0 Service ↔ User Tray.

---

## 2. TCP 3-Way Handshake, States & UDP/WebSocket Tradeoff (`OGK-091`, `OGK-092`)

- **Công cụ phân tích:** [`shared/tcp_handshake_analyzer.py`](../../openguard-shared/shared/tcp_handshake_analyzer.py), [`capture_tcp_handshake.py`](../scripts/capture_tcp_handshake.py), [`shared/protocol_benchmark.py`](../../openguard-shared/shared/protocol_benchmark.py)
- Trình tự chuẩn RFC 793: `SYN -> SYN-ACK -> ACK` thiết lập kết nối, đo RTT `t(SYN-ACK) - t(SYN)`, theo dõi các trạng thái `LISTEN`, `SYN_SENT`, `ESTABLISHED`, `TIME_WAIT`, `CLOSE_WAIT`.
- So sánh **TCP vs UDP** & **WebSocket Push vs HTTP Polling**: TCP đảm bảo toàn vẹn thứ tự cho sync sự kiện/TLS, còn UDP tối ưu tốc độ cho DNS local; WebSocket push giao lệnh `< 1s` và giảm số lượng TCP handshake thừa so với short-polling.

---

## 3. DNS Wire Format, DoH & Exponential Backoff (`OGK-093`, `OGK-094`)

- **Công cụ:** [`dns_dump.py`](../scripts/dns_dump.py), [`shared/backoff.py`](../../openguard-shared/shared/backoff.py), [`shared/mtu_utils.py`](../../openguard-shared/shared/mtu_utils.py), [`check_port_53_conflict.py`](../scripts/check_port_53_conflict.py)
- Cấu trúc gói RFC 1035 (12-byte Header + Question + Answer + Compression Pointers `0xC0`), xử lý các bản ghi `A`, `AAAA`, `CNAME`, `HTTPS`.
- Ngăn Thundering Herd bằng `compute_backoff_with_jitter()` thống nhất giữa `HeartbeatWorker`, `EventSyncWorker` và `CommandListener`.
- Giới hạn **MTU = 1500 B** (max UDP payload không phân mảnh = `1472 B`) và **DNS UDP 512 B** (vượt ngưỡng bật `TC=1` chuyển TCP hoặc dùng EDNS0 `4096 B`).

---

## 4. L2/L3 Diagnostics, TLS 1.2+ & WebSocket Framing (`OGK-095`, `OGK-096`, `OGK-097`)

- **Công cụ:** [`network_diag.py`](../../openguard-agent/agent/core/network_diag.py), [`tls_inspect.py`](../scripts/tls_inspect.py), [`shared/http_lite.py`](../../openguard-shared/shared/http_lite.py), [`shared/ws_frame.py`](../../openguard-shared/shared/ws_frame.py)
- `run_full_diagnostics()` chạy song song Gateway ICMP ping, WAN ICMP (`8.8.8.8`), Server TCP `8443` và `arp -a` để phân loại chính xác `lan_down` vs `wan_down` vs `server_down` trong `< 1s`.
- `tls_inspect.py` kiểm tra `TLSv1.2+`, cipher suite và SHA-256 fingerprint phục vụ cơ chế Certificate Pinning.
- `ws_frame.py` cài đặt đầy đủ RFC 6455 (FIN, opcode, masking bit + 4-byte mask key XOR, độ dài 7-bit / 126 / 127) với kiểm tra biên chống đọc thiếu byte.

---

## 5. Fault Injection, Payload Overhead & Threat Model (`OGK-098`, `OGK-099`, `OGK-100`)

- **Tài liệu & Công cụ:** [`clumsy_fault_injection.md`](./clumsy_fault_injection.md), [`shared/payload_encoding.py`](../../openguard-shared/shared/payload_encoding.py), [`measure_bandwidth_overhead.py`](../scripts/measure_bandwidth_overhead.py), [`network_threat_model.md`](./network_threat_model.md)
- Gom batch 60 sự kiện + mã hóa nhị phân giảm mạnh chi phí header TCP/IP + JSON key so với gửi lẻ từng gói.
- Threat model bao phủ phòng thủ sniffing (TLS 1.2+), MITM (SHA-256 pinning), policy spoofing (Ed25519), IPC auth (`X-IPC-Token`), và phạm vi bypass sang Epic E11 (DoH/DoT, IPv6, VPN, file `hosts`).
