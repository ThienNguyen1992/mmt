# Liên hệ đồ án OpenGuard Kids với nội dung môn Mạng máy tính

Tài liệu này nối **từng bài giảng trong thư mục `docs/ly_thuyet/`** với **chỗ cụ thể trong đồ án** (mã nguồn, tài liệu, test case) để dùng khi viết báo cáo và trả lời vấn đáp. Mỗi mục có cấu trúc: *lý thuyết đã học → đồ án áp dụng ở đâu → cách chứng minh / hỏi đáp gợi ý*.

> **Nguyên tắc dùng tài liệu này:** chỉ nêu những điểm đồ án **thực sự dùng hoặc có liên quan trực tiếp**. Điểm nào đồ án *không* hiện thực (ví dụ CSMA/CD, RIP/OSPF) được ghi rõ ở [mục 11](#11-những-phần-lý-thuyết-đồ-án-không-hiện-thực) để tránh trả lời sai khi vấn đáp.

---

## 0. Bảng tổng hợp nhanh

| Bài giảng (file trong `ly_thuyet/`) | Khái niệm chính | Chỗ đồ án áp dụng nổi bật |
| --- | --- | --- |
| `02a.OSI TCP-IP.pptx` | OSI 7 tầng, TCP/IP 4 tầng, đóng gói dữ liệu | `network_constants.py` (ánh xạ OSI cho 4 thành phần, 5 luồng mạng); TLS ở tầng trình diễn |
| `02b.IPsubnetting.pptx` | IPv4, NetID/HostID, subnet mask, chia subnet | IP `Default Switch` của Hyper-V, loopback `127.0.0.1`, địa chỉ riêng, SAN IP trong chứng chỉ |
| `03.Application layer.pptx` | Client–server/P2P, DHCP, DNS, socket TCP/UDP | DNS Proxy `127.0.0.1:53`, REST + WebSocket `:8443`, IPC `:17321`, đổi/khôi phục DNS |
| `04.Transport layer.pptx` | Dồn/phân kênh, UDP, RDT, TCP, bắt tay 3 bước, điều khiển luồng/tắc nghẽn | UDP cho DNS, TCP cho API/WebSocket, `idempotency_key`, backoff + jitter, giới hạn lô |
| `05.Network layer.pptx` | Datagram, bảng định tuyến, ICMP, NAT | `network_diag.py` (gateway, ping, ARP), Agent chủ động kết nối ra vì NAT |
| `06a. Link layer.pptx` | Phát hiện lỗi, ARP, Ethernet, CSMA/CD | Bảng ARP trong chẩn đoán mạng; so sánh checksum với băm/chữ ký số |
| `07.Device.pptx` | Hub, bridge, switch, router, miền đụng độ/broadcast | Virtual Switch của Hyper-V, vị trí bắt gói Wireshark, tường lửa trên máy trẻ |
| `07b. SoDoMang.doc` | Sơ đồ mạng và thiết bị (firewall, switch, AP) | Tính năng URL/Web filtering của firewall cứng ↔ lọc DNS trên máy trẻ |
| `08. Networking Media.pptx` | Cáp đồng trục/xoắn/quang, không dây | Trẻ rút cáp / tắt Wi-Fi → chế độ ngoại tuyến + fail-closed |
| `10. Firewall.doc` | Kiến trúc firewall, bảo mật HĐH, tấn công ứng dụng web | `firewall_zones.md`, Windows Firewall `OpenGuardKids_*`, chống IDOR/XSS/SQLi/CSRF |

---

## 1. Mô hình OSI & TCP/IP, đóng gói dữ liệu (`02a`)

### Lý thuyết đã học
- OSI 7 tầng (Application, Presentation, Session, Transport, Network, Data link, Physical) và TCP/IP 4 tầng (Application, Transport, Internet, Network Interface).
- **Đóng gói (encapsulation):** dữ liệu tầng trên được thêm header ở mỗi tầng; PDU lần lượt là *data → segment → packet → frame → bits*.

### Đồ án áp dụng
| Thành phần đồ án | Giao thức / cổng | Tầng OSI (theo `network_constants.py`) |
| --- | --- | --- |
| REST API (`/auth`, `/policy`, `/events`...) | HTTP trên **TLS 1.2+**, TCP `8443` | Application (7) + Presentation (6, TLS) |
| WebSocket lệnh khẩn | RFC 6455 nâng cấp từ HTTP, TCP `8443` | Application (7) |
| DNS Proxy | RFC 1035, UDP/TCP `53` | Application (7) trên Transport UDP |
| IPC Tray ↔ Service | HTTP loopback, TCP `17321` + `X-IPC-Token` | Application (7) |
| Kênh phân giải upstream | DoH RFC 8484, TCP `443` tới `94.140.14.14` | Application (7) trên TLS |

- **Ví dụ đóng gói một lần heartbeat:** JSON (dữ liệu) → HTTP request → TLS record → **segment TCP** (cổng đích `8443`) → **gói IP** (IP máy trẻ → IP máy chủ) → **frame Ethernet** (MAC máy trẻ → MAC gateway/switch ảo).
- **Ví dụ đóng gói một truy vấn DNS:** bản tin DNS (RFC 1035) → **datagram UDP** (cổng đích `53`) → gói IP tới `127.0.0.1` (loopback, không ra ngoài card mạng).
- Bảng 5 luồng giao tiếp và ánh xạ OSI nằm trong `openguard-agent/agent/core/network_constants.py` (`ALL_COMPONENTS`, `ALL_FLOWS`) và `docs/networking_final_checklist.md`.

### Hỏi đáp gợi ý
- *TLS thuộc tầng nào?* TCP/IP không có tầng trình diễn nên TLS nằm ở **Application**; trong OSI xếp ở **Presentation** (mã hóa/biểu diễn dữ liệu). Đồ án ghi cả hai cách.
- *Vì sao DNS Proxy không đi ra card mạng?* Vì địa chỉ đích `127.0.0.1` là loopback; gói không xuống tầng liên kết dữ liệu thật.

---

## 2. Địa chỉ IPv4 và chia subnet (`02b`)

### Lý thuyết đã học
- Địa chỉ IPv4 gồm NetID + HostID, phân biệt bằng **subnet mask**; địa chỉ mạng (HostID = 0), địa chỉ broadcast (HostID = 1).
- Mục tiêu chia subnet: giảm số node mỗi mạng, tăng thông lượng và **bảo mật**, dễ quản trị, tránh lãng phí địa chỉ.

### Đồ án áp dụng
- **Mạng lab Hyper-V:** server chạy trên máy host, VM trẻ truy cập qua IP của card `vEthernet (Default Switch)` — ví dụ `172.20.160.1` trong `guide/01_huong_dan_chay_du_an.md`, gọi là `<HOST_VETH_IP>`. Host và VM nằm cùng một subnet nội bộ, thuộc dải địa chỉ riêng `172.16.0.0/12`.
- **Vận dụng trực tiếp phép tính NetID (đã cài đặt trong `network_diag.py`):** `is_same_subnet(ip_a, ip_b, netmask)` ghép IP với subnet mask để lấy NetID rồi kiểm tra IP thứ hai có nằm trong mạng đó không; `analyze_subnet(gateway_ip, server_host)` tìm card mạng có subnet chứa default gateway, trả về IP cục bộ, mask, địa chỉ mạng (CIDR) và cho biết **máy chủ OpenGuard có cùng subnet với máy trẻ không**. Nút *Kiểm tra kết nối mạng* của Tray dùng kết quả này để gợi ý "khác mạng, nhờ bố mẹ kiểm tra lại địa chỉ máy chủ" khi IP của Default Switch đã đổi (test: `tests/test_network_diag_subnet.py`).
- **IP thay đổi sau khi reboot host** → phải sinh lại chứng chỉ với SAN IP mới (`openguard-server/scripts/generate_lab_certs.py --ip <HOST_VETH_IP>`); test case tương ứng: `AG-INS-EDGE-05`.
- **Loopback `127.0.0.1` / `::1`:** DNS Proxy và IPC chỉ lắng nghe trên loopback → máy khác trong cùng subnet **không** truy cập được (mô hình "chỉ nội bộ" tương tự lợi ích bảo mật của việc tách mạng).
- **Ví dụ tính toán cho báo cáo:** với `172.20.160.1` thuộc lớp B (lý thuyết phân lớp), NetID mặc định `172.20.0.0`; nếu dùng mask khác `/16` thì phải tính theo số bit mượn. Khi báo cáo nên ghi rõ **mask thực tế** đọc từ `ipconfig` thay vì suy đoán.

### Hỏi đáp gợi ý
- *Vì sao máy trẻ phải biết địa chỉ server?* Vì Agent kết nối tới IP cố định của server (cùng subnet trong lab); IP này được nhúng vào `setup.bat` khi tải bộ cài (`server_host` chỉ nhận IP/hostname hợp lệ, xem `PAR-OV-EDGE-04`).

---

## 3. Tầng ứng dụng (`03`)

### 3.1. Mô hình Client–Server và Peer-to-peer
- **Lý thuyết:** server luôn sống, địa chỉ cố định; hai client **không** liên lạc trực tiếp với nhau. P2P: mỗi bên vừa là client vừa là server.
- **Đồ án:** hoàn toàn là **client–server**. Server FastAPI (`:8443`) cố định; Agent và Web Dashboard đều là client. Phụ huynh bấm "Khóa ngay" trên Web **không** gửi thẳng tới máy trẻ mà đi qua server rồi mới đẩy xuống Agent (kênh WebSocket) — đúng mô tả "2 client không liên lạc trực tiếp".

### 3.2. DHCP (Discover → Offer → Request → Ack)
- **Lý thuyết:** client chưa có IP gửi **DHCP Discover** (UDP broadcast) → server **Offer** → client **Request** → server **Ack**, kèm *subnet mask, default gateway, DNS server, lease time*; còn có **Nak** và **Release**.
- **Đồ án áp dụng:**
  - VM trong Hyper-V nhận IP, gateway và DNS qua DHCP của Default Switch.
  - Agent **sao lưu cấu hình DNS gốc** do DHCP cấp rồi đặt DNS của card mạng về `127.0.0.1` (`netsh_config`), và **khôi phục** khi dừng Agent an toàn hoặc sau khi crash (`AG-NET-01`, `AG-NET-07`, `AG-NET-EDGE-06`).
  - IP/gateway có **thời hạn thuê (lease)** nên thay đổi theo reboot; `network_diag.get_default_gateway_ip()` đọc gateway hiện tại từ `route print` thay vì giả định cố định.

### 3.3. DNS
- **Lý thuyết:** phân giải tên miền ↔ IP (RFC 1034/1035); cơ sở dữ liệu phân tán dạng **cây domain**; truy vấn qua **UDP cổng 53**, TCP dùng cho cập nhật (zone transfer); truy vấn **đệ quy** và **tuần tự**; có **caching** theo TTL; ban đầu là file `hosts`.
- **Đồ án áp dụng — đây là phần ăn khớp nhất:**

| Khái niệm lý thuyết | Chỗ trong đồ án |
| --- | --- |
| Gói tin DNS theo RFC 1035 | `core/dns_proxy/dns_packet.py` tự phân tích bằng `struct`, có chặn vòng lặp con trỏ nén `0xC0` (`AG-NET-EDGE-05`) |
| UDP cổng 53 | `core/dns_proxy/server.py` dùng `socket.SOCK_DGRAM`, `bind`, `recvfrom(4096)`, `sendto` |
| TCP khi cần | Chuyển sang TCP/53 khi cờ `TC=1` (gói bị cắt) — mở rộng của RFC 1035, test `AG-NET-EDGE-05` |
| Cây tên miền, tên miền con | Chặn một miền thì chặn cả **mọi tên miền con**; so khớp ở `domain_matcher.py` |
| Server đệ quy / client | Windows (resolver) hỏi DNS Proxy cục bộ như một **local DNS server**; Proxy tiếp tục hỏi upstream (qua DoH `94.140.14.14`) — chuỗi *client → local DNS → upstream* giống sơ đồ phân giải đệ quy |
| Mã trả lời | `NXDOMAIN` cho miền bị chặn; `NODATA` cho `AAAA`/`HTTPS` để trẻ không vòng qua IPv6/HTTP3 |
| Bản ghi CNAME | Ép SafeSearch: trả `CNAME` sang `forcesafesearch.google.com`... (`AG-NET-03`) |
| Caching | Xóa cache DNS Windows và cache LRU ngay khi đổi luật để luật mới có hiệu lực tức thì (`AG-NET-EDGE-03`) |
| File `hosts` (lịch sử DNS) | `HostsGuard` phát hiện chỉnh sửa `hosts` vì có thể dùng để **ghi đè kết quả DNS** (`AG-NET-EDGE-01`) |

- **Cách chứng minh khi demo:** `nslookup <miền-bị-chặn> 127.0.0.1` → `NXDOMAIN`; `nslookup -type=AAAA www.google.com 127.0.0.1` → `NODATA`; chụp Wireshark gói truy vấn UDP/53 (Phụ lục A, mục 11 của báo cáo).

### 3.4. Lập trình socket (Winsock, TCP/UDP)
- **Lý thuyết:** socket là "cánh cửa" giữa ứng dụng và tầng vận chuyển; mô hình **UDP** (server tạo socket ở một cổng, không bắt tay) và **TCP** (listen → accept → gửi/nhận); Windows dùng **Winsock API**.
- **Đồ án áp dụng:**
  - DNS Proxy: socket **UDP** (`AF_INET`/`AF_INET6`, `SOCK_DGRAM`), dùng cờ Winsock `SIO_UDP_CONNRESET` để không bị ngắt vòng lặp khi client đóng đột ngột.
  - IPC: `ThreadingHTTPServer` lắng nghe **TCP** `127.0.0.1:17321`.
  - Kênh lệnh khẩn: Agent mở kết nối **WebSocket** (thư viện `websocket`) tới `wss://<server>:8443/commands/ws/{device_id}` trên nền TCP + TLS.

### Hỏi đáp gợi ý
- *Vì sao DNS dùng UDP?* Câu hỏi–đáp ngắn, không cần bắt tay; mất gói thì client hỏi lại. Đồ án dùng UDP làm mặc định và TCP khi gói bị cắt.
- *Nếu trẻ đặt DNS thủ công thì sao?* Tường lửa chặn UDP/TCP 53 ra ngoài (`AG-NET-05`), nên trẻ phải đi qua DNS Proxy.

---

## 4. Tầng vận chuyển (`04`)

### 4.1. Dồn kênh/phân kênh và cổng
- **Lý thuyết:** header tầng transport mang *source port* và *destination port* để chuyển segment đúng socket.
- **Đồ án:** trên cùng một máy trẻ, ba dịch vụ phân biệt bằng cổng: `53` (DNS), `17321` (IPC), và cổng `8443` ở server. Bảng cổng nằm ở `network_constants.py`.

### 4.2. UDP vs TCP
| Tiêu chí (bài giảng) | UDP | TCP | Đồ án chọn |
| --- | --- | --- | --- |
| Kết nối | Không bắt tay, mỗi gói độc lập | Có bắt tay 3 bước, có trạng thái | DNS → UDP; API, WebSocket, IPC → TCP |
| Tin cậy | Có thể mất / sai thứ tự | Đáng tin cậy, đúng thứ tự | Lệnh khẩn, chính sách, sự kiện cần tin cậy → TCP |
| Tốc độ / overhead | Nhanh, header nhỏ | Chậm hơn do xác nhận | DNS cần nhanh → UDP |

### 4.3. Bắt tay 3 bước, đóng kết nối, điều khiển luồng, tắc nghẽn
- **Lý thuyết:** `SYN → SYN/ACK → ACK`; đóng kết nối bằng `FIN/ACK`; **window size** để người nhận báo lượng dữ liệu nhận được; kiểm soát tắc nghẽn giảm tốc khi mạng quá tải.
- **Đồ án áp dụng:** mọi kết nối tới `:8443` đều trải qua bắt tay 3 bước trước khi TLS bắt đầu; có thể quan sát bằng Wireshark (bộ lọc `tcp.port == 8443`) để chèn vào báo cáo.

### 4.4. Truyền dữ liệu tin cậy (RDT) và liên hệ ở **tầng ứng dụng**
Bài giảng RDT (số thứ tự, ACK, timeout, truyền lại, pipeline) giải thích *vì sao* TCP tin cậy. Ở đồ án, TCP đã lo phần này, nhưng **ý tưởng tương tự được lặp lại ở tầng ứng dụng** vì máy trẻ có thể mất mạng hàng giờ hoặc hàng ngày:

| Ý tưởng RDT / TCP | Tương đương trong đồ án | Chỗ xem |
| --- | --- | --- |
| Số thứ tự để phát hiện gói trùng khi truyền lại | `idempotency_key` (UUIDv4) trên mỗi sự kiện; server bỏ qua khóa đã có và trả `skipped_duplicates` | `tc_agent_enforcement_02` (`AG-ENF-EDGE-02`) |
| Bộ đệm gửi chờ xác nhận | Bảng `pending_events` trong SQLite WAL ở máy trẻ | `docs/database.md` |
| Truyền lại khi timeout, tránh dồn tắc | **Exponential backoff + jitter** (tối đa 600 giây); cách ly lô sau nhiều lần thất bại (`quarantine`) | `core/backoff.py`, `AG-ENF-EDGE-02/06` |
| Pipeline / gửi theo cửa sổ | Gửi sự kiện theo **lô 50**; server nhận tối đa 200 mỗi lần | `core/sync_client.py` (`batch_size=50`), `core/event_queue.py`, `report_outline.md` mục 3.3 |
| Điều khiển luồng (người nhận giới hạn) | Giới hạn `Content-Length` IPC `65536` byte; giới hạn kích thước lô | `AG-TRAY-EDGE-05` |
| Keep-alive / phát hiện đứt kết nối | Heartbeat (mặc định 20 giây); thiết bị coi là online nếu thấy trong 120 giây | `config.py`, `PAR-OV-01` |

> **Lưu ý khi vấn đáp:** đây là **phép tương tự ở tầng ứng dụng**, không phải cài đặt lại TCP. Jitter trong backoff giải quyết bài toán "nhiều Agent cùng thử lại một lúc" (thundering herd), giống tinh thần tránh tắc nghẽn trong bài giảng.

---

## 5. Tầng mạng (`05`)

### 5.1. Datagram network và bảng định tuyến
- **Lý thuyết:** Internet dùng **datagram**: router không lưu trạng thái kết nối, chuyển tiếp theo địa chỉ đích dựa vào **bảng định tuyến** (Destination Network, Subnet mask, Next hop, Interface); định tuyến tĩnh và động (Distance Vector như RIP, Link State như OSPF).
- **Đồ án áp dụng:** máy trẻ cần biết **default gateway** để ra ngoài subnet. `network_diag.get_default_gateway_ip()` chạy `route print 0.0.0.0` để lấy dòng định tuyến mặc định — chính là mục "Destination 0.0.0.0 / Next hop = gateway" trong bảng định tuyến lý thuyết.

### 5.2. ICMP
- **Lý thuyết:** ICMP (protocol = 1) báo lỗi (không tới được mạng/host/cổng, timeout) và **echo request/reply (ping)**, đóng gói trong gói IP.
- **Đồ án áp dụng:** `network_diag.ping_host()` chạy `ping`, phân tích kết quả cả tiếng Anh lẫn tiếng Việt (tỷ lệ mất gói, độ trễ trung bình). Từ đó nút **Kiểm tra kết nối mạng** của Tray phân loại lỗi theo hướng *từ dưới lên*:

```
Gateway ping được?  ──không──▶  lan_down    (mất kết nối LAN / gateway)
        │có
Internet (8.8.8.8) ping được? ──không──▶  wan_down    (mất Internet)
        │có
Server :8443 kết nối TCP được? ──không──▶  server_down (máy chủ OpenGuard không phản hồi)
        │có
                                     healthy
```

  (`classify_connectivity(gateway_ok, internet_ok, server_ok)` trong `network_diag.py`; test `AG-TRAY-EDGE-04`). Cách xử lý "kiểm tra từng tầng" này đúng tinh thần mô hình phân tầng ở bài `02a`.

### 5.3. NAT (đặc biệt là Overloading NAT / PAT)
- **Lý thuyết:** NAT đổi địa chỉ riêng ↔ công cộng; *Overloading NAT* ánh xạ nhiều IP nội bộ vào một IP công cộng bằng cặp `<IP, port>`; **bên ngoài không thể chủ động tạo kết nối vào bên trong**.
- **Đồ án áp dụng — giải thích một quyết định thiết kế quan trọng:**
  - Máy trẻ ở sau router/NAT của gia đình (hoặc Default Switch của Hyper-V, vốn cũng NAT).
  - Vì bên ngoài không chủ động mở kết nối vào máy trẻ được, **Agent luôn chủ động kết nối ra server**: heartbeat định kỳ và một kênh **WebSocket duy trì liên tục** để nhận lệnh khẩn `lock_now`/`unlock`/`add_minutes`/`wipe_local_cache`. Server không bao giờ "gọi vào" máy trẻ.
  - Khi máy trẻ ngoại tuyến, lệnh được giữ ở `pending_commands` và giao ở heartbeat kế tiếp (`PAR-OV-EDGE-07`).

### Hỏi đáp gợi ý
- *Vì sao dùng WebSocket thay vì để server gọi vào Agent?* Do NAT: kết nối phải do phía trong khởi tạo; WebSocket giữ một kết nối TCP sống để server đẩy lệnh với độ trễ `< 5s`.

---

## 6. Tầng liên kết dữ liệu (`06a`)

### 6.1. Phát hiện lỗi (parity, checksum, CRC) ↔ toàn vẹn dữ liệu ở đồ án
- **Lý thuyết:** parity, checksum (cộng các khối k bit rồi lấy bù 1) và CRC dùng để **phát hiện lỗi ngẫu nhiên** khi truyền; frame Ethernet có trường **FCS**.
- **Đồ án áp dụng:** các cơ chế này do hạ tầng mạng (card mạng, TCP, UDP) tự thực hiện, đồ án không cài lại. Nhưng đồ án cần một mức bảo vệ **cao hơn** vì kẻ tấn công có chủ đích có thể sửa dữ liệu *và* tính lại checksum:

| Mục tiêu | Cơ chế lý thuyết (lỗi ngẫu nhiên) | Cơ chế đồ án (kẻ tấn công cố ý) |
| --- | --- | --- |
| Phát hiện dữ liệu bị đổi | Checksum/CRC | **Ed25519**: chính sách có chữ ký, Agent từ chối bản bị sửa (`PAR-POL-EDGE-03`) |
| Nhận diện tệp thực thi | — | **SHA-256** của file `.exe`, đổi tên vẫn nhận ra (`AG-ENF-07`) |
| Chống kẻ đứng giữa | — | **TLS 1.2+** và **ghim chứng chỉ** bằng SHA-256 (`AG-INS-EDGE-02`) |
| Bí mật dữ liệu lưu trữ | — | **AES-256-GCM**, DPAPI (`AG-INS-03`) |

  > **Điểm nên nói khi vấn đáp:** checksum chỉ chống *lỗi*, không chống *tấn công*; vì vậy đồ án dùng hàm băm mật mã và chữ ký số.

### 6.2. ARP
- **Lý thuyết:** ARP ánh xạ IP → MAC trong cùng LAN bằng **ARP Request** (broadcast `ff-ff-ff-ff-ff-ff`) và **ARP Reply** (unicast); kết quả lưu trong **bảng ARP (cache)**.
- **Đồ án áp dụng:** `network_diag.get_arp_table()` đọc `arp -a` (IP, MAC, loại động/tĩnh) để đưa vào kết quả chẩn đoán mạng. Gateway có trong bảng ARP nghĩa là máy trẻ đã "nói chuyện" được ở tầng 2 với gateway. Kết quả chẩn đoán trả thêm trường `gateway_mac` (hàm `find_gateway_mac`) để thấy rõ cặp **IP gateway ↔ MAC gateway** như trong cơ chế ARP của bài giảng; đây chỉ là thông tin chẩn đoán, chưa có cảnh báo ARP spoofing (xem mục 11).

### 6.3. Ethernet, CSMA/CD
- **Lý thuyết:** frame Ethernet gồm preamble, MAC đích, MAC nguồn, type, dữ liệu, FCS; CSMA/CD để xử lý đụng độ trên đường truyền chia sẻ.
- **Đồ án:** môi trường lab là mạng ảo (vEthernet) nên CSMA/CD không đóng vai trò thực tế; đồ án chỉ *sử dụng* tầng này, không hiện thực lại (xem [mục 11](#11-những-phần-lý-thuyết-đồ-án-không-hiện-thực)).

---

## 7. Thiết bị mạng (`07`) và sơ đồ mạng (`07b`)

### Lý thuyết đã học
- **Hub** phát tín hiệu ra mọi cổng; **bridge/switch** học bảng **MAC – Port** và chuyển có chọn lọc; **router** nối các mạng logic bằng địa chỉ IP; phân biệt **miền đụng độ** và **miền broadcast** (switch chia miền đụng độ, router chia miền broadcast); VLAN.

### Đồ án áp dụng
- **Hyper-V Default Switch** là một switch ảo: VM và host kết nối qua nó; switch học địa chỉ MAC từng cổng, nên **VM chỉ thấy lưu lượng của mình** (khác với hub).
  - *Hệ quả thực hành:* khi quay demo bắt gói, nên bắt **trong VM** hoặc trên card `vEthernet (Default Switch)` của host để thấy đúng gói TLS/WebSocket/DNS (Phụ lục A, mục 11).
- **Router/NAT:** host đóng vai trò gateway cho VM (xem mục 5.3).
- **Tường lửa trên máy trẻ (thiết bị bảo mật ở mức endpoint):** bài `07b` giới thiệu thiết bị firewall phần cứng với các tính năng *Stateful Packet Inspection, URL Filtering, Web Content Filtering, Intrusion Detection/Prevention*. Đồ án thực hiện phiên bản **mềm, ở cấp máy trẻ**:

| Tính năng firewall phần cứng (bài `07b`) | Tương đương trong đồ án |
| --- | --- |
| URL / Web Content Filtering | DNS Proxy lọc 6 danh mục + Custom Allow/Block; trả `NXDOMAIN` |
| Packet filtering (chặn theo cổng/giao thức) | Windows Firewall `OpenGuardKids_*` chặn UDP/TCP 53 ra ngoài, DoT `853`, IP DoH công cộng |
| Phát hiện bất thường | Phát hiện VPN/Proxy, bảo vệ `hosts`, cảnh báo `DeviceAlert` |
| Quản lý băng thông, QoS | *(không áp dụng)* |

---

## 8. Phương tiện truyền dẫn (`08`)

- **Lý thuyết:** cáp đồng trục, cáp xoắn UTP/STP (RJ-45), cáp quang, truyền dẫn vô tuyến (chuẩn wireless).
- **Liên hệ đồ án:** đây là tầng Physical, không do phần mềm đồ án quyết định. Điểm liên quan duy nhất là **hành vi của trẻ**: rút cáp mạng hoặc tắt Wi-Fi để lách luật. Hệ thống xử lý bằng chế độ **ngoại tuyến**: Agent vẫn áp chính sách từ bộ đệm, vẫn đếm giờ, đệm sự kiện; mất kết nối từ **3 ngày** thì **fail-closed có giới hạn** (`AG-ENF-EDGE-01`, `AG-ENF-EDGE-09`). Lập luận này dùng được trong báo cáo mục 3.5.

---

## 9. Tường lửa, bảo mật hệ điều hành và ứng dụng web (`10`)

### 9.1. Kiến trúc firewall (Dual-homed host, Screened host, Screened subnet)
- **Lý thuyết:** các kiến trúc đặt **bastion host** và **perimeter network (DMZ)** để cô lập mạng nội bộ; dịch vụ kém tin cậy đặt ở vùng ngoại vi; hạn chế dịch vụ cho phép giữa các vùng.
- **Đồ án áp dụng:** tường lửa của đồ án là **host-based theo vùng** thay vì mạng ngoại vi — xem `docs/firewall_zones.md`:

| Vùng (Zone) | Đích | Hành động | Ý nghĩa |
| --- | --- | --- | --- |
| Loopback | `127.0.0.1`, `::1` — TCP/UDP `53`, TCP `17321` | Cho phép | DNS Proxy và IPC nội bộ |
| Trusted Server | `<ServerIP>` — TCP `8443` | Cho phép | Heartbeat, chính sách, WebSocket |
| Trusted DoH upstream | `94.140.14.14` — TCP `443` | Cho phép | Kênh phân giải của Agent |
| Blocked public DNS | Mọi nơi — UDP/TCP `53` | **Chặn** | Chặn `8.8.8.8`, `1.1.1.1`... |
| Blocked DoT/DoH | TCP `853`, IP bootstrap DoH `443` | **Chặn** | Chống né lọc DNS |

  Nguyên tắc "chỉ mở những gì tin cậy, chặn các kênh né tránh" tương đồng với cách các kiến trúc firewall trong bài hạn chế dịch vụ giữa các vùng.

### 9.2. Gợi ý bảo mật cho Bastion Host / Hệ điều hành
Bài giảng khuyến nghị: cấm tài khoản người dùng không cần thiết, tắt dịch vụ thừa, vá lỗi, ghi log hệ thống, tắt routing, cập nhật phần mềm, kiểm tra hệ thống thường xuyên.

| Khuyến nghị trong bài | Chỗ trong đồ án |
| --- | --- |
| Giảm bề mặt tấn công, tắt dịch vụ thừa | Server chỉ mở `8443`; DNS Proxy/IPC chỉ lắng nghe loopback; Docker chạy người dùng không đặc quyền (`USER openguard`) |
| Ghi nhật ký hành động (log) | Bảng `audit_logs` ghi ai–lúc nào–IP–giá trị cũ/mới; trẻ xem được (NT5) |
| Cấu hình sai HĐH là lỗi phổ biến | Agent **phát hiện tài khoản trẻ thuộc nhóm Administrators** (`S-1-5-32-544`) và cảnh báo phụ huynh (`AG-PROT-03`) |
| Phân quyền đúng | NTFS ACL chỉ `SYSTEM` và `Administrators` được truy cập thư mục dữ liệu (`AG-INS-04`); service chạy `LocalSystem`, tự khởi động lại khi bị kill (`AG-PROT-01`) |
| Chứng thực tập trung / quản lý phiên | Phiên cookie 12 giờ, thu hồi phía server khi đăng xuất, TOTP 2FA |

### 9.3. Tấn công ứng dụng web (bài `10`) ↔ biện pháp của đồ án

| Kiểu tấn công trong bài | Mô tả ngắn | Biện pháp / chỗ kiểm chứng trong đồ án |
| --- | --- | --- |
| **Hidden Manipulation / Parameter Tampering** (sửa trường ẩn, URL, HTTP header) | Kẻ tấn công thay giá trị client gửi lên | Server **không tin dữ liệu từ client**: mọi truy vấn lọc theo `Child.parent_id == parent.id`; kiểm tra chủ sở hữu ở tầng truy vấn → **chống IDOR** (trả `404`/`403`), test `PAR-OV-EDGE-05`, `CV-EDGE-01`, `AUTO-02` |
| **Cookie Poisoning** | Giả mạo / chiếm phiên | Cookie `HttpOnly`, `Secure`, `SameSite=Lax`; phiên có thể thu hồi phía server; token CSRF gắn với phiên (`AUTH-SESS-EDGE-01/03`) |
| **Cross-Site Scripting** | Chèn mã script vào trang | React tự escape; trang `/transparency` của Agent escape mọi chuỗi từ thiết bị; test chống Stored XSS `PAR-REP-EDGE-03`, `CV-EDGE-05` |
| **SQL Injection** | Chèn câu lệnh SQL qua dữ liệu nhập | SQLAlchemy truy vấn tham số hóa; có test với chuỗi tấn công trong ô email (`AUTO-02`) |
| **Stealth Commanding** (chèn lệnh) | Chèn lệnh hệ điều hành qua tham số | Tham số `server_host` ghép vào `setup.bat` chỉ nhận IP/hostname hợp lệ, chặn `cmd.exe` (`PAR-OV-EDGE-04`, HTTP 422) |
| **Buffer Overflow** | Tràn bộ đệm | Python có quản lý bộ nhớ; ngoài ra có **giới hạn đầu vào**: chống vòng lặp con trỏ nén DNS (`AG-NET-EDGE-05`), giới hạn `Content-Length` IPC 64 KB (`AG-TRAY-EDGE-05`), giới hạn kích thước lô sự kiện |
| **Forceful Browsing** (truy cập trực tiếp tài nguyên ẩn) | Đoán đường dẫn không được hiển thị | Quyền kiểm tra ở **phía server** chứ không chỉ ẩn nút giao diện; `child-view` gọi API phụ huynh nhận `403` (`CV-EDGE-03`), phụ huynh gọi `/admin/*` nhận `403` (`ADMIN-EDGE-06`) |
| **Backdoor and Debug Options** | Cổng hậu/tùy chọn debug còn sót | Nguyên tắc minh bạch NT1: **không có chế độ chạy ngầm**; Tray không có nút Thoát; `TrayWatchdog` dừng giám sát nếu Tray biến mất |
| **3rd Party Misconfiguration** | Cấu hình sai thành phần bên thứ ba | Kiểm tra cấu hình bằng test (`test_ogk086_packaging_server.py`: Dockerfile non-root, cổng 8443, mount certs) |
| **Known Vulnerability Protection** (quét cổng bằng Nmap/Netcat) | Kẻ tấn công quét cổng và dịch vụ | Chỉ `8443` mở ra ngoài; các cổng khác chỉ loopback |

### Hỏi đáp gợi ý
- *Vì sao ẩn nút trên giao diện là chưa đủ?* Theo mục Hidden Manipulation/Forceful Browsing: client có thể bị sửa. Đồ án kiểm tra quyền ở server và có test IDOR/RBAC.
- *Vì sao không chỉ dựa vào firewall?* Firewall chặn kênh né DNS, nhưng vẫn cần chữ ký chính sách, ACL thư mục, phát hiện admin, v.v. — **phòng thủ nhiều lớp**, đúng tinh thần bài giảng.

---

## 10. Bảng "Câu hỏi vấn đáp ↔ Bài giảng ↔ Chỗ trả lời"

| # | Câu hỏi có thể gặp | Bài giảng | Trả lời ngắn / tìm ở đâu |
| --- | --- | --- | --- |
| 1 | Hệ thống dùng những giao thức nào, ở tầng nào? | `02a` | Bảng mục 1; `network_constants.py` |
| 2 | Tại sao DNS Proxy dùng UDP, còn API dùng TCP? | `03`, `04` | Mục 3.3 và 4.2 |
| 3 | Agent đổi DNS của máy trẻ như thế nào và khôi phục ra sao? | `03` (DHCP/DNS) | `AG-NET-01`, `AG-NET-07` |
| 4 | Vì sao lệnh khẩn đi qua WebSocket do Agent kết nối ra? | `05` (NAT) | Mục 5.3 |
| 5 | Mạng chập chờn thì sự kiện có bị đếm trùng không? | `04` (RDT) | `idempotency_key`, mục 4.4 |
| 6 | Làm sao biết máy trẻ mất mạng do gateway, Internet hay server? | `05` (ICMP, định tuyến) | `network_diag.py`, mục 5.2 |
| 7 | Chặn DNS thì trẻ có đổi sang DoH/DoT/VPN né được không? | `10` (firewall) | `firewall_zones.md`, `AG-NET-05/06`, `AG-NET-EDGE-02` |
| 8 | Chính sách bị sửa tay trên máy trẻ thì sao? | `06a` (kiểm tra lỗi) | Ed25519, `PAR-POL-EDGE-03`; so sánh với checksum ở mục 6.1 |
| 9 | Phụ huynh A có xem được dữ liệu của phụ huynh B không? | `10` (tấn công web) | IDOR, mục 9.3 |
| 10 | Vì sao ghim chứng chỉ và dùng TLS? | `02a` (tầng 6), `10` | `AG-INS-EDGE-02`; mục 1 và 9 |
| 11 | Chạy thử trên VM thì bắt gói ở đâu để thấy đúng lưu lượng? | `07` (switch) | Mục 7: bắt trong VM hoặc trên card `vEthernet` |

---

## 11. Những phần lý thuyết đồ án KHÔNG hiện thực

Để trả lời trung thực khi vấn đáp:

| Nội dung bài giảng | Tình trạng trong đồ án |
| --- | --- |
| CSMA/CD, ALOHA, TDM/FDM/CDMA, Token Passing (`06a`) | Không hiện thực — thuộc tầng liên kết do phần cứng/driver xử lý |
| Parity, Hamming, CRC tự cài (`06a`) | Không cài lại; dùng cơ chế sẵn có của hạ tầng, bổ sung băm/chữ ký mật mã ở tầng ứng dụng |
| Định tuyến động RIP/OSPF/BGP, cấu hình NAT thủ công (`05`) | Không cấu hình router; đồ án chỉ *quan sát* (gateway, `route print`) và chịu ảnh hưởng của NAT |
| Tự viết TCP / RDT / Go-Back-N / Selective Repeat (`04`) | Dùng TCP của hệ điều hành; chỉ áp dụng **ý tưởng** (số thứ tự → `idempotency_key`, truyền lại → backoff) ở tầng ứng dụng |
| DHCP server / DHCP client tự viết (`03`) | Không viết; chỉ phụ thuộc DHCP của Hyper-V và biết sao lưu/khôi phục cấu hình DNS do DHCP cấp |
| Kiến trúc firewall có DMZ (screened subnet) (`10`) | Không dựng DMZ; dùng tường lửa theo vùng **ngay trên máy trẻ** |
| Chống tấn công ARP spoofing (`06a`) | Chưa có; chỉ đọc bảng ARP để chẩn đoán — ghi nhận như hướng phát triển |
| Cáp quang/UTP, chuẩn Wi-Fi (`08`) | Ngoài phạm vi phần mềm |

---

## 12. Gợi ý đưa vào báo cáo

- **Mục 2.1 (Kiến trúc):** chèn bảng ánh xạ OSI ở mục 1 của tài liệu này.
- **Mục 3.2–3.4 (Vòng đời & giao thức):** dùng mục 4.4 (RDT ↔ `idempotency_key`/backoff) và mục 5.3 (NAT ↔ WebSocket chủ động).
- **Mục 3.6 (DNS Proxy):** dùng bảng mục 3.3.
- **Chương 5 (Bảo mật):** dùng bảng mục 9.3 để liên hệ trực tiếp với bài `10`.
- **Phụ lục A (ảnh/Wireshark):** dùng mục 4.3 (bắt tay 3 bước, bộ lọc `tcp.port == 8443`) và mục 7 (bắt gói đúng vị trí).

---

*Nguồn đối chiếu: các bài giảng trong `docs/ly_thuyet/`; mã nguồn `openguard-agent/agent/core/` (`network_constants.py`, `network_diag.py`, `dns_proxy/`, `firewall/`), `docs/firewall_zones.md`, `docs/networking_final_checklist.md`, `docs/report_outline.md` và bộ test case trong `guide/Testcase/`.*
