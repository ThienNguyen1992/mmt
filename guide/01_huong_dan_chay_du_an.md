# 01 — Hướng dẫn Khởi chạy Dự án (`OpenGuard Kids`)

> **Điều hướng nhanh:** [00 Cấu trúc](./00_cau_truc_thu_muc.md) · **01 Khởi chạy** · [02 Tính năng & Flow](./02_tong_hop_tinh_nang_va_flow.md) · [03 Kiểm thử](./03_huong_dan_test_tinh_nang.md) · [04 Chứng chỉ TLS & Ed25519](./04_cert.md) · [05 Test Alert](./05_test_alert.md) · [06 Phân chia API](./06_phan_chia_api_web_va_agent.md) · [07 Mindmap & Sequence](./07_mindmap_luong_tinh_nang.md) · [08 Đối chiếu đề bài](./08_mo_ta_do_an_va_doi_chieu.md) · [09 Quay clip Demo](./09_huong_dan_quay_clip_demo.md) · [Chi tiết từng module](./cau_truc_thu_muc/giai_thich_chi_tiet_tung_module.md)

Tài liệu hướng dẫn **2 phương án khởi chạy Server** kết hợp **React Web (`:5173`)** trên Windows Host và **Máy trẻ (Agent + Tray)** trong **Hyper-V VM** để kiểm thử khóa màn hình, DNS Proxy và Windows Firewall an toàn:

| Hướng | Backend Server (`:8443`) | React Web (`:5173`) | Máy trẻ (Agent + Tray) | Phù hợp khi |
|---|---|---|---|---|
| **Hướng 1 (Khuyên dùng)** | **Windows Host** (`openguard-kids/openguard.db`) | **Windows Host** | **Hyper-V VM** | Gọn nhất, mở DBeaver xem DB trực tiếp không bị lock WAL, không cần cấu hình `portproxy` |
| **Hướng 2** | **WSL2 Ubuntu** (`$HOME/openguard_wsl.db`) | **Windows Host** | **Hyper-V VM** | Cần mô phỏng Server chạy trên môi trường Linux Ubuntu |

---

## Chuẩn bị chung (Làm 1 lần trên Windows Host)

### 1. Lấy IP kết nối từ Hyper-V VM về Windows Host
Mở **PowerShell** hoặc **CMD** trên **Windows Host**:
```powershell
ipconfig
```
Tìm mục **`Ethernet adapter vEthernet (Default Switch)`** → ghi lại địa chỉ `IPv4 Address` (ví dụ `172.20.160.1`) — gọi là **`<HOST_VETH_IP>`**.

> **Lưu ý:** IP của `Default Switch` có thể thay đổi sau mỗi lần reboot Windows. Nếu Hyper-V VM mất kết nối tới Server sau khi khởi động lại Host, chạy lại `ipconfig`, sinh lại `server.crt` kèm `--ip <HOST_VETH_IP>` mới (xem [04_cert.md](./04_cert.md)) và cập nhật IP trong gói Agent.

### 2. Mở Windows Firewall cho cổng `8443` (Server) và `5173` (Web)
Mở **PowerShell (Run as administrator)** trên **Windows Host** (chỉ cần chạy 1 lần):
```powershell
netsh advfirewall firewall delete rule name="OpenGuardServer_8443"
netsh advfirewall firewall add rule name="OpenGuardServer_8443" dir=in action=allow protocol=TCP localport=8443
netsh advfirewall firewall delete rule name="OpenGuardWeb_5173"
netsh advfirewall firewall add rule name="OpenGuardWeb_5173" dir=in action=allow protocol=TCP localport=5173

# Nếu Hyper-V VM bị Timeout cổng 8443 do Windows Firewall chặn python.exe ở mạng Public, xóa rule chặn:
Get-NetFirewallRule | Where-Object { $_.DisplayName -like "*python*" -and $_.Action -eq "Block" } | Remove-NetFirewallRule
```

---

## Hướng 1 (Khuyên dùng) — Chạy Server + Web trực tiếp trên Windows Host

*(Nếu trước đó từng chạy Hướng 2 và có `portproxy` cổng `8443`, mở PowerShell Admin gỡ bỏ để tránh xung đột cổng: `netsh interface portproxy delete v4tov4 listenport=8443 listenaddress=0.0.0.0`.)*

### Bước 1.1 — Khởi chạy Backend Server (`:8443`)
Mở terminal (**Git Bash** hoặc **PowerShell**) tại thư mục `<REPO_ROOT>/openguard-kids/openguard-server`:

**Trong Git Bash:**
```bash
cd <REPO_ROOT>/openguard-kids/openguard-server

# (Chỉ làm lần đầu) Tạo .venv, cài đặt thư viện & tạo file cấu hình .env
python -m venv .venv
./.venv/Scripts/pip.exe install -r requirements.txt
[ -f .env ] || cp .env.example .env

# QUAN TRỌNG (lần đầu): mở .env và thay các giá trị CHANGE_ME_* (SECRET_KEY, AES_GCM_KEY_B64, DEVICE_SECRET_PEPPER)
# Có thể sinh nhanh bằng lệnh:
./.venv/Scripts/python.exe -c "import secrets, base64, os; print('SECRET_KEY=' + secrets.token_hex(32)); print('AES_GCM_KEY_B64=' + base64.b64encode(os.urandom(32)).decode()); print('DEVICE_SECRET_PEPPER=' + secrets.token_hex(32))"

# Sinh TLS certs kèm SAN IP <HOST_VETH_IP> (thay bằng IP thực tế từ ipconfig)
./.venv/Scripts/python.exe scripts/generate_lab_certs.py --ip <HOST_VETH_IP>

# Seed dữ liệu sạch (1 Admin + 1 Phụ huynh + 1 Bé An trống)
# Bỏ cờ --fresh-minimal nếu muốn seed đầy đủ dữ liệu mẫu (2 bé, 2 thiết bị, policy, events)
./.venv/Scripts/python.exe scripts/seed_demo_data.py --fresh-minimal

# Chạy Server HTTPS TLS 1.2+ (--reload tự nạp lại khi sửa code)
./.venv/Scripts/uvicorn.exe app.main:app --host 0.0.0.0 --port 8443 --ssl-keyfile certs/server.key --ssl-certfile certs/server.crt --reload
```

