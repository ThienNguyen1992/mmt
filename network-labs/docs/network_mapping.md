# Ánh xạ Mạng, IP/Port/Protocol & Mô hình OSI — OpenGuard Kids (OGK-090)

Toàn bộ hằng số cổng và địa chỉ dùng chung được định nghĩa tập trung tại `openguard-shared/shared/network_constants.py`.

---

## 1. Bảng 5 Luồng Giao tiếp Chính (IP Nguồn/Đích, Cổng, Giao thức, Hướng)

| STT | Luồng giao tiếp | IP Nguồn | IP Đích | Cổng | Giao thức | Hướng kết nối |
|---|---|---|---|---|---|---|
| 1 | **Browser/App → DNS Proxy** | `127.0.0.1` | `127.0.0.1` | `53` | `UDP` (fallback `TCP` khi `TC=1`) | Loopback local (OS → Proxy) |
| 2 | **DNS Proxy → DoH / Lab Upstream** | `<AgentIP>` | `94.140.14.14` (AdGuard DoH) hoặc `<UpstreamDNS>` | `443` (DoH) / `53` (Lab UDP) | `TCP / TLS 1.2+` (DoH) hoặc `UDP` | Outbound Proxy → Internet/Lab |
| 3 | **Agent Service → Server REST API** | `<AgentIP>` | `<ServerIP>` | `8443` | `TCP / TLS 1.2+` (HTTPS + Cert Pinning) | Outbound Request/Response |
| 4 | **Agent Service ↔ Server WebSocket** | `<AgentIP>` | `<ServerIP>` | `8443` | `TCP / TLS 1.2+` (Upgrade RFC 6455) | Persistent 2 chiều (`wss://`) |
| 5 | **Tray App ↔ Agent Service IPC** | `127.0.0.1` | `127.0.0.1` | `17321` | `TCP` (HTTP/1.1 + `X-IPC-Token`) | Loopback 2 chiều Session 1 ↔ Session 0 |

---

## 2. Bảng Ánh xạ OSI 7 tầng ↔ TCP/IP 4 tầng

| Tầng OSI | Tầng TCP/IP | Vai trò trong OpenGuard Kids |
|---|---|---|
| **7 — Application** | Application | REST API (`FastAPI`), WebSocket (`RFC 6455`), DNS Proxy (`RFC 1035 struct`), DoH (`RFC 8484`), IPC HTTP |
| **6 — Presentation** | Application | Mã hóa `TLS 1.2+` (cipher AEAD), JSON UTF-8, `AES-256-GCM` PII, chữ ký `Ed25519` |
| **5 — Session** | Application | Cookie `ogk_session` (`12h`), WebSocket `ping/pong` (`25s/10s`), Device JWT (`15m`) |
| **4 — Transport** | Transport | `TCP` (tin cậy cho API/WSS/IPC/DoH) & `UDP` (tốc độ thấp trễ cho DNS `:53`) |
| **3 — Network** | Internet | Định tuyến IPv4/IPv6 loopback (`127.0.0.1`, `::1`), `ICMP` Ping (`network_diag.py`), MTU `1500B` |
| **2 — Data Link** | Network Access | Ethernet/Wi-Fi MAC, `ARP` IP↔MAC (`arp -a`), Ethernet Frame `1500B` MTU |
| **1 — Physical** | Network Access | Tín hiệu NIC LAN/Wi-Fi trên máy trẻ và máy chủ |
