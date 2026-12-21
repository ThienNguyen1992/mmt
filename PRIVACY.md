# Chính sách Quyền riêng tư & Dữ liệu — OpenGuard Kids (OGK-013)

> **Triết lý cốt lõi:** *"Công cụ đồng hành, không phải phần mềm theo dõi lén."*
> Tài liệu tuân thủ nguyên tắc tối thiểu dữ liệu (**NT2**), minh bạch hai chiều (**NT5**) và phạm vi xử lý dữ liệu cá nhân theo **Nghị định 13/2023/NĐ-CP**.

---

## 1. Dữ liệu ĐƯỢC thu thập (Khớp 100% lược đồ DB & Event)

### 1.1. Bảng `events` (7 trường nghiệp vụ + khóa kỹ thuật)

| Trường / Bảng | Mục đích | Thời hạn lưu | Ai xem được | Bảo vệ kỹ thuật |
|---|---|---|---|---|
| `events.id` | Khóa chính định danh duy nhất bản ghi sự kiện | 90 ngày (tự xóa) | Hệ thống nội bộ | UUIDv4 ngẫu nhiên |
| `events.idempotency_key` | Chống đếm trùng khi Agent đồng bộ lại lúc mất mạng | 90 ngày (tự xóa) | Hệ thống nội bộ | UUIDv4 `UNIQUE` |
| `events.ts` | Xác định thời điểm sự kiện để vẽ biểu đồ ngày/tuần | 90 ngày (tự xóa) | Phụ huynh sở hữu, Trẻ (`child-view`) | UTC ISO-8601 (`DateTime(tz=True)`) |
| `events.device_id` | Phân biệt thiết bị khi 1 trẻ dùng nhiều máy | 90 ngày / khi gỡ thiết bị | Phụ huynh sở hữu, Trẻ (`child-view`) | UUID nội bộ + kiểm tra ownership |
| `events.child_id` | Gắn dữ liệu vào đúng hồ sơ trẻ | 90 ngày / khi xóa dữ liệu | Phụ huynh sở hữu, Trẻ (`child-view`) | UUID + kiểm tra sở hữu chống IDOR |
| `events.type` | Phân loại 9 loại sự kiện (`app_start` → `override_granted`) để thống kê | 90 ngày (tự xóa) | Phụ huynh sở hữu, Trẻ (`child-view`) | Enum `EventType` kiểm tra tại API |
| `events.subject` | Tên tiến trình (vd `word.exe`) hoặc tên miền cấp hai eTLD+1 (vd `youtube.com`) | 90 ngày (tự xóa) | Phụ huynh sở hữu, Trẻ (`child-view`) | Validator Pydantic cấm URL đầy đủ/path/query |
| `events.duration_sec` | Cộng dồn thời lượng sử dụng thực | 90 ngày (tự xóa) | Phụ huynh sở hữu, Trẻ (`child-view`) | Số nguyên không âm (`ge=0`) |
| `events.policy_id` | Đối chiếu phiên bản luật đang áp dụng tại thời điểm sự kiện | 90 ngày (tự xóa) | Phụ huynh sở hữu, Trẻ (`child-view`) | Phục vụ giải trình minh bạch NT4 |

### 1.2. Các bảng quản lý tài khoản, chính sách, yêu cầu & kiểm toán

