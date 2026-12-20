# Phân vùng 2 — Agent Network & Firewall: Edge Cases (`AG-NET-EDGE-01`..`07`)

> **Phân vùng:** **Chi tiết / Biên sâu — Có thể Skip khi demo nhanh; chạy đối chiếu khi Thầy hỏi kỹ** · **Số lượng:** `7 / 10` test case tối đa  
> **Xem Phân vùng 1 (Happy Cases & Demo):** [tc_agent_network_firewall_01.md](./tc_agent_network_firewall_01.md)

## Thông tin tham chiếu

| Thành phần | Giá trị / Test tự động | Ghi chú |
| --- | --- | --- |
| File Windows `hosts` | `C:\Windows\System32\drivers\etc\hosts` | Giám sát SHA-256 bởi `HostsGuard` |
| Bộ test 50 domain nghiệm thu | `tests/test_dns_acceptance_50.py` | Yêu cầu chặn `>= 95%`, `0` FP giáo dục |

---

### AG-NET-EDGE-01 — Phát hiện chỉnh sửa file Windows `hosts` (`HostsGuard`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Phát hiện thay đổi hash SHA-256 và bản ghi ánh xạ IP tĩnh nhằm lách bộ lọc DNS trong tệp `hosts` |
| **Điều kiện tiên quyết** | - Agent đang chạy `HostsGuard` trên VM. |
| **Dữ liệu kiểm thử** | - Thêm dòng `1.2.3.4 facebook.com` vào `C:\Windows\System32\drivers\etc\hosts` *(sau khi test nhớ xóa lại)* |
| **Các bước thực hiện** | 1. Mở Notepad Admin sửa tệp `hosts`, thêm `1.2.3.4 facebook.com` → lưu lại.<br>2. Kiểm tra log `agent.log` / sự kiện (hoặc chạy `pytest tests/test_dns_evasion.py`). |
| **Kết quả mong đợi** | - `HostsGuard.check_integrity()` & `scan_hosts_overrides()` phát hiện lệch SHA-256 gốc và bắt đúng dòng override `facebook.com` (bỏ qua dòng hợp lệ `127.0.0.1 localhost`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-NET-EDGE-02 — Phát hiện Adapter VPN ảo (`Wintun`), Tiến trình Proxy & `pfirewall.log` DROP

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Quét minh bạch card mạng VPN ảo và tiến trình proxy trên máy trẻ (`VpnProxyMonitor`) |
| **Điều kiện tiên quyết** | - VM cài sẵn hoặc mô phỏng adapter `Wintun` / tiến trình `openvpn.exe` (hoặc chạy `pytest tests/test_vpn_proxy_detect.py`). |
| **Dữ liệu kiểm thử** | - Adapter `Wintun` / tiến trình `openvpn.exe` |
| **Các bước thực hiện** | 1. Bật thử adapter VPN hoặc chạy tiến trình tên `openvpn.exe` trên VM.<br>2. Kiểm tra phát hiện từ `VpnProxyMonitor` và log `pfirewall.log` DROP cổng `53`/`853`/`443`. |
| **Kết quả mong đợi** | - `VpnProxyMonitor` ghi nhận `BypassFinding` minh bạch không báo lặp nhiều lần cho cùng 1 phát hiện và đọc đúng các dòng `DROP` từ Firewall log. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-NET-EDGE-03 — Tự động xóa Cache DNS Windows & LRU Cache ngay khi đổi Luật Web

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Trước đó trình duyệt đã vào được `example.org` (đang nằm trong DNS cache), vừa bấm chặn trên Web là bị chặn ngay lập tức |
| **Điều kiện tiên quyết** | - `example.org` đang truy cập được trên VM và đã có trong LRU cache của `UpstreamResolver` + Windows DNS cache. |
| **Dữ liệu kiểm thử** | - Thêm `example.org` vào `custom_blocked_domains` trên Web |
| **Các bước thực hiện** | 1. Chạy `nslookup example.org 127.0.0.1` trên VM (xác nhận đang phân giải OK).<br>2. Trên Web thêm `example.org` vào **Chặn thêm** → bấm **Lưu & Áp dụng**.<br>3. Chạy lại ngay `nslookup example.org 127.0.0.1` trên VM. |
| **Kết quả mong đợi** | - Watcher trong `DNSProxyWorker` phát hiện thay đổi `_rules_key()`, lập tức xóa sạch LRU cache + chạy `ipconfig /flushdns`.<br>- Lần `nslookup` tiếp theo trả ngay **`NXDOMAIN`** không bị dính cache cũ. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-NET-EDGE-04 — Chặn tên miền khởi tạo (Bootstrap) của dịch vụ DoH công cộng (`doh_domain_hook`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Trình duyệt hoặc app hỏi IP của `dns.google`, `cloudflare-dns.com` bị DNS Proxy chặn ngay từ đầu |
| **Điều kiện tiên quyết** | - DNS Proxy đang chạy trên `127.0.0.1:53` kèm `inject_doh_domain_blocks`. |
| **Dữ liệu kiểm thử** | - **Lệnh CMD VM:** `nslookup dns.google 127.0.0.1` và `nslookup cloudflare-dns.com 127.0.0.1` |
| **Các bước thực hiện** | 1. Chạy 2 lệnh `nslookup` trên tại VM. |
| **Kết quả mong đợi** | - DNS Proxy chặn và trả về **`NXDOMAIN`** cho cả 5 bootstrap domain DoH công cộng (`dns.google`, `cloudflare-dns.com`, `dns.quad9.net`...). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-NET-EDGE-05 — Chống vòng lặp con trỏ nén DNS `0xC0` & Fallback `TCP/53` khi `TC=1`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Bảo vệ parser RFC 1035 trước gói DNS độc hại có vòng lặp con trỏ nén và tự chuyển `TCP/53` nếu phản hồi UDP bị cắt ngắn |
| **Điều kiện tiên quyết** | - Kiểm chứng bằng bộ test tự động trên mã nguồn Agent (`tests/test_dns_packet_and_matcher.py`, `tests/test_ogk062_upstream_resolver.py`). |
| **Dữ liệu kiểm thử** | - Gói DNS có pointer cycle `0xC0 0x0C` và phản hồi upstream có cờ `TC=1` |
| **Các bước thực hiện** | 1. Chạy `pytest tests/test_dns_packet_and_matcher.py tests/test_ogk062_upstream_resolver.py -v` trong `openguard-agent`. |
| **Kết quả mong đợi** | - Parser phát hiện vòng lặp con trỏ nén `0xC0` và ném lỗi an toàn (không treo vòng lặp vô hạn); gói bị cắt ngắn `TC=1` tự retry bằng TCP. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-NET-EDGE-06 — Khôi phục DNS gốc sau Crash đột ngột & Rollback Rule Firewall khi lỗi giữa chừng

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-EDGE-06` |
| **Tiêu đề / Tóm tắt** | Đảm bảo nếu lần chạy trước sập nguồn ngang không kịp dọn DNS, lần khởi động sau đọc bản backup sửa lại an toàn |
| **Điều kiện tiên quyết** | - Kiểm chứng qua `pytest tests/test_ogk060_netsh_config.py tests/test_firewall_rule_manager.py -v` (hoặc mô phỏng tắt nóng VM). |
| **Dữ liệu kiểm thử** | - Bản sao lưu DNS gốc lưu trong `local_store` trước khi đặt `127.0.0.1` |
| **Các bước thực hiện** | 1. Chạy 2 file test tự động trên (hoặc test tắt nóng VM rồi kiểm tra sau khi Service lên/gỡ). |
| **Kết quả mong đợi** | - `netsh_config` chỉ lưu DNS gốc 1 lần, không bao giờ ghi đè `127.0.0.1` làm bản backup gốc; `FirewallRuleManager` rollback toàn bộ rule trong giao dịch nếu bước giữa lỗi. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### AG-NET-EDGE-07 — Nghiệm thu lọc DNS trên bộ `50` tên miền (`>= 95%` chặn đúng & `0` dương tính giả giáo dục)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-EDGE-07` |
| **Tiêu đề / Tóm tắt** | Đánh giá định lượng tiêu chí F2 trên tập 50 domain kiểm thử và 20 domain giáo dục |
| **Điều kiện tiên quyết** | - Có tệp `openguard-server/data/domain_categories.csv` (219 mục / 6 nhóm) và `test_domains_50.csv`. |
| **Dữ liệu kiểm thử** | - Bộ 50 tên miền mẫu + 20 tên miền giáo dục |
| **Các bước thực hiện** | 1. Chạy `pytest tests/test_dns_acceptance_50.py tests/test_ogk064_domain_categories.py -v` trong `openguard-agent`. |
| **Kết quả mong đợi** | - Tỷ lệ chặn đúng đạt **`>= 95%`** trên 50 tên miền kiểm thử và **`0` dương tính giả (FP)** trên 20 tên miền giáo dục. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |
