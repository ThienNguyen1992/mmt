# Phân vùng 1 — Agent Network & Firewall (DNS Proxy, SafeSearch & Anti-Bypass): Happy Cases & Demo (`AG-NET-01`..`09`)

> **Phân vùng:** **Bắt buộc chạy khi Demo / Quay clip Báo cáo Đồ án** · **Số lượng:** `9 / 10` test case tối đa  
> **Xem tiếp Phân vùng 2 (Edge Cases — Có thể Skip):** [tc_agent_network_firewall_02_edge_cases.md](./tc_agent_network_firewall_02_edge_cases.md)  
> **Lưu ý phân ranh giới:** Thao tác cấu hình danh mục/Custom Allow/Block trên Web đã ở `parent/` ([PAR-POL-04](./../parent/tc_parent_policy_01.md)); mục này kiểm tra **DNS Proxy & Windows Firewall bên trong Hyper-V VM**.

## Thông tin môi trường kiểm thử

| Thành phần | Giá trị / Lệnh kiểm tra trên VM | Ghi chú |
| --- | --- | --- |
| DNS Proxy nội bộ | `127.0.0.1:53` & `[::1]:53` | Chạy trong `OGKAgent` |
| DoH Upstream nội bộ | `https://94.140.14.14/dns-query` | TLS 1.2+ RFC 8484 |
| Danh sách khẩn cấp NT6 | `tongdai111.vn`, `moet.gov.vn`, `chinhphu.vn` | Miễn chặn vĩnh viễn ngay cả khi khóa máy |

---

