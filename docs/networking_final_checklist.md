# Networking Final Acceptance Checklist — OpenGuard Kids (OGK-112)

Bảng nghiệm thu tổng hợp toàn bộ module mạng, giao thức, tường lửa, bảo mật và tài liệu thực hành từ **E0 → E12 (OGK-001 → OGK-112)**. Mọi đường dẫn dưới đây là đường dẫn thực tế tính từ thư mục gốc `openguard-kids/`.

---

## 1. Network Constants, Backoff & Shared Utilities (`openguard-agent` & `openguard-server`)

- [x] `openguard-agent/agent/core/network_constants.py` — 5 luồng IP/Port/Protocol chuẩn hóa (`8443`, `53`, `17321`, `94.140.14.14:443`)
- [x] `openguard-agent/agent/core/backoff.py` — Exponential Backoff + Jitter chống Thundering Herd
- [x] `openguard-server/app/shared_utils/` & `openguard-agent/agent/shared_utils/` — 4 module dùng chung (`app_names.py`, `policy_history.py`, `request_limits.py`, `schedule_utils.py`) có test kiểm tra đồng bộ (`test_shared_utils_stay_in_sync_with_agent`)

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

## 3. Project Documentation (`docs` & `guide`)

- [x] `docs/firewall_zones.md` — Bảng Security Zones tường lửa đồng bộ với rule `OpenGuardKids_*`
- [x] `docs/api_contract.md` — Đặc tả API & WebSocket contract
- [x] `docs/database.md` — Thiết kế CSDL Server & Agent SQLite WAL
- [x] `docs/demo_script.md` — Kịch bản demo thực tế toàn hệ thống
- [x] `docs/vandap_qna.md` — Bộ câu hỏi & trả lời vấn đáp bảo vệ đồ án
- [x] `docs/networking_final_checklist.md` — Checklist nghiệm thu cuối cùng (tài liệu này)
- [x] `guide/` — Bộ hướng dẫn cấu trúc thư mục, khởi chạy, kiểm thử, chứng chỉ, alert & quay demo
