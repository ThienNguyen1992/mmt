# Networking Final Acceptance Checklist — OpenGuard Kids (OGK-112)

Bảng nghiệm thu tổng hợp toàn bộ module mạng, giao thức, tường lửa, bảo mật và tài liệu thực hành từ **E0 → E12 (OGK-001 → OGK-112)**. Mọi đường dẫn dưới đây là đường dẫn chính xác tính từ thư mục gốc `openguard-kids/` và được kiểm tra tự động bởi `network-labs/tests/network/test_networking_final_checklist.py`.

---

## 1. Shared Network & Protocol Libraries (`openguard-shared`)

- [x] `openguard-shared/shared/network_constants.py` — 5 luồng IP/Port/Protocol chuẩn hóa (`8443`, `53`, `17321`, `94.140.14.14:443`)
- [x] `openguard-shared/shared/tcp_handshake_analyzer.py` — Kiểm tra RFC 793 `SYN -> SYN-ACK -> ACK` & ước lượng RTT
- [x] `openguard-shared/shared/protocol_benchmark.py` — Thống kê TCP vs UDP drop rate & Push vs Polling
- [x] `openguard-shared/shared/backoff.py` — Exponential Backoff + Jitter chống Thundering Herd
- [x] `openguard-shared/shared/mtu_utils.py` — Tính MTU 1500 B / payload 1472 B / giới hạn DNS UDP 512 B
- [x] `openguard-shared/shared/http_lite.py` — HTTP/1.1 & WebSocket Upgrade handshake parser (lowercase header keys)
- [x] `openguard-shared/shared/ws_frame.py` — RFC 6455 binary frame codec kiểm tra biên payload (7-bit / 126 / 127)
- [x] `openguard-shared/shared/payload_encoding.py` — Mã hóa nhị phân event & đo lường overhead so với JSON
- [x] `openguard-shared/shared/subnet_calculator.py` — Công cụ chia mạng IPv4 FLSM / VLSM có kiểm tra tràn pool

---

## 2. Agent DNS Proxy, Diagnostics & Firewall Anti-Bypass (`openguard-agent`)

- [x] `openguard-agent/agent/core/dns_proxy/dns_packet.py` — RFC 1035 wire-format parser/builder
- [x] `openguard-agent/agent/core/dns_proxy/safesearch.py` — Ép SafeSearch + AAAA/HTTPS NODATA
- [x] `openguard-agent/agent/core/dns_proxy/doh_upstream.py` — RFC 8484 DoH upstream client over TLS 1.2+ (`TCP/443`)
- [x] `openguard-agent/agent/core/dns_proxy/server.py` — UDP DNS Proxy chặn tên miền & 5 DoH bootstrap domains
- [x] `openguard-agent/agent/core/network_diag.py` — Chẩn đoán Gateway, ICMP EN/VI, WAN `8.8.8.8`, TCP `:8443`, ARP table
- [x] `openguard-agent/agent/core/firewall/rule_manager.py` — Wrapper `netsh advfirewall` tiền tố `OpenGuardKids_`, idempotent + rollback
- [x] `openguard-agent/agent/core/firewall/dns_lockdown.py` — Chặn outbound UDP/TCP `53` + khóa Chrome/Edge DoH Registry
- [x] `openguard-agent/agent/core/firewall/doh_dot_block.py` — Chặn DoT `TCP/853` & 6 bootstrap DoH IPs (`TCP/UDP 443`)
- [x] `openguard-agent/agent/core/firewall/doh_domain_hook.py` — Hook chặn tên miền DoH ở tầng DNS Proxy
- [x] `openguard-agent/agent/core/firewall/hosts_guard.py` — Phát hiện chỉnh sửa / override trong file Windows `hosts`
- [x] `openguard-agent/agent/core/firewall/vpn_proxy_detect.py` — `VpnProxyMonitor` & helper bật/đọc `pfirewall.log` DROP

---

## 3. Lab Scripts & Measurement Tools (`network-labs/scripts`)

- [x] `network-labs/scripts/capture_tcp_handshake.py` — Bắt gói TCP handshake cổng `8443` qua Scapy/Npcap
- [x] `network-labs/scripts/net_lab/run_benchmark.py` — Chạy benchmark TCP vs UDP (mất gói 10%)
- [x] `network-labs/scripts/dns_dump.py` — Inspect gói DNS RFC 1035 trên loopback
- [x] `network-labs/scripts/check_port_53_conflict.py` — Phát hiện process Windows (`Dnscache`) chiếm UDP `53`
- [x] `network-labs/scripts/tls_inspect.py` — Kiểm tra TLS 1.2+, cipher suite & SHA-256 fingerprint
- [x] `network-labs/scripts/measure_policy_propagation.py` — Đo thời gian lan truyền Policy xuống Agent
- [x] `network-labs/scripts/measure_emergency_latency.py` — Đo độ trễ lệnh khẩn qua WebSocket `< 5s`
- [x] `network-labs/scripts/measure_bandwidth_overhead.py` — Đo overhead JSON vs Binary cho batch 60 sự kiện
- [x] `network-labs/scripts/net_lab/raw_tcp_server.py` — Raw TCP echo/ack server (`socket -> bind -> listen -> accept`)
- [x] `network-labs/scripts/net_lab/raw_tcp_client.py` — Raw TCP client (`socket -> connect -> sendall -> recv`)
- [x] `network-labs/scripts/check_port_forwarding.py` — Kiểm tra reachability & NAT/Port Forwarding tới `:8443`

---

## 4. Networking & Project Documentation (`network-labs/docs` & `docs`)

- [x] `network-labs/docs/network_mapping.md` — Bảng 5 luồng & ánh xạ 7 tầng OSI / 4 tầng TCP-IP
- [x] `network-labs/docs/clumsy_fault_injection.md` — Kịch bản Drop 30%, Lag 500ms, Out-of-Order trên Clumsy
- [x] `network-labs/docs/network_threat_model.md` — Threat Model (TLS 1.2+, Pinning, Ed25519, DoH/IPv6/VPN/hosts)
- [x] `network-labs/docs/protocol_deep_dive.md` — Tài liệu tổng hợp phân tích giao thức E10
- [x] `network-labs/docs/wireshark_guide.md` — Display filters Wireshark & câu hỏi vấn đáp nhóm A/B/C
- [x] `network-labs/docs/network_topology.md` — Sơ đồ Star Topology & bảng địa chỉ IP `192.168.1.0/24`
- [x] `network-labs/docs/network_media.md` — So sánh Ethernet CSMA/CD vs Wi-Fi CSMA/CA & đo RTT
- [x] `network-labs/docs/nat_and_remote_access.md` — Phân tích LAN vs VPS, PAT/NAT outbound-only, Port Forwarding vs VPN
- [x] `docs/firewall_zones.md` — Bảng Security Zones tường lửa đồng bộ với rule `OpenGuardKids_*`
- [x] `docs/api_contract.md` — Đặc tả API & WebSocket contract
- [x] `docs/database.md` — Thiết kế CSDL Server & Agent SQLite WAL
- [x] `docs/demo_script.md` — Kịch bản demo thực tế toàn hệ thống
- [x] `docs/vandap_qna.md` — Bộ câu hỏi & trả lời vấn đáp bảo vệ đồ án
- [x] `docs/networking_final_checklist.md` — Checklist nghiệm thu cuối cùng (tài liệu này)