### AG-NET-01 — Tự động sao lưu DNS gốc & trỏ DNS Windows về `127.0.0.1` (`netsh_config`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-01` |
| **Tiêu đề / Tóm tắt** | Khi `OGKAgent` khởi động, card mạng Internet tự động trỏ DNS về `127.0.0.1` và sao lưu DNS cũ |
| **Điều kiện tiên quyết** | - Service `OGKAgent` đang chạy bình thường trên Hyper-V VM. |
| **Dữ liệu kiểm thử** | - **Lệnh kiểm tra trên CMD VM:** `ipconfig /all` |
| **Các bước thực hiện** | 1. Mở CMD/PowerShell trên VM chạy `ipconfig /all`.<br>2. Quan sát dòng `DNS Servers` của card mạng chính (`Ethernet` / `vEthernet`). |
| **Kết quả mong đợi** | - `DNS Servers` hiển thị `127.0.0.1` (và `::1` nếu bật IPv6).<br>- Truy vấn web bình thường (như `vnexpress.net` hoặc `edu.vn`) vẫn mở nhanh vì Agent chuyển tiếp ra upstream. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-NET-02 — Lọc Web DNS Proxy theo 6 danh mục, Subdomain & Custom Allow/Block (`NXDOMAIN` + NT4)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-02` |
| **Tiêu đề / Tóm tắt** | Chặn chính xác cả domain gốc lẫn mọi subdomain (`m.tiktok.com`), mở trang `custom_allowed` và hiện thông báo NT4 |
| **Điều kiện tiên quyết** | - Đã lưu Policy chặn nhóm `social_media` và mở ngoại lệ `hocmai.vn` *(tham chiếu `PAR-POL-04`)*. |
| **Dữ liệu kiểm thử** | - **Lệnh CMD VM:** `nslookup tiktok.com 127.0.0.1`, `nslookup m.tiktok.com 127.0.0.1`, `nslookup hocmai.vn 127.0.0.1` |
| **Các bước thực hiện** | 1. Chạy các lệnh `nslookup` trên và mở thử `https://tiktok.com` trên trình duyệt VM.<br>2. Mở tiếp `https://hocmai.vn` trên trình duyệt VM. |
| **Kết quả mong đợi** | - `tiktok.com` & `m.tiktok.com` → DNS Proxy trả **`NXDOMAIN`** (`Non-existent domain`), trình duyệt không tải được trang (không bị lỗi giả chứng chỉ HTTPS), Tray bật toast **NT4** giải thích *"Mạng xã hội đang bị hạn chế"*.<br>- `hocmai.vn` → phân giải IP và truy cập bình thường (`allow > block > category`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-NET-03 — Ép SafeSearch (`CNAME+A`) & Chặn leak qua IPv6/HTTP3 (`AAAA`/`HTTPS` `NODATA`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-03` |
| **Tiêu đề / Tóm tắt** | Ép trình duyệt bật SafeSearch cho Google/YouTube/Bing dù trẻ cố tắt trong cài đặt web hoặc lách bằng IPv6 / Secure DNS |
| **Điều kiện tiên quyết** | - Đã bật `safesearch_enforce = True` trong Policy và bật `DNSLockdown` trên VM. |
| **Dữ liệu kiểm thử** | - **Lệnh CMD VM:** `nslookup www.google.com 127.0.0.1` và `nslookup -type=AAAA www.google.com 127.0.0.1`<br>- **Trình duyệt trên VM:** Mở `https://www.google.com/preferences` / cài đặt Tìm kiếm an toàn |
| **Các bước thực hiện** | 1. Chạy `nslookup www.google.com 127.0.0.1` và `nslookup -type=AAAA www.google.com 127.0.0.1`.<br>2. Mở Chrome/Edge trên VM vào `https://www.google.com/preferences` (hoặc cài đặt Chế độ hạn chế trên YouTube) thử tắt SafeSearch, và mở `chrome://settings/security` xem tùy chọn Secure DNS. |
| **Kết quả mong đợi** | - Bước 1: Trả `CNAME forcesafesearch.google.com` (`216.239.38.120`), còn `AAAA`/`HTTPS` trả `NODATA`.<br>- Bước 2: Dù trẻ bấm tắt trên cài đặt web hay tìm cách đổi DNS, Google vẫn bị khóa/ép ở chế độ SafeSearch (do lưu lượng đi qua IP SafeSearch + Chrome/Edge đã bị Registry khóa tắt DoH `DnsOverHttpsMode = "off"`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-NET-04 — Danh sách khẩn cấp **NT6** luôn truy cập được kể cả khi máy đang bị khóa

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-04` |
| **Tiêu đề / Tóm tắt** | Khi máy bị khóa (hết giờ, ngoài lịch, hoặc `Fail-Closed`), trẻ vẫn truy cập được cổng khẩn cấp & giáo dục thiết yếu |
| **Điều kiện tiên quyết** | - Thiết bị trên VM đang ở trạng thái **khóa** (hoặc đang bật `Fail-Closed` ≥ 3 ngày). |
| **Dữ liệu kiểm thử** | - **Lệnh CMD VM:** `nslookup tongdai111.vn 127.0.0.1`, `nslookup moet.gov.vn 127.0.0.1`, `nslookup vnexpress.net 127.0.0.1` |
| **Các bước thực hiện** | 1. Kiểm tra phân giải DNS tới `tongdai111.vn`, `moet.gov.vn`, `chinhphu.vn`.<br>2. Kiểm tra phân giải tới một trang giải trí/tin tức thông thường như `vnexpress.net`. |
| **Kết quả mong đợi** | - `tongdai111.vn` & `moet.gov.vn` (thuộc `EMERGENCY_ALLOWLIST` NT6) vẫn **trả về IP hợp lệ** bình thường.<br>- `vnexpress.net` bị chặn trả về `NXDOMAIN` do máy đang bị khóa. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-NET-05 — Firewall `OpenGuardKids_*` chặn DNS ngoài (`8.8.8.8:53`) & Tắt DoH trình duyệt qua Registry

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-05` |
| **Tiêu đề / Tóm tắt** | Chống trẻ tự đổi DNS sang `8.8.8.8` hoặc bật "Secure DNS" trên Chrome/Edge để vượt qua DNS Proxy |
| **Điều kiện tiên quyết** | - Đang bật `DNSLockdown` trong `OGKAgent` trên VM. |
| **Dữ liệu kiểm thử** | - **Lệnh thử DNS ngoài:** `nslookup tiktok.com 8.8.8.8`<br>- **Registry:** `HKLM\SOFTWARE\Policies\Google\Chrome` & `Microsoft\Edge` (`DnsOverHttpsMode`) |
| **Các bước thực hiện** | 1. Chạy `nslookup tiktok.com 8.8.8.8` trong CMD trên VM.<br>2. Mở Chrome/Edge kiểm tra `chrome://settings/security` (mục *Use secure DNS*) hoặc tra `reg query` khóa `DnsOverHttpsMode`.<br>3. Chạy `netsh advfirewall firewall show rule name=all | findstr OpenGuardKids_`. |
| **Kết quả mong đợi** | - `nslookup tiktok.com 8.8.8.8` bị **timeout / chặn hoàn toàn** bởi rule Firewall `OpenGuardKids_*` (chặn outbound UDP/TCP 53).<br>- Chrome/Edge khóa tùy chọn Secure DNS (`DnsOverHttpsMode = "off"`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-NET-06 — Chặn DoT (`TCP/853`) & IP DoH công cộng (`443`) + Agent dùng DoH RFC 8484 ổn định

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-06` |
| **Tiêu đề / Tóm tắt** | Chặn ứng dụng gọi thẳng DoT 853 hoặc IP máy chủ DoH (1.1.1.1 / 8.8.8.8) nhưng web hợp lệ vẫn vào bình thường qua DoH nội bộ của Agent |
| **Điều kiện tiên quyết** | - Đang bật `DoHDoTBlocker` và `DNSLockdown` trên VM. |
| **Dữ liệu kiểm thử** | - **Lệnh PowerShell VM:** `Test-NetConnection 1.1.1.1 -Port 853` và `Test-NetConnection 8.8.8.8 -Port 443` |
| **Các bước thực hiện** | 1. Chạy 2 lệnh `Test-NetConnection` kiểm tra cổng `853` (DoT) và IP DoH công cộng `8.8.8.8:443`.<br>2. Mở trình duyệt vào `https://hocmai.vn` hoặc `https://edu.vn`. |
| **Kết quả mong đợi** | - Cả `1.1.1.1:853` và `8.8.8.8:443` đều bị Windows Firewall chặn (`TcpTestSucceeded : False`).<br>- Các trang hợp lệ vẫn mở bình thường vì Agent tự chuyển tiếp DNS qua `DoHUpstreamClient` (`94.140.14.14:443` RFC 8484 TLS 1.2+). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-NET-07 — Khôi phục DNS gốc & Dọn sạch rule `OpenGuardKids_*` khi dừng Agent an toàn

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-07` |
| **Tiêu đề / Tóm tắt** | Khi dừng dịch vụ `OGKAgent` hoặc gỡ cài đặt, máy trẻ không bị mất mạng do kẹt DNS `127.0.0.1` |
| **Điều kiện tiên quyết** | - `OGKAgent` đang bật DNS Proxy & Firewall Lockdown trên VM. |
| **Dữ liệu kiểm thử** | - Dừng Service `net stop OGKAgent` hoặc chạy `uninstall.bat` |
| **Các bước thực hiện** | 1. Dừng hợp lệ `OGKAgent` (`net stop OGKAgent`) hoặc gỡ cài đặt.<br>2. Kiểm tra `ipconfig /all` và `netsh advfirewall firewall show rule name=all | findstr OpenGuardKids_` và thử vào web bình thường. |
| **Kết quả mong đợi** | - `DNS Servers` trên card mạng trả lại DNS gốc ban đầu (hoặc DHCP tự động).<br>- Toàn bộ rule `OpenGuardKids_*` được gỡ sạch, máy trẻ truy cập Internet bình thường. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-NET-08 — Phụ huynh cố tình chặn trang khẩn cấp NT6 (`tongdai111.vn`) nhưng trẻ vẫn truy cập được

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-08` |
| **Tiêu đề / Tóm tắt** | Bảo vệ an toàn trẻ em (NT6): danh sách khẩn cấp có mức ưu tiên cao nhất, không bị chặn kể cả khi bị đưa vào `custom_blocked_domains` |
| **Điều kiện tiên quyết** | - Đang mở **Luật & Lịch** trên Web Phụ huynh và VM đang chạy DNS Proxy. |
| **Dữ liệu kiểm thử** | - **Custom Block trên Web:** Thêm `tongdai111.vn` và `moet.gov.vn` vào danh sách chặn tùy chỉnh<br>- **Lệnh kiểm tra trên VM:** `nslookup tongdai111.vn 127.0.0.1` |
| **Các bước thực hiện** | 1. Trên `PolicyEditorPage`, thử thêm `tongdai111.vn` vào ô **Chặn tên miền** → bấm **Lưu & Áp dụng**.<br>2. Sau khi Agent đồng bộ policy mới, chạy `nslookup tongdai111.vn 127.0.0.1` và mở `https://tongdai111.vn` trên VM. |
| **Kết quả mong đợi** | - Trong `DNSProxyServer.resolve()`, bước kiểm tra `is_always_allowed_domain` / `is_emergency_domain` chạy **trước cả bước đánh giá luật chặn**.<br>- `tongdai111.vn` & `moet.gov.vn` **vẫn phân giải IP và truy cập bình thường**, không bao giờ bị trả `NXDOMAIN`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AG-NET-09 — Mở trang báo (VnExpress) chỉ ghi đúng trang trẻ vào; quảng cáo/theo dõi bị chặn im lặng

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AG-NET-09` |
| **Tiêu đề / Tóm tắt** | Trang báo tự gọi ngầm hàng chục tên miền quảng cáo (`deepintent.com`, `smaato.net`, `rtb.mx`…) và CDN (`vnecdn.net`). Báo cáo chỉ được hiện trang trẻ chủ động mở; quảng cáo bị chặn **không popup** |
| **Điều kiện tiên quyết** | - Agent trực tuyến, DNS Proxy `127.0.0.1:53` đang chạy *(tham chiếu `AG-NET-01`)*.<br>- Nên bấm **Xóa toàn bộ dữ liệu** trước để báo cáo sạch. |
| **Dữ liệu kiểm thử** | - Trang: `https://vnexpress.net`, `https://elearning.vn`<br>- Lệnh: `nslookup ads.deepintent.com 127.0.0.1`, `nslookup sdk.smaato.net 127.0.0.1`, `nslookup s1.vnecdn.net 127.0.0.1` |
| **Các bước thực hiện** | 1. Trên VM mở `vnexpress.net` và `elearning.vn`, cuộn trang khoảng 1 phút.<br>2. Chạy 3 lệnh `nslookup` ở cột Dữ liệu.<br>3. Đợi ≤ 30s cho Agent gửi sự kiện, mở **Báo cáo** của phụ huynh → mục *Top 10 tên miền* và *Tên miền bị chặn*; mở Tray → *Hôm nay em đã dùng gì?*. |
| **Kết quả mong đợi** | - Bước 1: trang hiển thị bình thường (ô quảng cáo có thể trống); **không** có popup NT4 nào cho tên miền quảng cáo.<br>- Bước 2: `deepintent.com`, `smaato.net` → `Non-existent domain` (NXDOMAIN); `s1.vnecdn.net` → có IP (CDN vẫn tải được).<br>- Bước 3: Top tên miền chỉ có `vnexpress.net`, `elearning.vn` (và các trang trẻ thật sự mở); **không** có `deepintent.com`, `smaato.net`, `rtb.mx`, `doubleclick.net`, `vnecdn.net`; danh sách bị chặn cũng không có tên miền quảng cáo.<br>- Nếu phụ huynh thêm `smaato.net` vào **Cho phép**, tên miền đó phân giải lại được nhưng vẫn không vào báo cáo.<br>- Test tự động: `openguard-agent: pytest tests/test_dns_ads_hidden.py -v` (`4 passed`), `openguard-server: pytest tests/test_reports_hide_ad_domains.py -v` (`1 passed`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
