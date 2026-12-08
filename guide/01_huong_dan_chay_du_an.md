# 01 — Hướng dẫn Start Dự án: WSL (Server) + Windows (React Web) + Hyper-V (Agent)

Tài liệu hướng dẫn trọn bộ từng bước khởi chạy **OpenGuard Kids** trên **cùng 1 PC** theo mô hình chuẩn để quay video demo an toàn (khóa màn hình thật, bật Firewall/DNS Proxy trong máy ảo Hyper-V mà không ảnh hưởng Windows thật):

| Thành phần | Chạy ở đâu | Địa chỉ / Cổng | Nhiệm vụ |
|---|---|---|---|
| **Backend Server (`openguard-server`)** | **WSL2 (Ubuntu)** | `https://0.0.0.0:8443` | FastAPI API, SQLite WAL (`$HOME/openguard_wsl.db`), TLS 1.2+, WebSocket, ký Policy Ed25519 |
| **Bridge mạng + React UI (`openguard-web`)** | **Windows Host** | `http://localhost:5173` + `portproxy :8443` | Giao diện Web Phụ huynh/Trẻ em, nút tải bộ cài Agent `.zip` & cầu nối vào WSL |
| **Agent + DNS Proxy + Tray (`openguard-agent`)** | **Hyper-V VM (Windows)** | `127.0.0.1:53`, `:17321` | Thực thi khóa máy thật (`LockWorkStation`), chặn app SHA-256, DNS Proxy, Firewall `netsh` |

---

## Bước 1 — Chọn Ubuntu làm WSL mặc định & lấy IP kết nối

Mở **PowerShell (quyền Administrator)** trên **Windows Host**:

```powershell
# 1.1. Kiểm tra danh sách WSL distro; đặt Ubuntu làm mặc định (tránh docker-desktop)
wsl -l -v
wsl --set-default Ubuntu

# 1.2. Lấy IP của card vEthernet (Default Switch) — IP mà Hyper-V VM gọi ra Windows Host
ipconfig
# (Tìm mục "Ethernet adapter vEthernet (Default Switch)", ghi lại IPv4 Address -> đặt là <HOST_VETH_IP>, vd: 172.21.192.1)

# 1.3. Lấy IP hiện tại của WSL Ubuntu (xem số sau chữ "inet", vd 172.20.87.77 -> đặt là <WSL_IP>)
wsl -d Ubuntu ip -4 addr show eth0
```

> **Lưu ý sau khi reboot Windows:** `<WSL_IP>` và `<HOST_VETH_IP>` có thể thay đổi sau khi khởi động lại máy. Nếu Hyper-V mất kết nối sau reboot, chạy lại Bước 1 & Bước 2 để cập nhật IP mới.

---

## Bước 2 — Mở cầu nối mạng trên Windows Host (Portproxy + Firewall)

Trong **PowerShell (quyền Administrator)** trên **Windows Host** (thay `<WSL_IP>` bằng IP ở Bước 1.3):

```powershell
# Đảm bảo dịch vụ IP Helper đang chạy (bắt buộc cho portproxy)
Start-Service iphlpsvc

# Xóa rule cũ nếu có (lần đầu sẽ báo "The system cannot find the file specified." -> bình thường, bỏ qua)
netsh interface portproxy delete v4tov4 listenport=8443 listenaddress=0.0.0.0

# Chuyển tiếp cổng 8443 từ Windows Host -> Server trong WSL Ubuntu
netsh interface portproxy add v4tov4 listenport=8443 listenaddress=0.0.0.0 connectport=8443 connectaddress=<WSL_IP>

# Mở Windows Firewall inbound TCP 8443 & 5173 cho Hyper-V VM đi qua
netsh advfirewall firewall delete rule name="OpenGuardServer_8443"
netsh advfirewall firewall add rule name="OpenGuardServer_8443" dir=in action=allow protocol=TCP localport=8443
netsh advfirewall firewall delete rule name="OpenGuardWeb_5173"
netsh advfirewall firewall add rule name="OpenGuardWeb_5173" dir=in action=allow protocol=TCP localport=5173

# Xác nhận cầu nối đã lên (phải thấy dòng: 0.0.0.0  8443  <WSL_IP>  8443)
netsh interface portproxy show all
```