| Trường / Bảng | Mục đích | Thời hạn lưu | Ai xem được | Bảo vệ kỹ thuật |
|---|---|---|---|---|
| `parents.*` (`email`, `password_hash`, `role`, `failed_login_count`, `locked_until`, `totp_secret_enc`, `totp_enabled`, `totp_backup_hashes_json`) | Xác thực phụ huynh, khóa tạm khi đăng nhập sai 5 lần, bảo vệ TOTP 2FA và phân quyền RBAC | Đến khi xóa tài khoản | Phụ huynh sở hữu | Băm mật khẩu **Argon2id** (`passlib`); `totp_secret_enc` mã hóa **AES-256-GCM**; backup codes băm **SHA-256** |
| `children.name_enc`, `birth_year`, `age_group` | Hiển thị tên hồ sơ trẻ và áp dụng preset lứa tuổi (6–11 / 12–15) | Đến khi phụ huynh xóa | Phụ huynh sở hữu, Trẻ (`child-view`) | Tên trẻ mã hóa **AES-256-GCM** |
| `devices.fingerprint_enc`, `device_secret_hash`, `name`, `is_active`, `last_seen_at` | Định danh thiết bị chống giả mạo và theo dõi trạng thái Online/Offline | Đến khi gỡ thiết bị | Phụ huynh sở hữu | Fingerprint mã hóa **AES-256-GCM**; secret băm **SHA-256** |
| `policies.*` (`version`, `content_json`, `signature`) | Lưu lịch sử các phiên bản luật (quota, lịch 7×48, app/domain rules) | Đến khi gỡ thiết bị | Phụ huynh sở hữu, Agent (verify) | Ký số toàn vẹn **Ed25519** |
| `audit_logs.*` (`actor_role`, `action`, `ip_address`, `old_value`, `new_value`) | Nhật ký minh bạch mọi thay đổi chính sách/lệnh khẩn của phụ huynh | 90 ngày (tự xóa) | Phụ huynh sở hữu **và Trẻ (chỉ đọc)** | Append-only (**NT5**) |
| `child_requests.*` (`request_type`, `subject`, `requested_minutes`, `status`, `parent_note`) | Ghi nhận và phản hồi yêu cầu *Xin thêm giờ* / *Báo chặn nhầm* từ trẻ | 90 ngày / khi xóa dữ liệu | Phụ huynh sở hữu, Trẻ (`child-view`) | Ràng buộc sở hữu theo `child_id` (**NT3**) |
| `reward_tasks.*` (`title`, `description`, `reward_minutes`, `status`, `child_note`, `parent_note`, `created_at`, `completed_at`, `reviewed_at`, `deleted_at`) | Lưu nhiệm vụ học tập/việc nhà và thưởng thêm phút sử dụng máy khi trẻ hoàn thành. `status` ghi trẻ nhận làm / từ chối / bỏ qua / báo xong và bố mẹ duyệt hay không; `deleted_at` là xóa mềm khi bố mẹ hủy nhiệm vụ trẻ chưa nhận, để trẻ vẫn thấy "Bố mẹ đã hủy" (lưu vết) | 90 ngày / khi xóa dữ liệu | Phụ huynh sở hữu, Trẻ (`child-view`) | Kiểm tra quyền sở hữu `parent_id` / `child_id` chống IDOR |
| `sessions.*` | Quản lý phiên đăng nhập Web Dashboard (hạn 12h, thu hồi khi logout) | 12 giờ / khi logout | Hệ thống xác thực | Cookie `HttpOnly`, `Secure`, `SameSite=Lax` |
| `refresh_tokens.*` | Cấp lại access token JWT 15 phút cho Agent mà không lưu mật khẩu | 30 ngày / khi revoke | Hệ thống xác thực | Lưu băm **SHA-256** (`token_hash`) |
| `enrollment_codes.*` (`code`, `consent_confirmed`, `consent_ip`) | Điểm ghi nhận sự đồng ý của cha mẹ khi ghép đôi thiết bị (Nghị định 13/2023) | Hết hạn sau 10 phút | Phụ huynh sở hữu | Mã 8 ký tự dùng 1 lần duy nhất |
| `child_view_codes.*` (`code`, `parent_id`, `child_id`, `expires_at`, `used`) | Mã dùng 1 lần do phụ huynh tạo để trẻ đăng nhập phiên Web chỉ đọc (`child-view`) | Hết hạn sau 10 phút | Phụ huynh sở hữu | Mã 8 ký tự dùng 1 lần, gắn chặt `child_id` |
| `device_alerts.*` (`alert_type`, `message`, `acknowledged`, `created_at`, `acknowledged_at`, `occurrences`, `last_occurred_at`, `reconnected_at`, `detail_json`: giờ mất/có lại kết nối và số phút dùng máy trong lúc mất mạng) | Cảnh báo phụ huynh khi Agent bị tắt hoặc mất kết nối (chống vô hiệu hóa lén). `occurrences`/`last_occurred_at` gộp sự cố lặp lại vào một thẻ; `reconnected_at` cho bố mẹ biết máy đã chạy lại | 90 ngày (tự xóa) / khi xóa dữ liệu / khi gỡ thiết bị | Phụ huynh sở hữu | Ràng buộc sở hữu theo `device_id` + `child_id` |
| `app_display_names.*` (`process_name`, `display_name`, `updated_at`) | Hiển thị tên ứng dụng dễ hiểu (vd "Apex Legends" thay vì `r5apex.exe`) trên báo cáo. Chỉ là **tên phần mềm** đọc từ thuộc tính file `.exe`, không phải dữ liệu hoạt động | Khi xóa dữ liệu / khi gỡ thiết bị | Phụ huynh sở hữu, Trẻ (`child-view`) | Validator cấm đường dẫn, URL, thẻ HTML; tối đa 500 tên/thiết bị; không ghi đè bảng tên chuẩn |

