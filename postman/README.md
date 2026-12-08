# Hướng dẫn Import & Chạy Postman Collection — OpenGuard Kids

## 1. Import vào Postman
1. Mở ứng dụng **Postman** → bấm **Import** → chọn file `OpenGuard_Kids.postman_collection.json`.
2. Vào **Settings** (biểu tượng bánh răng góc phải) → tab **General** → **TẮT** mục **`Enable SSL certificate verification`** (do Server Lab dùng chứng chỉ TLS tự ký `certs/server.crt`).

## 2. Thứ tự bấm chạy mẫu nhanh (tự động lưu biến)
Collection đã gắn script tự lưu `csrf_token`, `child_id`, `device_id`, `enroll_code`, `device_token`, `refresh_token`:

1. `1. Health & Auth` → **`GET /health`** (xác nhận Server `:8443` đang sống).
2. `1. Health & Auth` → **`POST /auth/login`** (sẵn email `phuhuynh.demo@example.com` / `DemoPassword123!` → tự lưu cookie & `csrf_token`).
3. `2. Children & Overview` → **`GET /children/overview`** (tự lưu `child_id` & `device_id` mẫu).
4. *(Nếu muốn test ghép đôi thiết bị mới)*: chạy **`POST /enroll/create-code`** → **`POST /enroll/device`** → tự lưu `device_token` và `refresh_token`.
5. Từ đây bạn có thể bấm chạy bất kỳ request nào trong các folder **4. Policy & Heartbeat**, **5. Events Batch**, **6. Commands & Requests NT3**, **7. Reports, Audit & Privacy**!
