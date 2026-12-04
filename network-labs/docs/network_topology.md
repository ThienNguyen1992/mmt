# Physical & Logical Network Topology — OpenGuard Kids (OGK-108)

Tài liệu thiết kế mô hình mạng triển khai thực tế trong mạng gia đình / phòng Lab (tách khỏi `localhost` sang các thiết bị vật lý thật trong cùng LAN hoặc qua NAT/VPS).

---

## 1. Physical Topology (Star Topology)

Mọi thiết bị kết nối theo mô hình hình sao (**Star Topology**) qua Router gia đình (Gateway + Wi-Fi Access Point + Switch + DHCP + NAT/PAT):

```text
                       [ Internet / ISP WAN ]
                                  |
                         (NAT/PAT + Firewall)
                                  |
                      [ Router Gia dinh (AP) ]
                          192.168.1.1 /24
              +-------------------+-------------------+
              |                   |                   |
       (Ethernet LAN)        (Wi-Fi 802.11)      (Wi-Fi 802.11)
              |                   |                   |
     [ PC Phu huynh ]      [ Laptop Tre #1 ]   [ Dien thoai PH ]
     192.168.1.10          192.168.1.101       192.168.1.102
     Server + Dashboard    Agent + DNS Proxy   Browser Dashboard
     TCP :8443 (TLS)       127.0.0.1:53        HTTPS -> .10:8443
```

---

## 2. Logical IP Addressing Table (`192.168.1.0/24`)

- **Network Address:** `192.168.1.0`
- **Subnet Mask / Prefix:** `255.255.255.0` (`/24`)
- **Broadcast Address:** `192.168.1.255`
- **Usable Host Range:** `192.168.1.1` – `192.168.1.254` (`254` hosts)

| Thiết bị | Vai trò | IP / Subnet Mask | Gateway | Ghi chú |
|---|---|---|---|---|
| **Router gia đình** | Gateway + NAT/PAT + DHCP + Wi-Fi AP | `192.168.1.1` / `255.255.255.0` | — | Network `192.168.1.0`, Broadcast `192.168.1.255` |
| **PC Phụ huynh (Server + Dashboard)** | Chạy FastAPI/Uvicorn TLS `:8443` | `192.168.1.10` (Static/Reservation) | `192.168.1.1` | Cần IP tĩnh (DHCP Reservation) để Agent kết nối lại sau reboot |
| **Laptop Trẻ #1 (Agent)** | Chạy Windows Service + DNS Proxy | `192.168.1.101` (DHCP) | `192.168.1.1` | DNS nội bộ trỏ về `127.0.0.1`; gọi Server qua `192.168.1.10:8443` |
| **Điện thoại Phụ huynh** | Truy cập Dashboard qua Wi-Fi | `192.168.1.102` (DHCP) | `192.168.1.1` | Truy cập `https://192.168.1.10:8443/dashboard` |

---

## 3. Liên kết với quy hoạch Subnetting `/25` (`OGK-109`)

Khi triển khai mô hình cô lập L2/VLAN trong báo cáo mở rộng:
- **Khu vực Phụ huynh / Server:** `192.168.1.0/25` (`192.168.1.1` – `192.168.1.126`, 126 usable hosts, Broadcast `192.168.1.127`).
- **Khu vực Thiết bị Trẻ em:** `192.168.1.128/25` (`192.168.1.129` – `192.168.1.254`, 126 usable hosts, Broadcast `192.168.1.255`).