### 1.3. Bộ đệm cục bộ trên máy trẻ (`C:\ProgramData\OpenGuardKids\data\ogk_agent.db`)

ACL thư mục `data`: chỉ `SYSTEM` và `Administrators` được truy cập; tài khoản của trẻ không đọc, không ghi được. Tray chỉ xem số liệu qua IPC `127.0.0.1` có token của Service.

| Bảng | Mục đích | Thời hạn lưu | Ai xem được | Bảo vệ kỹ thuật |
|---|---|---|---|---|
| `policy_cache` | Bản sao policy gần nhất để áp luật khi mất mạng | Đến khi có policy mới | Agent | Kiểm chữ ký **Ed25519** trước khi dùng |
| `policy_history` | Lịch sử các bản policy Agent đã nhận (version, nội dung, chữ ký, thời điểm) để trẻ xem lại luật đã đổi | 500 bản gần nhất / khi xóa dữ liệu | Trẻ xem qua Tray ("Nhật ký đổi luật"), Agent | Chỉ lưu policy đã ký **Ed25519**; trang của trẻ ẩn IP và JSON thô |
| `pending_events` | Hàng đợi sự kiện (đúng 7 trường như `events`) chờ đồng bộ khi có mạng | Xóa 7 ngày sau khi đồng bộ / khi xóa dữ liệu | Agent; Trẻ xem tổng hợp qua Tray ("Hôm nay em đã dùng gì") | `idempotency_key` chống đếm trùng |
| `agent_state` | Số giây đã dùng hôm nay (tổng, theo nhóm ứng dụng và theo từng `.exe` có giới hạn phút), trạng thái khóa, đồng hồ chống chỉnh giờ, mã + trạng thái các nhiệm vụ đã báo cho trẻ (để không báo lặp) | Reset mỗi ngày / khi xóa dữ liệu | Agent; Trẻ xem thời gian còn lại qua Tray | Chỉ số đếm, không chứa nội dung |
| `app_names` | Tên phần mềm đọc từ file `.exe`, chờ gửi lên `app_display_names` | Khi xóa dữ liệu | Agent | Chỉ gửi tên sạch (≤ 120 ký tự, không URL/HTML) |
| `notifications` | Thông báo chờ Tray hiển thị cho trẻ (sắp hết giờ, lý do chặn) | Xóa ngay khi Tray đã hiển thị | Trẻ (qua Tray) | Không chứa dữ liệu cá nhân |

### 1.4. Dữ liệu chỉ nằm trong RAM (không lưu)