*(Hoặc chạy nhanh bằng script `dev.bat` nếu môi trường `.venv`, `.env` và `certs/` đã được chuẩn bị sẵn.)*

### Bước 1.2 — Khởi chạy React Web UI (`:5173`)
Mở **terminal thứ 2** tại `<REPO_ROOT>/openguard-kids/openguard-web`:
```bash
cd <REPO_ROOT>/openguard-kids/openguard-web
npm.cmd install   # chỉ cần chạy lần đầu
npm.cmd run dev
```

- Mở trình duyệt trên **Windows Host**: **`http://localhost:5173`**
- Cơ sở dữ liệu SQLite dùng trực tiếp tại `openguard-kids/openguard.db` (chế độ WAL cho phép đọc song song bằng DBeaver/SQLite viewer).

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
cd /mnt/<DRIVE>/<PATH_TO_REPO>/openguard-kids/openguard-server

# (Chỉ làm lần đầu) Cài venv & dependencies Linux
sudo apt update && sudo apt install -y python3-venv python3-pip
python3 -m venv .venv_wsl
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
Chạy giống **Bước 1.2** trên Windows Host (`cd openguard-web; npm.cmd run dev`).

---

## Cài đặt & Chạy Agent trên Máy trẻ (Hyper-V VM)

*(Áp dụng chung cho cả Hướng 1 và Hướng 2 — không cần cài Python hay copy mã nguồn vào máy ảo)*

1. Mở trình duyệt trong **Hyper-V VM** vào **`http://<HOST_VETH_IP>:5173`**.
2. Đăng nhập tài khoản Phụ huynh mẫu (`phuhuynh.demo@example.com` / `DemoPassword123!`) hoặc đăng nhập **Quản trị viên** (`admin.demo@example.com` / mật khẩu `ADMIN_PASSWORD` trong `.env`, mặc định `AdminDemo123!`) để tạo tài khoản phụ huynh mới.
3. Ở thẻ **Đồng ý & Tuân thủ (Nghị định 13/2023)**, tick xác nhận đồng ý cài đặt và quản lý thiết bị.
4. Trên thẻ của bé (ví dụ **Bé An**), bấm **`+ Tạo mã ghép đôi`** để lấy **mã 8 ký tự** (có hiệu lực `10` phút).
5. Nhập **`<HOST_VETH_IP>`** vào ô IP Server → bấm **`⬇ Tải Bộ cài Agent (.zip)`** để tải `OpenGuardKids-Agent-Setup.zip`.
6. Giải nén toàn bộ file `.zip` vào một thư mục cố định trên Hyper-V VM (ví dụ `C:\OpenGuardKids\`).
7. Chuột phải **`setup.bat`** → **Run as administrator** → nhập **mã ghép đôi 8 ký tự**.
   - Script sẽ tự dọn bản cũ (nếu có), ghép đôi `enroll`, siết quyền ACL, cài Windows Service **`OGKAgent`** (tự bật lại tối đa 3 lần khi bị tắt) và mở **`OGKAgentTray.exe`** ở khay hệ thống.
8. Quay lại trang Web bấm **F5** (hoặc đợi polling 5s) sẽ thấy thiết bị mới hiện chấm xanh lá **`Trực tuyến`**.

---

## Phụ lục — Kiểm thử Tự động, Lint & Đóng gói

*(Các lệnh dưới đây chạy trong PowerShell từ thư mục tương ứng; công cụ `ruff.exe` cài sẵn ngay trong `.venv\Scripts\` của từng phân hệ)*

### 1. Kiểm thử `pytest` (2 mã nguồn Server & Agent)
```powershell
# openguard-server (đã bao gồm test shared_utils & kiểm tra đồng bộ với Agent)
cd <REPO_ROOT>\openguard-kids\openguard-server
.\.venv\Scripts\pytest.exe -v

# openguard-agent
cd ..\openguard-agent
.\.venv\Scripts\pytest.exe -v
```

### 2. Kiểm tra Lint (`ruff`) & Build Web / Agent
```powershell
# Kiểm tra mã nguồn Server & Agent (bỏ qua E501 do comment giải thích tiếng Việt dài > 100 ký tự)
cd <REPO_ROOT>\openguard-kids\openguard-server
.\.venv\Scripts\ruff.exe check --ignore E501 app tests scripts

cd ..\openguard-agent
.\.venv\Scripts\ruff.exe check --ignore E501 agent tests scripts

# Kiểm tra dữ liệu phân loại tên miền (219 domain / 6 nhóm)
cd ..\openguard-server
.\.venv\Scripts\python.exe scripts\validate_domain_categories.py

# React production build
cd ..\openguard-web
npm.cmd run build

# Build lại cặp OGKAgent.exe + OGKAgentTray.exe khi sửa code Agent
cd ..\openguard-agent
.\.venv\Scripts\pyinstaller.exe --noconfirm build_agent.spec
```

> **Bước tiếp theo:** Xem [03 — Hướng dẫn Kiểm thử Chi tiết](./03_huong_dan_test_tinh_nang.md) hoặc [04 — Chứng chỉ TLS & Ed25519](./04_cert.md).
