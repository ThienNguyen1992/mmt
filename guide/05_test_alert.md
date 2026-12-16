# Hướng dẫn kiểm thử các loại Alert (`DeviceAlert`)

## 1. Tổng cộng có bao nhiêu loại Alert?

Trong hệ thống hiện tại có **3 loại `DeviceAlert` chính thức** (lưu trong bảng `device_alerts`, trả về qua `GET /devices/alerts` và Web tự poll mỗi 5 giây tại `App.jsx`), chia làm 2 nhóm:

| STT | `alert_type` | Nhóm (Badge trên Web) | Nguồn phát | Ghi chú |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `child_account_is_admin` | **CẢNH BÁO AN NINH** | `POST /policy/heartbeat/{device_id}` (`security_flags`) | Chống trùng: chỉ tạo 1 alert chưa `acknowledged` cho mỗi thiết bị |
| 2 | `service_manager_stop` | **CẢNH BÁO NGẮT KẾT NỐI** | `POST /policy/disconnect/{device_id}` | Phát khi Windows Service `OGKAgent` bị Stop thủ công |
| 3 | `max_restarts_exceeded` | **CẢNH BÁO NGẮT KẾT NỐI** | `POST /policy/disconnect/{device_id}` | Phát khi Agent bị kill/crash 3 lần liên tiếp và ngừng auto-restart |

> **Lưu ý:** Endpoint `POST /policy/disconnect/{device_id}` (`DisconnectRequest`) có giá trị mặc định `reason = "service_stopped"` và hỗ trợ fallback cho mọi `reason` khác chưa có trong `_DISCONNECT_ALERT_MESSAGES` (tối đa 64 ký tự).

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

### (2) `service_manager_stop`
- **File định nghĩa:**
  - Backend: `openguard-server/app/routers/policy.py` (`_DISCONNECT_ALERT_MESSAGES`)
  - Agent: `openguard-agent/agent/service/windows_service.py` (`SvcStop`)
- **Message lưu trong DB & hiển thị trên Web UI:**
  ```text
  Device '{device}' disconnected: Protection service was stopped from Windows Service Manager.
  ```

### (3) `max_restarts_exceeded`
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
   - Chờ tối đa **60 giây** (1 nhịp heartbeat) → lên Web Dashboard phụ huynh sẽ thấy banner đỏ **CẢNH BÁO AN NINH** xuất hiện (Web tự poll `GET /devices/alerts` mỗi 5 giây).
   - *(Thử lại bằng tài khoản Standard User và bấm **Đã hiểu** trên Web → alert sẽ không bật lại nữa.)*

2. **Test `service_manager_stop`:**
   - Mở PowerShell (Run as Administrator) trên máy trẻ hoặc mở `services.msc`.
   - Chạy lệnh dừng service:
     ```powershell
     sc.exe stop OGKAgent
     ```
   - Lập tức trên Web Dashboard phụ huynh sẽ hiện banner **CẢNH BÁO NGẮT KẾT NỐI** (`Protection service was stopped from Windows Service Manager.`) và trạng thái thiết bị chuyển sang ngoại tuyến (`last_seen_at = None`).
   - Bật lại service sau khi test xong:
     ```powershell
     sc.exe start OGKAgent
     ```

3. **Test `max_restarts_exceeded`:**
   - Mở Task Manager / PowerShell (Admin) và kill tiến trình `OGKAgent.exe` (hoặc service process) **3 lần liên tiếp** mỗi lần service recovery vừa khởi động lại (recovery cấu hình 10s, tối đa 3 lần).
   - Khi vượt ngưỡng, Agent gửi `reason = "max_restarts_exceeded"` lên `/policy/disconnect/{device_id}` → Web Dashboard hiện banner **CẢNH BÁO NGẮT KẾT NỐI** tương ứng.

---

### Cách B: Test nhanh qua API (không cần kill service)

> Cần chuẩn bị `device_id` và `device_token` (JWT của thiết bị, có thể lấy từ `agent_bootstrap.json` hoặc sau khi enroll).

1. **Giả lập `child_account_is_admin`:**
   ```powershell
   $deviceId = "<DEVICE_ID>"
   $token = "<DEVICE_ACCESS_TOKEN>"
   $body = @{
     policy_version = 1
     quota_used_min = 0
     is_locked = $false
     security_flags = @("child_account_is_admin")
   } | ConvertTo-Json

   Invoke-RestMethod -Method Post `
     -Uri "http://127.0.0.1:8000/policy/heartbeat/$deviceId" `
     -Headers @{ Authorization = "Bearer $token" } `
     -ContentType "application/json" `
     -Body $body
   ```

2. **Giả lập `service_manager_stop`:**
   ```powershell
   $body = @{ reason = "service_manager_stop" } | ConvertTo-Json
   Invoke-RestMethod -Method Post `
     -Uri "http://127.0.0.1:8000/policy/disconnect/$deviceId" `
     -Headers @{ Authorization = "Bearer $token" } `
     -ContentType "application/json" `
     -Body $body
   ```

3. **Giả lập `max_restarts_exceeded`:**
   ```powershell
   $body = @{ reason = "max_restarts_exceeded" } | ConvertTo-Json
   Invoke-RestMethod -Method Post `
     -Uri "http://127.0.0.1:8000/policy/disconnect/$deviceId" `
     -Headers @{ Authorization = "Bearer $token" } `
     -ContentType "application/json" `
     -Body $body
   ```

4. **Kiểm tra & xác nhận (Ack) trên Web:**
   - Chờ tối đa 5 giây trên giao diện Web phụ huynh → thẻ cảnh báo đỏ hiển thị đầy đủ tên trẻ, tên thiết bị, thời gian và message.
   - Bấm nút **Đã hiểu** (`POST /devices/alerts/{alert_id}/ack`) → alert được đánh dấu `acknowledged = True` và biến mất khỏi danh sách cảnh báo chưa đọc.
