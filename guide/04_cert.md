# 🔐 Giải Thích Thư Mục `certs/` (6 File Chứng Chỉ & Khóa Mã Hóa)

Trong `openguard-server/certs/` có tổng cộng **6 file**, được chia thành **2 lớp bảo mật độc lập**:
- **4 file TLS / HTTPS (`ca.key`, `ca.crt`, `server.key`, `server.crt`)**: bảo vệ **đường truyền mạng (TLS 1.2+ & Certificate Pinning)**.
- **2 file Ed25519 (`policy_ed25519_private.pem`, `policy_ed25519_public.pem`)**: bảo vệ **tính toàn vẹn của dữ liệu Policy** ở tầng ứng dụng.

---

## 🧭 Sơ Đồ Tầng Bảo Mật & Trao Đổi

```mermaid
flowchart TB
    subgraph Server["⚙️ OpenGuard Kids Server (openguard-server/certs/)"]
        CA["ca.key + ca.crt<br/>(Root CA tự ký)"]
        SRV["server.key + server.crt<br/>(HTTPS / WSS Server)"]
        ED["policy_ed25519_private.pem<br/>+ policy_ed25519_public.pem"]
    end

    subgraph Transport["🔒 Tầng Transport (TLS 1.2+ trên TCP)"]
        TLS["Handshake HTTPS / WSS<br/>Server gửi server.crt<br/>Agent kiểm tra ca.crt + SHA-256(server.crt)"]
    end

    subgraph App["📦 Tầng Application (Payload JSON & SQLite Cache)"]
        SIGN["Server ký Policy JSON bằng Ed25519 Private Key<br/>Agent xác thực chữ ký bằng Ed25519 Public Key"]
    end

    subgraph Agent["💻 Windows Agent (Máy trẻ)"]
        AG_TLS["certs/ca.crt + certs/server.crt<br/>(Đóng gói sẵn trong Setup.zip)"]
        AG_PUB["policy_public_key_pem<br/>(Nhận khi POST /enroll/device)"]
    end

    SRV --> TLS --> AG_TLS
    ED --> SIGN --> AG_PUB
```

---

## 1. Danh Sách & Nội Dung 6 File Trong `certs/`

