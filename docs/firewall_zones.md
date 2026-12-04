# Zone-Based Windows Firewall Architecture — OpenGuard Kids (OGK-106)

Tài liệu đặc tả phân vùng tường lửa (`netsh advfirewall`) đồng bộ trực tiếp với [`dns_lockdown.py`](../openguard-agent/agent/core/firewall/dns_lockdown.py) và [`doh_dot_block.py`](../openguard-agent/agent/core/firewall/doh_dot_block.py). Mọi rule do Agent tạo đều mang tiền tố `OpenGuardKids_` và được dọn sạch qua `FirewallRuleManager.teardown()`.

---

## 1. Bảng phân vùng Zone-Based

| Zone | Đích / Nguồn | Cổng / Giao thức | Hành động | Lý do kỹ thuật |
|---|---|---|---|---|
| **Loopback Zone** | `127.0.0.1` / `::1` | UDP/TCP `53`, TCP `17321` | **Allow** | Cho phép trình duyệt/OS gọi DNS Proxy cục bộ và Tray UI gọi IPC (`X-IPC-Token`) |
| **Trusted Server Zone** | `<ServerIP>` (LAN/VPS) | TCP `8443` (TLS 1.2+) | **Allow** | Heartbeat, đồng bộ Policy Ed25519, Event batch và WebSocket lệnh khẩn (`AllowTrustedServer_TCP8443`) |
| **Trusted DoH Upstream** | `94.140.14.14` (hoặc LAN Relay) | TCP `443` | **Allow** | Kênh phân giải RFC 8484 của Agent DNS Proxy (`DoHUpstreamClient`), tránh nghịch lý Firewall Block Port 53 (`AllowTrustedDoH_TCP443`) |
| **Blocked Public DNS** | `Any` (gồm `8.8.8.8`, `1.1.1.1`...) | UDP/TCP `53` (IPv4 & IPv6) | **Block** | Chặn mọi truy vấn DNS trực tiếp ra ngoài (`BlockDNS_UDP53_Outbound`, `BlockDNS_TCP53_Outbound`) |
| **Blocked DoT / DoH** | `Any` (`853`), Bootstrap DoH IPs (`443`) | TCP `853`, TCP/UDP `443` (IPv4 & IPv6) | **Block** | Chặn DNS-over-TLS (`BlockDoT_TCP853_Outbound`) và 6 IP bootstrap DoH công khai (`BlockDoH_TCP443_BootstrapV4`, `BlockDoH_UDP443_BootstrapV4`, `BlockDoH_TCP443_BootstrapV6`, `BlockDoH_UDP443_BootstrapV6`) |

---

## 2. Danh sách IP Bootstrap DoH bị chặn (giữ nguyên Internet bình thường)

Các IP dưới đây chỉ phục vụ resolver DoH công khai (không làm hỏng Google Search hay Cloudflare CDN):
- **Google Public DNS (`dns.google`):** `8.8.8.8`, `8.8.4.4`, `2001:4860:4860::8888`, `2001:4860:4860::8844`
- **Cloudflare / Mozilla (`cloudflare-dns.com`, `mozilla.cloudflare-dns.com`):** `1.1.1.1`, `1.0.0.1`, `2606:4700:4700::1111`, `2606:4700:4700::1001`
- **Quad9 (`dns.quad9.net`):** `9.9.9.9`, `149.112.112.112`, `2620:fe::fe`, `2620:fe::9`

> Lưu ý: `94.140.14.14` được loại trừ khỏi rule block DoH để `DoHUpstreamClient` hoạt động bình thường.

---

## 3. Giải quyết nghịch lý `"Explicit Block overrides Allow"` trên `netsh`

Trong Windows Defender Firewall (`netsh advfirewall`), quy tắc **Explicit Block** luôn thắng **Explicit Allow** khi trùng điều kiện lọc. Vì vậy, Agent không tạo cặp `Allow(Agent, port 53) + Block(Any, port 53)` chồng lấn; thay vào đó:
1. **Chặn toàn bộ outbound UDP/TCP 53** ra khỏi máy tính (`DNSLockdown`).
2. **Chuyển kênh phân giải ngược của DNS Proxy sang DoH (RFC 8484 over TLS 1.2+ TCP/443)** tới `Trusted DoH Upstream` (`94.140.14.14`), đồng thời tắt DoH tự động của Chrome/Edge qua HKLM Registry Policy (`DnsOverHttpsMode = "off"`).
3. *(Phương án thay thế cấp hệ thống trong báo cáo)*: Windows Filtering Platform (`FwpmFilterAdd0`) phân tầng trọng số để Permit cho `OGKAgent.exe` thắng Block toàn cục.
