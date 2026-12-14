# 01 — Hướng dẫn Khởi chạy Dự án (`OpenGuard Kids`)

Tài liệu chia rõ **2 hướng chạy Server** (cùng kết hợp **React Web** trên Windows và **máy trẻ trên Hyper-V VM** để test khóa màn hình, DNS Proxy, Firewall an toàn):

| Hướng | Backend Server (`:8443`) | React Web (`:5173`) | Máy trẻ (Agent + Tray) | Phù hợp khi |
|---|---|---|---|---|
| **Hướng 1 (Khuyên dùng)** | **Windows Host** (`openguard.db`) | **Windows Host** | **Hyper-V VM** | Gọn nhất, giống Server thật, mở DBeaver xem DB live không bị lock, không cần `portproxy` |
| **Hướng 2** | **WSL2 Ubuntu** (`$HOME/openguard_wsl.db`) | **Windows Host** | **Hyper-V VM** | Muốn mô phỏng Server chạy trên Linux Ubuntu |

---

## Chuẩn bị chung (Làm 1 lần trên Windows Host)

### 1. Lấy IP kết nối từ Hyper-V VM về máy Host
Mở **PowerShell** hoặc **CMD** trên **Windows Host**:
```powershell
ipconfig
```
Tìm mục **`Ethernet adapter vEthernet (Default Switch)`** → ghi lại dòng `IPv4 Address` (ví dụ `172.20.160.1`) — gọi là **`<HOST_VETH_IP>`**.

> **Lưu ý:** IP này có thể thay đổi sau khi reboot Windows. Nếu Hyper-V VM mất kết nối sau khi khởi động lại, chạy `ipconfig` kiểm tra lại `<HOST_VETH_IP>`.

### 2. Mở Windows Firewall cho cổng `8443` (Server) và `5173` (Web)
Mở **PowerShell (Run as administrator)** trên **Windows Host** (chỉ cần làm 1 lần):
```powershell
netsh advfirewall firewall delete rule name="OpenGuardServer_8443"
netsh advfirewall firewall add rule name="OpenGuardServer_8443" dir=in action=allow protocol=TCP localport=8443
netsh advfirewall firewall delete rule name="OpenGuardWeb_5173"
netsh advfirewall firewall add rule name="OpenGuardWeb_5173" dir=in action=allow protocol=TCP localport=5173

# Nếu Hyper-V VM báo Timeout cổng 8443 do Windows Firewall chặn nhầm python.exe ở mạng Public, chạy thêm:
Get-NetFirewallRule | Where-Object { $_.DisplayName -like "*python*" -and $_.Action -eq "Block" } | Remove-NetFirewallRule
```

---

## Hướng 1 (Khuyên dùng) — Chạy Server + Web trực tiếp trên Windows Host

*(Nếu trước đó bạn từng chạy Hướng 2 và có `portproxy` cổng `8443`, mở PowerShell Admin gỡ bỏ 1 lần để tránh đụng cổng: `netsh interface portproxy delete v4tov4 listenport=8443 listenaddress=0.0.0.0`.)*

### Bước 1.1 — Khởi chạy Backend Server (`:8443`)
Mở **Git Bash** trên **Windows Host**:
```bash
cd /c/Users/ad/Documents/working/university/MMT/openguard-kids/openguard-server

# (Chỉ làm lần đầu) Tạo .venv, cài thư viện & sinh khóa .env
python -m venv .venv
./.venv/Scripts/pip.exe install -e ../openguard-shared
./.venv/Scripts/pip.exe install -r requirements.txt
[ -f .env ] || cp .env.example .env

# Sinh TLS certs kèm SAN IP <HOST_VETH_IP> (thay bằng IP thực tế từ ipconfig)
./.venv/Scripts/python.exe scripts/generate_lab_certs.py --ip <HOST_VETH_IP>

# Seed dữ liệu sạch (1 Phụ huynh + 1 Bé An trống) — hoặc bỏ cờ --fresh-minimal để seed đầy đủ dữ liệu mẫu
./.venv/Scripts/python.exe scripts/seed_demo_data.py --fresh-minimal

# Chạy Server HTTPS TLS 1.2+ (--reload tự nạp lại khi sửa code)
./.venv/Scripts/uvicorn.exe app.main:app --host 0.0.0.0 --port 8443 --ssl-keyfile certs/server.key --ssl-certfile certs/server.crt --reload
```

### Bước 1.2 — Khởi chạy React Web UI (`:5173`)
Mở **Git Bash thứ 2** trên **Windows Host**:
```bash
cd /c/Users/ad/Documents/working/university/MMT/openguard-kids/openguard-web
npm.cmd install   # chỉ cần chạy lần đầu
npm.cmd run dev
```

- Mở trình duyệt trên **Windows Host**: **`http://localhost:5173`**
- Database dùng trực tiếp tại `openguard-kids/openguard.db` (mở xem live bằng DBeaver thoải mái).

---

## Hướng 2 — Chạy Server trên WSL2 Ubuntu + Web trên Windows Host

