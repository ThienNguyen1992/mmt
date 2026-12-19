# 05 — Hướng dẫn Kiểm thử các Loại Alert (`DeviceAlert`)

> **Điều hướng nhanh:** [00 Cấu trúc](./00_cau_truc_thu_muc.md) · [01 Khởi chạy](./01_huong_dan_chay_du_an.md) · [02 Tính năng & Flow](./02_tong_hop_tinh_nang_va_flow.md) · [03 Kiểm thử](./03_huong_dan_test_tinh_nang.md) · [04 Chứng chỉ TLS & Ed25519](./04_cert.md) · **05 Test Alert** · [06 Phân chia API](./06_phan_chia_api_web_va_agent.md) · [07 Mindmap & Sequence](./07_mindmap_luong_tinh_nang.md) · [08 Đối chiếu đề bài](./08_mo_ta_do_an_va_doi_chieu.md) · [09 Quay clip Demo](./09_huong_dan_quay_clip_demo.md) · [Chi tiết từng module](./cau_truc_thu_muc/giai_thich_chi_tiet_tung_module.md)

---

## 1. Tổng cộng có bao nhiêu loại Alert?

Trong hệ thống hiện tại có **4 loại `DeviceAlert` chính thức** (lưu trong bảng `device_alerts`, trả về qua `GET /devices/alerts` và Web tự poll mỗi 5 giây tại `App.jsx`), chia làm 2 nhóm:

| STT | `alert_type` | Nhóm (Badge trên Web) | Nguồn phát | Ghi chú |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `child_account_is_admin` | **CẢNH BÁO AN NINH** | `POST /policy/heartbeat/{device_id}` (`security_flags`) | Chống trùng: chỉ tạo 1 alert chưa `acknowledged` cho mỗi thiết bị |
| 2 | `clock_tamper_detected` | **CẢNH BÁO AN NINH** | `POST /policy/heartbeat/{device_id}` (`security_flags`) | Phát khi `ClockGuard` phát hiện tua lùi đồng hồ hệ thống; chống trùng tương tự |
| 3 | `service_manager_stop` | **CẢNH BÁO NGẮT KẾT NỐI** | `POST /policy/disconnect/{device_id}` | Phát khi Windows Service `OGKAgent` bị Stop thủ công |
| 4 | `max_restarts_exceeded` | **CẢNH BÁO NGẮT KẾT NỐI** | `POST /policy/disconnect/{device_id}` | Phát khi Agent bị kill/crash 3 lần liên tiếp và ngừng auto-restart |

> **Lưu ý:** Endpoint `POST /policy/disconnect/{device_id}` (`DisconnectRequest`) có giá trị mặc định `reason = "service_stopped"` và hỗ trợ fallback cho mọi `reason` khác chưa có trong `_DISCONNECT_ALERT_MESSAGES` (tối đa 64 ký tự). Phiên `child-view` sẽ nhận mảng cảnh báo rỗng (`[]`), chỉ `parent` mới thấy và có quyền xác nhận (`ack`).

---

## 2. Chi tiết Message từng loại Alert

### (1) `child_account_is_admin`
- **File định nghĩa:**
  - Backend: `openguard-server/app/routers/policy.py` (`SECURITY_ALERT_MESSAGES`)
  - Agent: `openguard-agent/agent/core/account_check.py` (`FLAG_CHILD_ACCOUNT_IS_ADMIN`) & `agent/service/agent_runtime.py` (`get_security_flags`)
  - Web UI: `openguard-web/src/App.jsx` (`SECURITY_ALERT_TYPES`) & `openguard-web/src/i18n.jsx` (`alertMsg_child_account_is_admin`)
- **Message lưu trong DB:**
  ```text
  The Windows account signed in on '{device}' is in the Administrators group. A child with admin rights can stop or uninstall protection: use a standard account.
  ```
- **Message hiển thị trên Web UI (Tiếng Việt):**
  ```text
  Tài khoản Windows đang dùng trên {device} thuộc nhóm Administrators. Trẻ có quyền admin có thể tắt hoặc gỡ bảo vệ — hãy chuyển trẻ sang tài khoản Standard.
  ```