| # | Tên file | Thuật toán / Định dạng | Nội dung bên trong (đọc hiểu) | Ai giữ? |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `ca.key` | RSA 2048-bit (PKCS#8 PEM) | **Khóa bí mật của Root CA** (`OpenGuard Kids Lab Root CA`), dùng để ký phát hành `server.crt`. | 🔒 Chỉ Server |
| 2 | `ca.crt` | X.509 Certificate (PEM) | **Chứng chỉ công khai của Root CA** (chứa Public Key CA, tên tổ chức, hạn dùng 3×365 ngày). | Server + Agent |
| 3 | `server.key` | RSA 2048-bit (PKCS#8 PEM) | **Khóa bí mật của máy chủ TLS**, chứng minh danh tính Server khi bắt tay HTTPS/WSS. | 🔒 Chỉ Server |
| 4 | `server.crt` | X.509 Certificate (PEM) | **Chứng chỉ công khai của Server** (chứa Public Key Server, danh sách SAN: `localhost`, `127.0.0.1`, IP LAN/Hyper-V..., hạn 365 ngày, được ký bởi `ca.key`). | Server + Agent + Trình duyệt |
| 5 | `policy_ed25519_private.pem` | Ed25519 Private Key (PKCS#8 PEM) | **Khóa bí mật ký Policy**. Server dùng để tạo chữ ký số cho từng bản luật (`Policy.signature`). | 🔒 Chỉ Server |
| 6 | `policy_ed25519_public.pem` | Ed25519 Public Key (SubjectPublicKeyInfo PEM) | **Khóa công khai xác minh Policy**. Agent dùng để kiểm tra chữ ký của `content_json`. | Server + Agent |

> [!CAUTION]
> Các file `.key` (`ca.key`, `server.key`) và `policy_ed25519_private.pem` là **khóa bí mật**, tuyệt đối không đóng gói vào file cài đặt cho máy trẻ và không commit lên Git public.

---

## 2. Khi Nào Tạo 6 File Đó?

1. **4 file TLS (`ca.key`, `ca.crt`, `server.key`, `server.crt`):**
   - Được tạo bởi script `openguard-server/scripts/generate_lab_certs.py` khi **dựng môi trường lần đầu** (hoặc khi cần thêm IP/DNS mới vào SAN, hoặc khi chứng chỉ hết hạn).
   - Ví dụ lệnh sinh lại kèm IP máy host:
     ```bash
     python scripts/generate_lab_certs.py --ip 172.27.32.1 --ip 192.168.100.1
     ```
2. **2 file Ed25519 (`policy_ed25519_private.pem`, `policy_ed25519_public.pem`):**
   - Được **tự động sinh nếu chưa tồn tại** bởi hàm `get_policy_keys()` → `ensure_ed25519_keypair(...)` trong `app/core/security.py`.
   - Thời điểm sinh: ngay lần đầu Server cần **ký policy** (`sign_policy`) hoặc có máy trẻ **ghép đôi** (`POST /enroll/device`).

---

## 3. Dùng Để Làm Gì? Validate & Trao Đổi Ở Tầng Nào, Ở Đâu?

### A. Tầng Transport / Bảo Mật Đường Truyền (TLS 1.2+ trên TCP, trước HTTP & WebSocket)
Dùng **4 file**: `ca.key`, `ca.crt`, `server.key`, `server.crt`.

- **Ở phía Server (`uvicorn`):**
  - Chạy với `--ssl-keyfile certs/server.key --ssl-certfile certs/server.crt`.
  - Khi bất kỳ client nào (Trình duyệt Web hoặc Agent) kết nối tới port `8443`, Server gửi `server.crt` trong bước **TLS Handshake** và dùng `server.key` để chứng minh mình là chủ sở hữu hợp pháp của chứng chỉ đó.
- **Đóng gói cho Agent (`GET /enroll/agent-bundle` trong `app/routers/enroll.py`):**
  - Server chỉ copy **2 file công khai** `ca.crt` và `server.crt` vào `OpenGuardKids-Agent-Setup.zip` để cài lên máy trẻ.
- **Validate ở phía Agent (`agent/core/cert_pinning.py`):**
  - Mỗi lần Agent gọi HTTPS (`/enroll`, `/policy`, `/events`) hoặc mở WebSocket WSS (`/commands/ws/{device_id}`), Agent thực hiện **2 lớp kiểm tra**:
    1. **Kiểm tra chuỗi CA (`ca.crt`):** xác nhận `server.crt` đúng là do `OpenGuard Kids Lab Root CA` ký, không phải chứng chỉ giả.
    2. **Certificate Pinning (`server.crt`):** tính `SHA-256` fingerprint của chứng chỉ mà Server vừa gửi qua mạng rồi so sánh với `SHA-256` của file `certs/server.crt` đang lưu trên máy trẻ. Nếu lệch (ví dụ bị tấn công MITM / proxy chặn HTTPS), Agent **ngắt kết nối ngay lập tức**.

### B. Tầng Application / Bảo Mật Dữ Liệu Policy (Payload JSON & SQLite Cache)
Dùng **2 file**: `policy_ed25519_private.pem`, `policy_ed25519_public.pem`.

- **Ký ở phía Server (`app/core/security.py` → `sign_policy`):**
  - Mỗi khi phụ huynh cập nhật luật (`POST /policy/{device_id}`), Server chuẩn hóa `content_json` và ký bằng `policy_ed25519_private.pem` để tạo trường `signature` lưu vào bảng `policies`.
- **Trao đổi khi ghép đôi (`POST /enroll/device` trong `app/routers/enroll.py`):**
  - Khi máy trẻ enroll thành công, Server gửi nội dung `policy_ed25519_public.pem` trong trường `policy_public_key_pem` của response. Agent lưu khóa công khai này vào `agent_config.json`.
- **Validate ở phía Agent (`agent/core/policy_enforcer.py` → `verify_policy_signature_pem`):**
  - **Khi nhận policy mới từ Server (`GET /policy/{device_id}`)** và **khi đọc lại policy từ SQLite `policy_cache` lúc khởi động / mất mạng**: Agent đều dùng `policy_public_key_pem` để xác thực chữ ký Ed25519 trên `content_json`.
  - **Ý nghĩa:** Dù trẻ có quyền mở được file SQLite cục bộ và tự sửa `quota_weekday_min` hoặc xóa danh sách web bị chặn, chữ ký sẽ không còn khớp với Public Key → Agent **từ chối áp dụng** dữ liệu bị chỉnh sửa trái phép.
