# Deploy openguard-kid-web lên Vercel (gói Hobby, miễn phí)

Repo: https://github.com/ThienNguyen1992/openguard-kid-web — cấu hình sẵn trong `vercel.json` và `.env.vercel`.

## Các bước
1. Deploy Server lên Render trước (xem `DEPLOY_RENDER.md` trong repo Server) và ghi lại URL, vd `https://openguard-kid-server.onrender.com`.
2. Nếu URL Render khác, sửa `destination` trong `vercel.json`:
   `"destination": "https://<tên-dịch-vụ>.onrender.com/:path*"`.
3. Đăng nhập https://vercel.com bằng GitHub → **Add New → Project** → chọn repo `openguard-kid-web` → **Deploy** (Vercel đọc `vercel.json`, không cần nhập biến môi trường).
4. Lấy domain Vercel (vd `https://openguard-kid-web.vercel.app`) điền vào biến `CORS_ORIGINS` của Server trên Render.

## Vì sao Web gọi `/api`
- Bản build Vercel dùng `VITE_API_BASE_URL=/api` (`vite build --mode vercel`).
- Vercel chuyển tiếp `/api/*` sang Render, nên trình duyệt coi Web và API **cùng một domain**: cookie đăng nhập `HttpOnly; Secure; SameSite=Lax` hoạt động, không bị chặn như cookie bên thứ ba.
- Chạy local vẫn như cũ: `npm run dev` (Vite proxy sang `https://localhost:8443`).
