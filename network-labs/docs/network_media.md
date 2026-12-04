# Network Media Analysis: Ethernet (802.3) vs Wi-Fi (802.11) (OGK-110)

Phân tích ảnh hưởng của môi trường truyền dẫn vật lý (**Ethernet có dây** vs **Wi-Fi không dây**) lên từng luồng giao tiếp của OpenGuard Kids.

---

## 1. So sánh cơ chế truy cập đường truyền: CSMA/CD vs CSMA/CA

| Đặc điểm | Ethernet có dây (IEEE 802.3) | Wi-Fi không dây (IEEE 802.11) | Ảnh hưởng tới OpenGuard Kids |
|---|---|---|---|
| **Cơ chế MAC** | **CSMA/CD** (hoặc Full-Duplex Switch không đụng độ) | **CSMA/CA** (tránh đụng độ + bắt tay RTS/CTS, ACK từng frame) | Wi-Fi phát sinh jitter lớn hơn khi nhiều thiết bị dùng chung kênh |
| **Truyền nhận** | Full-duplex điểm–điểm qua Switch | Half-duplex chia sẻ sóng vô tuyến (shared medium) | Độ trễ 2 chiều của Wi-Fi dao động mạnh hơn khi có nhiễu/tường chắn |
| **Tỷ lệ mất gói (BER/Loss)** | Rất thấp (~0% trong LAN chuẩn) | Có thể tăng nhiễu/mất khung L2 -> kích hoạt ARQ retransmission tầng MAC | Làm tăng RTT của TLS handshake và WebSocket keepalive Ping/Pong |

---

## 2. Phân tách ảnh hưởng lên các luồng của OpenGuard Kids

1. **DNS Proxy cục bộ (`127.0.0.1:53` Loopback):**
   - **Không chịu ảnh hưởng** của media (Ethernet hay Wi-Fi) đối với chặng `Browser -> DNSProxyServer`, vì gói UDP đi thẳng qua loopback stack trong nhân Windows (`Software Loopback`).
   - Chỉ chặng phân giải ngược ra Internet (`DoHUpstreamClient -> 94.140.14.14:443`) mới đi qua card mạng vật lý và chịu ảnh hưởng của media khi cache miss.
2. **WebSocket Lệnh khẩn (`lock_now` / `unlock`) & Heartbeat (`:8443`):**
   - **Chịu ảnh hưởng trực tiếp** của media giữa Laptop Trẻ (`192.168.1.101`) và Router (`192.168.1.1`).
   - Khi chuyển sang Wi-Fi yếu/xa AP, RTT tăng và có thể kích hoạt TCP retransmission hoặc reconnect với `compute_backoff_with_jitter()`.

---

## 3. Quy trình & Bảng ghi nhận đo độ trễ thực nghiệm (`measure_emergency_latency.py`)

Chạy công cụ đo độ trễ lệnh khẩn từ máy Agent sang Server trên hai kịch bản nối dây Ethernet và Wi-Fi:

```powershell
cd openguard-kids\network-labs
.\.venv\Scripts\python.exe scripts\measure_emergency_latency.py --base-url https://192.168.1.10:8443 --rounds 5
```

| Kịch bản kết nối | Đường truyền L1/L2 | Kỳ vọng / Đặc trưng đo từ `measure_emergency_latency.py` | Ngưỡng SLA (`< 5s`) |
|---|---|---|---|
| **Loopback Baseline** | RAM Loopback (`127.0.0.1`) | RTT cực nhỏ (`~1–5 ms`), không có nhiễu L1/L2 | Đạt (`< 5000 ms`) |
| **LAN Ethernet (Cắm dây)** | Full-Duplex 802.3 (`100/1000 Mbps`) | RTT rất ổn định (`~1–10 ms`), jitter tối thiểu qua Switch | Đạt (`< 5000 ms`) |
| **Wi-Fi 802.11 (Không dây)** | Shared medium CSMA/CA (2.4 / 5 GHz) | RTT cao và biến thiên hơn (`~5–80+ ms` tùy RSSI/nhiễu kênh + backoff) | Đạt (`< 5000 ms`) |