---

## Bước 3 — Khởi chạy Backend Server trong WSL2 Ubuntu (`:8443`)

Mở **Ubuntu WSL2** (`wsl -d Ubuntu`):

```bash
cd /mnt/c/Users/ad/Documents/working/university/MMT/openguard-kids/openguard-server

# 3.1. Cài Python venv/pip trên Ubuntu (chỉ cần nếu Ubuntu mới tinh chưa có python3-venv)
sudo apt update && sudo apt install -y python3-venv python3-pip

# 3.2. Tạo môi trường venv Linux riêng cho WSL (chỉ làm lần đầu)
python3 -m venv .venv_wsl
./.venv_wsl/bin/pip install -e ../openguard-shared
./.venv_wsl/bin/pip install -r requirements.txt

# 3.3. Tạo .env (nếu chưa có) & thay placeholder CHANGE_ME_ bằng khóa ngẫu nhiên
[ -f .env ] || cp .env.example .env
./.venv_wsl/bin/python -c 'import base64, os, secrets; from pathlib import Path; p = Path(".env"); txt = p.read_text(encoding="utf-8"); txt = txt.replace("SECRET_KEY=CHANGE_ME_RANDOM_64_HEX_CHARS", f"SECRET_KEY={secrets.token_hex(32)}").replace("AES_GCM_KEY_B64=CHANGE_ME_BASE64_32_BYTES_KEY", f"AES_GCM_KEY_B64={base64.b64encode(os.urandom(32)).decode()}").replace("DEVICE_SECRET_PEPPER=CHANGE_ME_RANDOM_64_HEX_CHARS", f"DEVICE_SECRET_PEPPER={secrets.token_hex(32)}"); p.write_text(txt, encoding="utf-8"); print("OK: .env keys ready")'

# 3.4. Sinh TLS certs CÓ KÈM SAN IP <HOST_VETH_IP> để Hyper-V VM xác thực TLS & Pinning thành công
./.venv_wsl/bin/python scripts/generate_lab_certs.py --ip <HOST_VETH_IP>

# 3.5. Seed dữ liệu mẫu vào DB native Linux ($HOME/openguard_wsl.db — tránh lỗi lock WAL trên /mnt/c)
DATABASE_URL="sqlite:////$HOME/openguard_wsl.db" ./.venv_wsl/bin/python scripts/seed_demo_data.py

# 3.6. Chạy Backend HTTPS TLS 1.2+
DATABASE_URL="sqlite:////$HOME/openguard_wsl.db" ./.venv_wsl/bin/uvicorn app.main:app --host 0.0.0.0 --port 8443 --ssl-keyfile certs/server.key --ssl-certfile certs/server.crt
```

- **Kiểm tra từ Windows Host:** mở Git Bash chạy `curl -k https://localhost:8443/health` → trả về `{"status":"ok"}`.
- **Kiểm tra từ Hyper-V VM:** mở PowerShell/CMD trong VM chạy `curl.exe -k https://<HOST_VETH_IP>:8443/health` → trả về `{"status":"ok"}`.

---

## Bước 4 — Khởi chạy React Web UI trên Windows Host (`http://localhost:5173`)

Mở **Git Bash Terminal** trên **Windows Host**:

```bash
cd /c/Users/ad/Documents/working/university/MMT/openguard-kids/openguard-web
npm.cmd install   # chỉ cần chạy lần đầu
npm.cmd run dev
```

Mở trình duyệt Chrome/Edge trên **Windows Host** vào **`http://localhost:5173`** (hoặc từ bên trong **Hyper-V VM** vào **`http://<HOST_VETH_IP>:5173`** để tải bộ cài trực tiếp trên máy trẻ):
1. Có 2 tài khoản seed sẵn:
   - **Quản trị viên (`admin`)**: `admin@example.com` / `AdminPassword123!` — **chỉ** dùng để tạo tài khoản **Phụ huynh** mới và tạo **hồ sơ bé** cho Phụ huynh.
   - **Phụ huynh (`parent`)**: `phuhuynh.demo@example.com` / `DemoPassword123!` — dùng để tạo bé, tạo mã ghép đôi, tải bộ cài Agent `.zip` và quản lý thiết bị.
