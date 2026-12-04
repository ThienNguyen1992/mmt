# Deploy Scenarios: LAN vs VPS, NAT/PAT & Remote Access (OGK-111)

Tài liệu phân tích kỹ thuật NAT/PAT, thiết kế **Agent outbound-only**, so sánh triển khai **LAN** với **VPS**, và so sánh **Port Forwarding** với **VPN** khi phụ huynh theo dõi từ xa.

---

## 1. PAT / NAT Traversal & Kiến trúc Agent `"outbound-only"`

- Router gia đình thực hiện **PAT (Port Address Translation / NAPT)** ánh xạ `(192.168.1.101:src_port)` sang `(WAN_IP:mapped_port)` trong bảng NAT trạng thái.
- Nhờ thiết kế **outbound-only**:
  - Máy trẻ (**Agent**) luôn là bên chủ động khởi tạo kết nối TCP+TLS ra ngoài tới `Server:8443` cho cả **REST API** (Heartbeat, Event Batch, Policy Pull) lẫn **WebSocket** (`wss://.../ws/commands`).
  - Lệnh khẩn (`lock_now`, `unlock`, `add_minutes`) đi ngược về Agent ngay trên phiên TCP/WebSocket đang mở sẵn qua entry NAT có trạng thái `ESTABLISHED` -> **không cần mở port (Port Forwarding) trên router phía máy trẻ** và hoạt động xuyên nhiều lớp NAT (kể cả CGNAT 4G/5G).

---

## 2. So sánh Kịch bản Triển khai: (a) LAN vs (b) VPS Lab Public IP + NAT

| Tiêu chí | (a) LAN Private (`192.168.1.10:8443`) | (b) VPS Public IP + NAT (`<VPS_IP>:8443`) |
|---|---|---|
| **Địa chỉ & Hop** | 1 hop L2/L3 nội bộ (`192.168.1.101 -> .10`), không qua WAN NAT tới Server | Đa hop qua Router NAT gia đình -> ISP Gateway -> Internet -> Cloud/VPS (~6–15+ hops) |
| **Độ trễ RTT Heartbeat** | Cực thấp (`~1–10 ms` tùy Ethernet/Wi-Fi) | Phụ thuộc tuyến ISP (`~20–60+ ms` trong nước) |
| **Độ sẵn sàng ngoài nhà** | Cần phụ huynh mở Port Forwarding hoặc VPN về nhà mới xem được từ xa | Truy cập từ mọi nơi (4G/Wi-Fi công cộng) không cần mở cổng router gia đình |
| **Bảo mật & Chứng chỉ** | Tự ký CA/SAN IP nội bộ + **SHA-256 Pinning** | Domain/Public IP TLS 1.2+ + Pinning + Rate Limiting FastAPI |

---

## 3. Port Forwarding vs VPN cho Phụ huynh truy cập Dashboard từ xa

| Phương án | Cơ chế | Ưu điểm | Nhược điểm / Rủi ro |
|---|---|---|---|
| **Port Forwarding (`WAN:8443 -> 192.168.1.10:8443`)** | Mở NAT tĩnh trên Router gia đình | Không cần cài app VPN trên điện thoại; kiểm tra bằng `check_port_forwarding.py` | Bộc lộ cổng `:8443` ra Internet, thất bại nếu ISP cấp **CGNAT** (`100.64.0.0/10`) |
| **VPN riêng (WireGuard / Tailscale)** | Tạo đường hầm mã hóa L3 nối điện thoại vào LAN nhà | Không mở cổng public lên WAN, xuyên được CGNAT | Phụ huynh phải bật client VPN khi truy cập từ xa |
