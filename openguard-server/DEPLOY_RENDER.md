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
- **Agent (máy trẻ) nên nối với Server chạy local** (xem README chính): Agent ghim chứng chỉ tự ký của Server (F5), còn chứng chỉ của Render do Render quản lý và đổi định kỳ. Bản Render dùng để demo Dashboard Web.