### (2) `clock_tamper_detected`
- **File định nghĩa:**
  - Backend: `openguard-server/app/routers/policy.py` (`SECURITY_ALERT_MESSAGES`)
  - Agent: `openguard-agent/agent/core/screen_time.py` (`_on_clock_tamper`) & `agent/service/agent_runtime.py` (`mark_clock_tamper`, `get_security_flags`)
  - Web UI: `openguard-web/src/App.jsx` (`SECURITY_ALERT_TYPES`) & `openguard-web/src/i18n.jsx` (`alertMsg_clock_tamper_detected`)
- **Message lưu trong DB:**
  ```text
  Unusual system clock rollback was detected on '{device}'. Screen-time quota remains protected by the monotonic ClockGuard.
  ```
- **Message hiển thị trên Web UI (Tiếng Việt):**
  ```text
  Phát hiện đồng hồ hệ thống trên {device} bị chỉnh sửa bất thường. Bộ đếm thời gian vẫn được bảo vệ chống gian lận.
  ```

### (3) `service_manager_stop`
- **File định nghĩa:**
  - Backend: `openguard-server/app/routers/policy.py` (`_DISCONNECT_ALERT_MESSAGES`)
  - Agent: `openguard-agent/agent/service/windows_service.py` (`SvcStop`)
- **Message lưu trong DB & hiển thị trên Web UI:**
  ```text
  Device '{device}' disconnected: Protection service was stopped from Windows Service Manager.
  ```

### (4) `max_restarts_exceeded`
- **File định nghĩa:**
  - Backend: `openguard-server/app/routers/policy.py` (`_DISCONNECT_ALERT_MESSAGES`)
  - Agent: `openguard-agent/agent/service/windows_service.py` (`SvcDoRun`)
- **Message lưu trong DB & hiển thị trên Web UI:**
  ```text
  Device '{device}' disconnected: Agent was terminated 3 times in a row and stopped auto-restarting.
  ```

### (Fallback) `reason` khác / mặc định `"service_stopped"`
- **Message lưu trong DB & hiển thị trên Web UI:**
  ```text
  Device '{device}' disconnected: Agent disconnected ({reason}).
  ```

---

## 3. Cách test từng loại Alert

### Cách A: Test thực tế trên máy trẻ / máy ảo Hyper-V

1. **Test `child_account_is_admin`:**
   - Đăng nhập Windows trên máy trẻ bằng tài khoản thuộc nhóm `Administrators`.
   - Đảm bảo `OGKAgent` và `OGKAgentTray` đang chạy.
   - Chờ tối đa **20 giây** (1 nhịp heartbeat) → lên Web Dashboard phụ huynh sẽ thấy banner đỏ **CẢNH BÁO AN NINH** xuất hiện (Web tự poll `GET /devices/alerts` mỗi 5 giây).
   - *(Thử đăng nhập lại bằng tài khoản Standard User và bấm **Đã hiểu** trên Web → alert sẽ không bật lại nữa.)*

2. **Test `clock_tamper_detected`:**
   - Trên máy trẻ đang chạy `OGKAgent`, tắt đồng bộ giờ tự động và chỉnh lùi đồng hồ Windows xuống **3 giờ**.
   - `ClockGuard` phát hiện lệch > 120s, giữ nguyên quota thực tế, ghi event `quota_warning` (`clock_tamper:...`) và gửi cờ `clock_tamper_detected` ở nhịp heartbeat kế tiếp (≤ 20s) → Web hiện banner **CẢNH BÁO AN NINH**.

3. **Test `service_manager_stop`:**
   - Mở PowerShell (Run as Administrator) trên máy trẻ hoặc mở `services.msc`.
   - Chạy lệnh dừng service:
     ```powershell
     sc.exe stop OGKAgent
     ```
   - Lập tức trên Web Dashboard phụ huynh sẽ hiện banner **CẢNH BÁO NGẮT KẾT NỐI** (`Protection service was stopped from Windows Service Manager.`) và trạng thái thiết bị chuyển sang ngoại tuyến (`last_seen_at = None`, `is_online = False`).
   - Bật lại service sau khi test xong:
     ```powershell
     sc.exe start OGKAgent
     ```