| Dữ liệu | Mục đích | Thời hạn | Ai xem được |
|---|---|---|---|
| Tên tiến trình đang mở, số giây không thao tác, màn hình có khóa không (Tray → Service qua `127.0.0.1`) | Service chạy ở Session 0 không tự thấy phiên của trẻ; cần để đếm giờ thực và ghi `app_start`/`app_stop` | Ghi đè mỗi 1–5 giây, bỏ qua nếu cũ hơn 30 giây | Agent |
| Tài khoản Windows đang đăng nhập có thuộc nhóm Administrators không (chỉ `true`/`false`, không gửi tên tài khoản) | Đề bài yêu cầu tài khoản của trẻ không phải admin; nếu là admin thì Server tạo cảnh báo `child_account_is_admin` cho phụ huynh | Giữ trong RAM; gửi lên Server dưới dạng mã cờ trong heartbeat | Agent; Phụ huynh (cảnh báo trên web) |

---

## 2. Dữ liệu TUYỆT ĐỐI KHÔNG thu thập

1. **Không** lưu URL đầy đủ (path, query string, fragment, từ khóa tìm kiếm trên trình duyệt/công cụ tìm kiếm).
2. **Không** lưu tiêu đề cửa sổ (window title), nội dung tin nhắn, email, tài liệu hay tệp cá nhân của trẻ.
3. **Không** ghi phím bấm (keylogger), **không** chụp ảnh màn hình (screenshot), **không** bật micro hoặc webcam.
4. **Không** ẩn tiến trình/dịch vụ (Tray icon luôn hiển thị minh bạch; tắt Tray sẽ tự dừng giám sát).
5. **Không** gửi, bán hoặc chia sẻ bất kỳ dữ liệu nào tới máy chủ hay dịch vụ bên thứ ba.
6. **Không** ghi các tên miền quảng cáo/theo dõi và hạ tầng (CDN, chứng chỉ, cập nhật hệ điều hành) mà trang web tự gọi ngầm, ví dụ `deepintent.com`, `smaato.net`, `rtb.mx`, `doubleclick.net`, `vnecdn.net`. Đây không phải trang trẻ chủ động mở nên không có mục đích giám sát; Agent chặn im lặng quảng cáo/theo dõi và Server ẩn cả hai nhóm khỏi báo cáo (danh sách dùng chung: `shared_utils/tracking_domains.py`).

---

## 3. Quyền kiểm soát dữ liệu & Phạm vi sử dụng hợp pháp

- **Tự động xóa sau 90 ngày (Retention):** Tác vụ nền trên Server (`retention_service`) định kỳ xóa các bản ghi `events`, `audit_logs`, `child_requests` và `device_alerts` quá 90 ngày.
- **Xóa ngay lập tức theo yêu cầu:** Nút *"Xóa toàn bộ dữ liệu của con tôi"* (`POST /privacy/{child_id}/delete-all`) xóa đồng thời dữ liệu sử dụng trên Server DB (`events`, `child_requests`, `device_alerts`, `app_display_names`) và gửi lệnh `wipe_local_cache` để xóa sạch bộ đệm cục bộ (`ogk_agent.db`) trên máy trẻ.
- **Quyền xem hai chiều (NT5):** Trẻ em có thể xem cùng bộ thống kê hoạt động của mình qua màn hình *"Hôm nay em đã dùng gì"* (`child-view`) và xem nhật ký thay đổi luật (`audit_logs`) ở chế độ chỉ đọc.
- **Phạm vi sử dụng hợp pháp (Nghị định 13/2023/NĐ-CP):** OpenGuard Kids chỉ được phép cài đặt và vận hành trên máy tính cá nhân trong gia đình có sự đồng ý, thiết lập trực tiếp của cha mẹ hoặc người giám hộ hợp pháp (`consent_confirmed=True`). Tuyệt đối nghiêm cấm sử dụng để theo dõi người khác khi chưa có sự đồng ý hoặc thử nghiệm trên thiết bị không thuộc quyền quản lý hợp pháp.
