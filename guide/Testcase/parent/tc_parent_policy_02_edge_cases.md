# Phân vùng 2 — Parent (Luật, Yêu cầu & Thưởng giờ): Edge Cases (`PAR-POL-EDGE-01`..`10`)

> **Phân vùng:** **Chi tiết / Biên sâu — Có thể Skip khi demo nhanh; chạy đối chiếu khi Thầy hỏi kỹ** · **Số lượng:** `10 / 10` test case tối đa  
> **Xem Phân vùng 1 (Happy Cases & Demo):** [tc_parent_policy_01.md](./tc_parent_policy_01.md)

## Tài khoản kiểm thử tham chiếu

| Vai trò | Email (User) | Mật khẩu (Password) | Ghi chú |
| --- | --- | --- | --- |
| Phụ huynh A | `phuhuynh.demo@example.com` | `DemoPassword123!` | Tài khoản chính |
| Phụ huynh B (đối chứng IDOR) | `bundle.parent@example.com` | *(Hoặc tài khoản phụ tự tạo)* | Tài khoản khác gia đình |

---

### PAR-POL-EDGE-01 — Trùng luật ứng dụng (`match_type`, `value`) bị từ chối (`HTTP 422`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-EDGE-01` |
| **Tiêu đề / Tóm tắt** | Chặn lưu Policy nếu có 2 luật ứng dụng trùng cặp `(match_type, value)` không phân biệt hoa thường |
| **Điều kiện tiên quyết** | - Đang ở `PolicyEditorPage` của thiết bị Bé An. |
| **Dữ liệu kiểm thử** | - **Luật 1:** `match_type="name"`, `value="steam.exe"`, `action="block"`<br>- **Luật 2:** `match_type="name"`, `value="STEAM.EXE"`, `action="allow"` |
| **Các bước thực hiện** | 1. Thêm 2 luật trùng tên `steam.exe` và `STEAM.EXE` cùng kiểu `name` (hoặc gửi trực tiếp qua `POST /policy/{id}`).<br>2. Bấm **Lưu & Áp dụng**. |
| **Kết quả mong đợi** | - `PolicyContent` validator chặn lưu và trả **`HTTP 422`**, không tạo phiên bản policy mâu thuẫn. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-POL-EDGE-02 — Chuỗi lịch `weekly_schedule` sai độ dài/ký tự & Hạn mức âm (`HTTP 422`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-EDGE-02` |
| **Tiêu đề / Tóm tắt** | Chặn `weekly_schedule` khác 336 ký tự, chứa ký tự ngoài `'A'`/`'B'`, hoặc hạn mức ngày/nhóm âm |
| **Điều kiện tiên quyết** | - Có phiên đăng nhập Phụ huynh (`phuhuynh.demo@example.com`). |
| **Dữ liệu kiểm thử** | - **Lịch sai:** chuỗi 336 ký tự có `'X'`, hoặc chuỗi dài `100` ký tự<br>- **Quota sai:** `quota_weekday_min: -5` hoặc `1500` (`> 1440`) |
| **Các bước thực hiện** | 1. Gửi `POST /policy/{device_id}` kèm `X-CSRF-Token` với các dữ liệu sai biên trên. |
| **Kết quả mong đợi** | - Pydantic `PolicyContent` từ chối ngay với **`HTTP 422 Unprocessable Entity`**. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-POL-EDGE-03 — Chống sửa tay JSON Policy trong SQLite Agent (Ed25519 Signature Verification)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-EDGE-03` |
| **Tiêu đề / Tóm tắt** | Trẻ có mở file `ogk_agent.db` trên VM sửa tăng `quota_weekday_min` lên 999 nhưng Agent từ chối vì sai chữ ký Ed25519 |
| **Điều kiện tiên quyết** | - Thiết bị VM đang lưu `policy_cache` bản hợp lệ trong `ogk_agent.db`. |
| **Dữ liệu kiểm thử** | - Mở `ogk_agent.db` sửa JSON `quota_weekday_min` từ `90` → `999` mà không có private key Ed25519 |
| **Các bước thực hiện** | 1. Mô phỏng sửa tay `content_json` trong `policy_cache` của `ogk_agent.db` (hoặc chạy `pytest tests/test_policy_enforcer.py`).<br>2. Khởi động lại / gọi `PolicyEnforcer.load_cached_policy()`. |
| **Kết quả mong đợi** | - `PolicyEnforcer` kiểm tra chữ ký bằng `policy_public_key_pem`, phát hiện sai chữ ký Ed25519 → **từ chối áp dụng** bản bị sửa lén (anti-tamper & anti-rollback). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-POL-EDGE-04 — Từ chối đơn Xin thêm giờ / Báo chặn nhầm & Đơn qua ngày tự `expired`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-EDGE-04` |
| **Tiêu đề / Tóm tắt** | Khi bấm Từ chối thì không cộng giờ/không mở domain; đơn `extra_time` từ hôm qua tự chuyển `Hết hạn` |
| **Điều kiện tiên quyết** | - Có 1 đơn `extra_time` (hoặc `wrong_block`) đang `pending`, và 1 đơn `extra_time` có `requested_date` của ngày hôm trước. |
| **Dữ liệu kiểm thử** | - **Action:** `"reject"`, `parent_note: "Khuya rồi con đi ngủ nhé"` |
| **Các bước thực hiện** | 1. Mở tab **Yêu cầu từ trẻ** (`RequestsPage`) → kiểm tra đơn hôm qua tự chuyển trạng thái `expired`.<br>2. Tại đơn hôm nay đang `pending`, bấm **Từ chối**. |
| **Kết quả mong đợi** | - Đơn hôm qua tự đánh dấu `expired` và không thể bấm Duyệt.<br>- Đơn bấm **Từ chối** chuyển `rejected`, lưu `parent_note`, **không gửi** `add_minutes` và **không sửa** `Policy`. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-POL-EDGE-05 — Duyệt lại đơn/nhiệm vụ đã xử lý (`HTTP 409`) & Hạn mức xin thêm giờ trước `24:00`

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-EDGE-05` |
| **Tiêu đề / Tóm tắt** | Chặn duyệt trùng 2 lần để cộng giờ kép (`409`); kiểm tra giảm số lượt trẻ được xin thêm giờ gần nửa đêm |
| **Điều kiện tiên quyết** | - Có 1 đơn (`ChildRequest`) hoặc 1 nhiệm vụ (`RewardTask`) đã ở trạng thái `approved`/`rejected`. |
| **Dữ liệu kiểm thử** | - **API 1:** `POST /requests/{id}/respond` lặp lại trên đơn đã xử lý<br>- **API 2:** `POST /rewards/{id}/review` lặp lại trên task đã duyệt |
| **Các bước thực hiện** | 1. Gửi lại request duyệt trên đơn hoặc nhiệm vụ đã có kết quả trước đó.<br>2. Kiểm tra quy tắc `request_limits.py` lúc `23:40` (chỉ còn 1 lượt) / `23:50` (0 lượt). |
| **Kết quả mong đợi** | - Duyệt lại đơn/nhiệm vụ đã xử lý trả **`HTTP 409 Conflict`**, không cộng thêm phút lần 2.<br>- Trẻ xin thêm giờ lúc `> 23:45` bị giới hạn về `0` lượt. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-POL-EDGE-06 — Xóa nhiệm vụ thưởng giờ & Validation tạo nhiệm vụ (`RewardsPage`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-EDGE-06` |
| **Tiêu đề / Tóm tắt** | Phụ huynh xóa nhiệm vụ đã giao nhầm (`DELETE /rewards/{id}`) và chặn tạo nhiệm vụ tiêu đề rỗng / phút sai biên |
| **Điều kiện tiên quyết** | - Đang ở tab **Nhiệm vụ thưởng giờ** (`phuhuynh.demo@example.com`). |
| **Dữ liệu kiểm thử** | - **Xóa:** 1 nhiệm vụ đang chờ<br>- **Tạo lỗi:** `title: ""` hoặc `reward_minutes: 0` / `150` (`> 120`) |
| **Các bước thực hiện** | 1. Bấm nút **Xóa** trên một nhiệm vụ → kiểm tra danh sách & `AuditLog`.<br>2. Thử gửi `POST /rewards` với tiêu đề rỗng hoặc số phút thưởng ngoài khoảng `1–120` (`0` hoặc `150`). |
| **Kết quả mong đợi** | - Xóa thành công (`HTTP 200`), nhiệm vụ biến mất khỏi cả giao diện Phụ huynh lẫn Trẻ.<br>- Dữ liệu không hợp lệ bị từ chối **`HTTP 422`**. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-POL-EDGE-07 — Chống IDOR trên `/policy/*`, `/requests/*` & `/rewards/*` giữa 2 Phụ huynh (`404`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-EDGE-07` |
| **Tiêu đề / Tóm tắt** | Phụ huynh A không thể sửa Policy, đọc lịch sử, duyệt đơn hay duyệt/xóa nhiệm vụ của con Phụ huynh B |
| **Điều kiện tiên quyết** | - Có phiên Phụ huynh A (`phuhuynh.demo@example.com`) và ID thiết bị/đơn/nhiệm vụ của Phụ huynh B. |
| **Dữ liệu kiểm thử** | - **Endpoints:** `POST /policy/{dev_B}`, `GET /policy/{dev_B}/history`, `POST /requests/{req_B}/respond`, `POST /rewards/{task_B}/review`, `DELETE /rewards/{task_B}` |
| **Các bước thực hiện** | 1. Dùng cookie + `X-CSRF-Token` của Phụ huynh A gọi lần lượt các API trên nhắm vào ID của nhà B. |
| **Kết quả mong đợi** | - Tất cả trả **`HTTP 404 Not Found`**, không rò rỉ hay thay đổi dữ liệu của gia đình B. |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-POL-EDGE-08 — Hai danh sách `Blacklist` / `Whitelist` lưu riêng, nút Reset & báo lỗi trùng với thẻ đang tick

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-EDGE-08` |
| **Tiêu đề / Tóm tắt** | Đổi chế độ không làm mất danh sách của chế độ kia; Reset chỉ xóa danh sách đang chọn; ứng dụng vừa ở danh sách nâng cao vừa ở thẻ nhóm đang tick thì không cho lưu |
| **Điều kiện tiên quyết** | - Đang ở `PolicyEditorPage`. |
| **Dữ liệu kiểm thử** | - **Blacklist:** `path` = `C:\\Games\\test.exe` (chặn hẳn), `mspaint.exe` (chặn hẳn)<br>- **Whitelist:** `winword.exe` (nhóm `Học tập`)<br>- **Thẻ Mạng xã hội** chứa `notepad.exe` |
| **Các bước thực hiện** | 1. Chế độ `Blacklist`: thêm 2 luật trên. Đổi sang `Whitelist`: thêm `winword.exe` → **Lưu & Áp dụng**.<br>2. Mở lại trang, đổi về `Blacklist`: kiểm tra 2 luật cũ vẫn còn.<br>3. Bấm **Reset danh sách Blacklist** → hộp thoại xác nhận → OK.<br>4. Thêm `notepad.exe` vào danh sách đang chọn trong khi thẻ Mạng xã hội đang tick; thử lại sau khi bỏ tick, rồi tick lại và bấm **Lưu**. |
| **Kết quả mong đợi** | - Bước 1–2: policy lưu cả `blacklist_rules` và `whitelist_rules`; `rules` (bản Agent áp dụng) chỉ chứa danh sách của chế độ đang chọn. Dòng trạng thái ghi *"Danh sách Blacklist đang lưu 2 mục, được giữ nguyên khi đổi chế độ"*.<br>- Bước 3: hộp thoại *"Xóa toàn bộ 2 mục trong danh sách Blacklist? Danh sách Whitelist vẫn giữ nguyên…"*; chỉ Blacklist bị xóa, có hiệu lực sau khi bấm Lưu.<br>- Bước 4: khi thẻ đang tick → cảnh báo *"notepad.exe đang có trong danh sách … và trong thẻ "Mạng xã hội" đang bật…"*, không cho thêm/lưu; bỏ tick thẻ thì lưu được và mục trong thẻ vẫn còn (`category_items`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-POL-EDGE-09 — Nhóm tùy chỉnh bị từ chối khi trùng tên nhóm, tên rỗng hoặc trùng tên miền/ứng dụng giữa các nhóm (`HTTP 422`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-EDGE-09` |
| **Tiêu đề / Tóm tắt** | Giao diện và server (`DomainRulesConfig`) cùng chặn: nhóm tùy chỉnh trùng tên nhóm có sẵn hoặc nhóm đã tạo, tên rỗng, và cùng một tên miền / ứng dụng nằm ở hai nhóm khác nhau |
| **Điều kiện tiên quyết** | - Đang ở `PolicyEditorPage` của Bé An; đã có nhóm tùy chỉnh `Giải trí thêm` (chứa `example.com` và `mspaint.exe`) từ `PAR-POL-09`.<br>- Có `csrf_token` và `device_id` nếu gọi API trực tiếp (xem `postman/README.md`). |
| **Dữ liệu kiểm thử** | - **Tên nhóm vi phạm:** *(để trống)*, `Giải trí thêm` (trùng nhóm vừa tạo, đổi hoa/thường `GIẢI TRÍ THÊM`), `gaming`, `Education`<br>- **Trùng nội dung:** thêm `example.com` hoặc `mspaint.exe` vào nhóm thứ hai `Nhóm B`<br>- **Payload API:** `custom_categories` có 2 phần tử cùng `label`, hoặc 2 phần tử cùng domain `example.com` |
| **Các bước thực hiện** | 1. Bấm **+ Thêm nhóm** khi ô tên rỗng → quan sát cảnh báo.<br>2. Lần lượt nhập `GIẢI TRÍ THÊM`, `gaming`, `Education` → bấm **+ Thêm nhóm**.<br>3. Tạo `Nhóm B` hợp lệ → thêm `example.com` (hoặc `mspaint.exe`) vào nhóm này khi nhóm `Giải trí thêm` đã chứa nó → quan sát cảnh báo → thử bấm **Lưu & Áp dụng**.<br>4. *(API)* Gọi `POST /policy/{device_id}` với `custom_categories` trùng `label` rồi trùng domain giữa hai nhóm.<br>5. Chạy tự động: `cd openguard-server` → `.\.venv\Scripts\pytest.exe tests/test_policy_custom_categories.py -v`. |
| **Kết quả mong đợi** | - Bước 1: cảnh báo yêu cầu nhập tên nhóm, không tạo thẻ mới.<br>- Bước 2: cảnh báo `Nhóm "..." đã tồn tại.`, không phân biệt hoa/thường, và các tên nhóm có sẵn (`gaming`, `education`, `social_media`, `entertainment`, `inappropriate`, `uncategorized`) bị giữ chỗ.<br>- Bước 3: cảnh báo trùng tên miền/ứng dụng giữa các nhóm, không lưu được Policy mới.<br>- Bước 4: server trả **`HTTP 422`** (`Category name '...' already exists.` / `Domain '...' already exists in another category.`), **không** tạo phiên bản Policy mới.<br>- Bước 5: `3 passed` (`test_custom_categories_valid`, `test_duplicate_category_name_rejected`, `test_duplicate_domain_and_app_across_categories_rejected`). |
| **Kết quả thực tế** | *(Skip khi demo nhanh — điền khi kiểm tra sâu)* |
| **Trạng thái** | `Skip / Optional` |

---

### PAR-POL-EDGE-10 — Giới hạn phút riêng cho một ứng dụng (`notepad.exe · 10 phút`) và thẻ nhóm chỉ áp dụng khi được tick

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `PAR-POL-EDGE-10` |
| **Tiêu đề / Tóm tắt** | Ở chế độ Blacklist, luật tên `.exe` có số phút cho dùng đúng từng ấy phút mỗi ngày rồi đóng kèm thông báo; để trống số phút là chặn hẳn. Thẻ nhóm nội dung bỏ tick thì không áp dụng nhưng vẫn giữ dữ liệu |
| **Điều kiện tiên quyết** | - Agent chạy trên VM, Tray online, policy đang ở chế độ `Blacklist`. |
| **Dữ liệu kiểm thử** | - **Blacklist:** `notepad.exe` + `1` phút (demo nhanh; thực tế ví dụ `10`), `mspaint.exe` để trống số phút.<br>- **Thẻ Trò chơi (không tick):** `example-game.test` |
| **Các bước thực hiện** | 1. Thêm 2 luật trên ở **Kiểm soát Ứng dụng nâng cao**; danh sách hiện `⏱ 1 phút/ngày` và `CHẶN`. Thêm `example-game.test` vào thẻ Trò chơi nhưng **không tick** → **Lưu & Áp dụng**.<br>2. Trên VM mở `mspaint.exe`; mở Notepad và gõ liên tục hơn 1 phút.<br>3. `nslookup example-game.test 127.0.0.1`.<br>4. Tick thẻ Trò chơi → Lưu → chạy lại bước 3. |
| **Kết quả mong đợi** | - `mspaint.exe` bị đóng ngay (luật chặn).<br>- Notepad dùng được, hết 1 phút thì bị đóng với thông báo *"Em đã dùng hết số phút bố mẹ cho phép với ứng dụng này hôm nay."*; mở lại trong ngày bị đóng tiếp; sang ngày mới đếm lại từ 0. Thời gian chỉ đếm khi Notepad ở cửa sổ trước và máy không khóa/rảnh.<br>- Bước 3: `example-game.test` phân giải bình thường (thẻ chưa tick); bước 4: bị chặn `NXDOMAIN`.<br>- Số phút chỉ có ở Blacklist và chỉ cho luật tên `.exe`; Whitelist không có ô số phút.<br>- Test tự động: `openguard-agent: pytest tests/test_app_daily_limit.py -v`, `openguard-server: pytest tests/test_policy_app_lists.py -v`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