2. Đăng nhập bằng tài khoản **Phụ huynh**, trên thẻ của một trẻ (ví dụ **Bé An** hoặc **Bé Minh**), đảm bảo ô **Cam kết & Tuân thủ** đã tick → bấm **`+ Mã ghép đôi`** để lấy mã 8 ký tự.
3. Nhập `<HOST_VETH_IP>` (mặc định `172.21.192.1`) vào ô IP Server → bấm **`⬇ Tải bộ cài Agent (.zip)`** để tải về `OpenGuardKids-Agent-Setup.zip`.

---

## Bước 5 — Tải & Cài đặt 1 chạm trên Hyper-V VM (Không cần Python / Không copy code)

1. Trong **Hyper-V VM**, mở trình duyệt vào `http://<HOST_VETH_IP>:5173` → đăng nhập → bấm **`+ Mã ghép đôi`** để lấy mã 8 ký tự → bấm **`⬇ Tải bộ cài Agent (.zip)`** tải về `OpenGuardKids-Agent-Setup.zip`.
2. Giải nén toàn bộ file `.zip` vào một thư mục trên Hyper-V VM (ví dụ `C:\OpenGuardKids\`), bên trong có sẵn **`OGKAgent.exe`**, **`setup.bat`** và **`certs/`**.
3. Chuột phải vào **`setup.bat`** → chọn **Run as administrator** → nhập **mã ghép đôi 8 ký tự**.
4. `OGKAgent.exe --enroll` tự động xác thực `ca.crt`/`server.crt`, ghép đôi và mở luôn 2 cửa sổ **`OGKAgent.exe --runtime`** + **`OGKAgent.exe --tray`**!
5. Quay lại Web `http://localhost:5173` bấm **F5** sẽ thấy thiết bị mới hiện **Online** màu xanh lá.

*(Nếu sau khi tắt máy ảo muốn mở lại Agent thủ công trong VM:)*
- Cửa sổ Administrator: `OGKAgent.exe --runtime`
- Cửa sổ User session: `OGKAgent.exe --tray`

---

## Phụ lục A — Chạy nhanh không cần WSL / Hyper-V (Dev tại chỗ trên Windows)

Nếu bạn chỉ muốn code/test nhanh trên 1 máy Windows (không cần test khóa màn hình thật trong VM):
- **Server:** trong `openguard-kids/openguard-server` chạy `./.venv/Scripts/uvicorn.exe app.main:app --host 0.0.0.0 --port 8443 --ssl-keyfile certs/server.key --ssl-certfile certs/server.crt`
- **React:** `cd openguard-kids/openguard-web && npm.cmd run dev`
- **Agent an toàn (không đổi DNS card mạng thật):** `cd openguard-kids/openguard-agent && ./.venv/Scripts/python.exe -m agent.service.agent_runtime --no-dns`

---

## Phụ lục B — Chạy toàn bộ Automated Tests & Build Check

```bash
# 1. openguard-shared (7 tests)
cd openguard-kids/openguard-shared && ./.venv/Scripts/black.exe --check . && ./.venv/Scripts/ruff.exe check . && ./.venv/Scripts/pytest.exe -v

# 2. openguard-server (101 tests)
cd ../openguard-server && ./.venv/Scripts/pytest.exe -v

# 3. openguard-agent (124 tests)
cd ../openguard-agent && ./.venv/Scripts/black.exe --check agent tests && ./.venv/Scripts/ruff.exe check agent tests && ./.venv/Scripts/pytest.exe -v

# 4. network-labs (39 tests)
cd ../network-labs && ./.venv/Scripts/black.exe --check scripts tests && ./.venv/Scripts/ruff.exe check scripts tests && ./.venv/Scripts/pytest.exe -v

# 5. openguard-web (React production build)
cd ../openguard-web && npm.cmd run build
```