4. **Test `max_restarts_exceeded`:**
   - Mở Task Manager / PowerShell (Admin) và kill tiến trình `OGKAgent.exe` **3 lần liên tiếp** mỗi lần service recovery vừa khởi động lại (recovery SCM cấu hình tự khởi động lại, tối đa 3 lần trong 24h).
   - Khi vượt ngưỡng, Agent gửi `reason = "max_restarts_exceeded"` lên `POST /policy/disconnect/{device_id}` → Web Dashboard hiện banner **CẢNH BÁO NGẮT KẾT NỐI** tương ứng.

---

### Cách B: Test nhanh qua API (không cần kill service)

> Cần chuẩn bị `device_id` và `device_token` (JWT của thiết bị).
> - Khi Server chạy HTTPS cổng `8443` với chứng chỉ lab tự ký: dùng **PowerShell 7+ (`pwsh`)** với `-SkipCertificateCheck`, hoặc dùng `curl.exe -k` trên **Windows PowerShell 5.1** mặc định.

1. **Giả lập `child_account_is_admin` & `clock_tamper_detected`:**
   ```powershell
   # PowerShell 7+
   $deviceId = "<DEVICE_ID>"
   $token = "<DEVICE_ACCESS_TOKEN>"
   $body = @{
     policy_version = 1
     quota_used_min = 0
     is_locked = $false
     security_flags = @("child_account_is_admin", "clock_tamper_detected")
   } | ConvertTo-Json

   Invoke-RestMethod -Method Post `
     -Uri "https://127.0.0.1:8443/policy/heartbeat/$deviceId" `
     -Headers @{ Authorization = "Bearer $token" } `
     -ContentType "application/json" `
     -Body $body `
     -SkipCertificateCheck
   ```

   *(Hoặc dùng `curl.exe -k` trong Windows PowerShell 5.1 / Git Bash:)*
   ```bash
   curl.exe -k -X POST "https://127.0.0.1:8443/policy/heartbeat/<DEVICE_ID>" \
     -H "Authorization: Bearer <DEVICE_ACCESS_TOKEN>" \
     -H "Content-Type: application/json" \
     -d '{"policy_version":1,"quota_used_min":0,"is_locked":false,"security_flags":["child_account_is_admin","clock_tamper_detected"]}'
   ```

2. **Giả lập `service_manager_stop`:**
   ```bash
   curl.exe -k -X POST "https://127.0.0.1:8443/policy/disconnect/<DEVICE_ID>" \
     -H "Authorization: Bearer <DEVICE_ACCESS_TOKEN>" \
     -H "Content-Type: application/json" \
     -d '{"reason":"service_manager_stop"}'
   ```

3. **Giả lập `max_restarts_exceeded`:**
   ```bash
   curl.exe -k -X POST "https://127.0.0.1:8443/policy/disconnect/<DEVICE_ID>" \
     -H "Authorization: Bearer <DEVICE_ACCESS_TOKEN>" \
     -H "Content-Type: application/json" \
     -d '{"reason":"max_restarts_exceeded"}'
   ```

4. **Kiểm tra & xác nhận (Ack) trên Web:**
   - Chờ tối đa 5 giây trên giao diện Web phụ huynh → thẻ cảnh báo đỏ hiển thị đầy đủ tên trẻ, tên thiết bị, thời gian và message.
   - Bấm nút **Đã hiểu** (`POST /devices/alerts/{alert_id}/ack`) → alert được đánh dấu `acknowledged = True` và biến mất khỏi danh sách cảnh báo chưa đọc.

---

> **Xem thêm:** Test tự động cho cảnh báo tại `openguard-server/tests/test_disconnect_alerts.py` và kịch bản quay clip tại [09 — Hướng dẫn Quay Clip Demo](./09_huong_dan_quay_clip_demo.md).