### Bước 2.1 — Chọn Ubuntu làm WSL mặc định & mở cầu nối `portproxy`
Mở **PowerShell (Run as administrator)** trên **Windows Host**:
```powershell
wsl -l -v
wsl --set-default Ubuntu

# Lấy IP eth0 của WSL Ubuntu (ghi lại số sau "inet", gọi là <WSL_IP>)
wsl -d Ubuntu ip -4 addr show eth0

Start-Service iphlpsvc
netsh interface portproxy delete v4tov4 listenport=8443 listenaddress=0.0.0.0
netsh interface portproxy add v4tov4 listenport=8443 listenaddress=0.0.0.0 connectport=8443 connectaddress=<WSL_IP>
netsh interface portproxy show all
```

### Bước 2.2 — Khởi chạy Backend Server trong WSL2 Ubuntu (`:8443`)
Mở **Ubuntu WSL2** (`wsl -d Ubuntu`):
```bash
cd /mnt/c/Users/ad/Documents/working/university/MMT/openguard-kids/openguard-server

# (Chỉ làm lần đầu) Cài venv & dependencies Linux
sudo apt update && sudo apt install -y python3-venv python3-pip
python3 -m venv .venv_wsl
./.venv_wsl/bin/pip install -e ../openguard-shared
./.venv_wsl/bin/pip install -r requirements.txt
[ -f .env ] || cp .env.example .env

# Sinh TLS certs kèm SAN IP <HOST_VETH_IP>
./.venv_wsl/bin/python scripts/generate_lab_certs.py --ip <HOST_VETH_IP>

# Seed dữ liệu vào DB native Linux ($HOME/openguard_wsl.db — tránh lỗi lock WAL trên /mnt/c)
DATABASE_URL="sqlite:////$HOME/openguard_wsl.db" ./.venv_wsl/bin/python scripts/seed_demo_data.py --fresh-minimal

# Chạy Backend HTTPS
DATABASE_URL="sqlite:////$HOME/openguard_wsl.db" ./.venv_wsl/bin/uvicorn app.main:app --host 0.0.0.0 --port 8443 --ssl-keyfile certs/server.key --ssl-certfile certs/server.crt --reload
```

### Bước 2.3 — Khởi chạy React Web UI (`:5173`)
Chạy giống **Bước 1.2** trên Windows Host (`cd openguard-web && npm.cmd run dev`).

---

## Cài đặt & Chạy Agent trên Máy trẻ (Hyper-V VM)

*(Áp dụng chung cho cả Hướng 1 và Hướng 2 — không cần cài Python hay copy source code vào máy ảo)*

1. Mở trình duyệt trong **Hyper-V VM** vào **`http://<HOST_VETH_IP>:5173`**.
2. Đăng nhập tài khoản Phụ huynh mẫu (`phuhuynh.demo@example.com` / `DemoPassword123!`) hoặc bấm **Chưa có tài khoản? Đăng ký** để tạo mới.
3. Ở thẻ **Cam kết & Tuân thủ**, tick xác nhận đồng ý theo Nghị định 13/2023.
4. Trên thẻ của bé (ví dụ **Bé An**), bấm **`+ Mã ghép đôi`** để lấy **mã 8 ký tự**.
5. Nhập **`<HOST_VETH_IP>`** vào ô IP Server → bấm **`⬇ Tải bộ cài Agent (.zip)`** để tải `OpenGuardKids-Agent-Setup.zip`.
6. Giải nén toàn bộ file `.zip` vào một thư mục trên Hyper-V VM (ví dụ `C:\OpenGuardKids\`).
7. Chuột phải **`setup.bat`** → **Run as administrator** → nhập **mã ghép đôi 8 ký tự**.
   - Script sẽ tự ghép đôi, siết quyền ACL, cài Windows Service **`OGKAgent`** (tự bật lại khi bị tắt) và mở **`OGKAgentTray.exe`** ở khay hệ thống.
8. Quay lại trang Web bấm **F5** sẽ thấy thiết bị mới hiện chấm xanh lá **`Đang hoạt động`**.

---

## Phụ lục — Chạy toàn bộ Automated Tests & Build Check

```bash
# 1. openguard-shared
cd openguard-kids/openguard-shared && ./.venv/Scripts/black.exe --check . && ./.venv/Scripts/ruff.exe check . && ./.venv/Scripts/pytest.exe -v

# 2. openguard-server
cd ../openguard-server && ./.venv/Scripts/black.exe --check app tests scripts && ./.venv/Scripts/ruff.exe check app tests scripts && ./.venv/Scripts/pytest.exe -v

# 3. openguard-agent
cd ../openguard-agent && ./.venv/Scripts/black.exe --check agent scripts && ./.venv/Scripts/ruff.exe check agent tests scripts && ./.venv/Scripts/pytest.exe -v

# 4. network-labs
cd ../network-labs && ./.venv/Scripts/black.exe --check scripts tests && ./.venv/Scripts/ruff.exe check scripts tests && ./.venv/Scripts/pytest.exe -v

# 5. openguard-web (React production build)
cd ../openguard-web && npm.cmd run build

# 6. Build lại bộ đôi OGKAgent.exe + OGKAgentTray.exe khi sửa code Agent
cd ../openguard-agent && ./.venv/Scripts/pyinstaller.exe --noconfirm build_agent.spec
```
