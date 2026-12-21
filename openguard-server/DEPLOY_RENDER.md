# Deploy openguard-kid-server lên Render (gói Free)

Repo: https://github.com/ThienNguyen1992/openguard-kid-server — cấu hình sẵn trong `render.yaml`.

## Các bước
1. Đăng nhập https://render.com bằng GitHub → **New → Blueprint** → chọn repo `openguard-kid-server` → Render đọc `render.yaml`.
2. Điền các biến Render yêu cầu (`sync: false`):
   - `AES_GCM_KEY_B64`: chạy `python -c "import base64,os;print(base64.b64encode(os.urandom(32)).decode())"` rồi dán kết quả.
   - `CORS_ORIGINS`: domain Web trên Vercel, vd `https://openguard-kid-web.vercel.app`.
   - `ADMIN_EMAIL`, `ADMIN_PASSWORD`: tài khoản Quản trị (mật khẩu ≥ 10 ký tự).
   - `SECRET_KEY`, `DEVICE_SECRET_PEPPER` Render tự sinh.
3. **Apply** → chờ build xong → mở `https://<tên-dịch-vụ>.onrender.com/health` thấy `{"status":"ok"}`.
4. Nếu tên dịch vụ khác `openguard-kid-server`, sửa `destination` trong `vercel.json` của repo Web cho khớp URL Render.

## Cách chạy trên Render
- Render lo HTTPS ở phía trước, app chạy HTTP trên `$PORT` (`uvicorn ... --proxy-headers`, `FORWARDED_ALLOW_IPS=*`) để Audit và giới hạn đăng nhập lấy đúng IP thật của người dùng.
- Khóa ký policy Ed25519 tự sinh khi khởi động nếu chưa có.

## Hạn chế của gói Free (cần biết khi demo)
- **Ngủ sau ~15 phút** không có truy cập; lần mở đầu tiên chờ khoảng 1 phút.
- **Không có ổ đĩa lưu lâu dài:** `openguard.db` (SQLite) mất sau mỗi lần deploy/khởi động lại. Server tự tạo lại bảng và tài khoản Quản trị từ `ADMIN_EMAIL`/`ADMIN_PASSWORD`.

## Cài Agent từ bản online
- Trên máy trẻ (vd Hyper-V): mở Web trên Vercel, đăng nhập phụ huynh, tạo mã ghép đôi, bấm tải bộ cài, giải nén, chuột phải `setup.bat` → Run as administrator, nhập mã.
- Gói cài lấy `OGKAgent.exe`/`OGKAgentTray.exe` trong `agent_dist/` và ghi sẵn `--host openguard-kid-server.onrender.com --port 443 --public-ca`.
- Chế độ `public_ca`: chứng chỉ của Render do CA công khai cấp và tự gia hạn, nên Agent kiểm tra bằng bộ CA công khai (certifi) + tên miền, TLS 1.2+, **không ghim fingerprint**. Bản Lab local vẫn ghim chứng chỉ tự ký đúng yêu cầu F5.
- Nếu đổi tên dịch vụ Render, sửa `AGENT_SERVER_HOST` cho khớp URL mới.
- Build lại Agent thì chép 2 exe mới vào `agent_dist/` rồi push.
- **Database bị xóa khi Render khởi động lại** → thiết bị đã cài mất ghép đôi. Khi đó gỡ Agent (`uninstall.bat`), tạo lại phụ huynh/trẻ và cài lại.
