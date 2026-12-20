# Phân vùng — Automation (Nghiệm thu, An ninh, Hồi quy & Postman): `AUTO-01`..`07`

> **Phân vùng:** **Chạy 1 lần trước khi Demo / nộp báo cáo; chụp kết quả `pytest` đưa vào Phụ lục A (mục 10) của báo cáo** · **Số lượng:** `7 / 10` test case tối đa  
> **Nguồn đối chiếu:** `guide/03_huong_dan_test_tinh_nang.md` — **Nhóm VI** (Acceptance / Security / Regression) và **Nhóm VII** (Postman)  
> **Khác với các phân vùng khác:** không thao tác trên Web/VM mà chạy lệnh trong terminal; mỗi case có số test mong đợi để đối chiếu.

## Môi trường chạy mẫu

| Thành phần | Lệnh / Đường dẫn | Ghi chú |
| --- | --- | --- |
| Test Server | `cd openguard-kids\openguard-server` → `.\.venv\Scripts\pytest.exe ...` | Dùng `.venv` riêng của Server |
| Test Agent | `cd openguard-kids\openguard-agent` → `.\.venv\Scripts\pytest.exe ...` | Dùng `.venv` riêng của Agent |
| Postman | `postman\OpenGuard_Kids.postman_collection.json` | Tắt `Enable SSL certificate verification` (chứng chỉ tự ký) |
| Tài khoản mẫu | `phuhuynh.demo@example.com` / `DemoPassword123!` | Chỉ dùng cho `AUTO-06` |

---

### AUTO-01 — Nghiệm thu định lượng F1 & F2 (`tests/acceptance/test_f1_f2_criteria.py`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTO-01` |
| **Tiêu đề / Tóm tắt** | Chạy bộ nghiệm thu đối chiếu các tiêu chí định lượng của đề bài cho F1 (thời gian) và F2 (lọc ứng dụng/website) |
| **Điều kiện tiên quyết** | - Đã cài thư viện trong `.venv` của Server (`pip install -r requirements.txt`). |
| **Dữ liệu kiểm thử** | - **F1:** quota `3` phút + ân hạn `60s`, lịch `7×48`, sai số `≤ ±30s/giờ`, lùi đồng hồ `3 giờ`, 2 nhóm ứng dụng độc lập<br>- **F2:** đổi tên `notepad.exe`, bộ `50` tên miền (`>= 95%` chặn đúng, `0` dương tính giả với `20` miền giáo dục), SafeSearch bằng CNAME |
| **Các bước thực hiện** | 1. `cd openguard-server`.<br>2. Chạy: `.\.venv\Scripts\pytest.exe tests/acceptance/test_f1_f2_criteria.py -v`. |
| **Kết quả mong đợi** | - `2 passed`: `test_f1_quota_schedule_accuracy_rollback_and_independent_groups` và `test_f2_sha256_renamed_exe_50_domain_block_and_safesearch`.<br>- Kết quả khớp bảng đối chiếu F1/F2 ở mục 6.2 của báo cáo. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTO-02 — Bộ kiểm thử An ninh (`tests/security/test_security_suite.py`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTO-02` |
| **Tiêu đề / Tóm tắt** | Chạy bộ kiểm thử bảo mật tổng hợp: băm Argon2id, khóa tài khoản, rate limit, CSRF, SQL Injection, thu hồi JWT, IDOR và RBAC 3 vai trò |
| **Điều kiện tiên quyết** | - Như `AUTO-01`. |
| **Dữ liệu kiểm thử** | - **Nhóm kiểm tra:** `argon2id/lockout/rate-limit`, `csrf/sqli/jwt-revocation`, `idor/rbac` |
| **Các bước thực hiện** | 1. `cd openguard-server`.<br>2. Chạy: `.\.venv\Scripts\pytest.exe tests/security/test_security_suite.py -v`. |
| **Kết quả mong đợi** | - `3 passed`: `test_argon2id_hash_and_lockout_and_rate_limit`, `test_csrf_validation_and_sqli_and_jwt_revocation`, `test_idor_parent_isolation_and_3_role_rbac`.<br>- Khớp mục *Bộ kiểm thử bảo mật* ở mục 6.2 của báo cáo và các case `ADMIN-EDGE-06/07`, `CV-EDGE-03`, `PAR-OV-EDGE-05/06`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTO-03 — Kiểm tra tài liệu: Hợp đồng API, `PRIVACY.md` & Tài liệu bàn giao

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTO-03` |
| **Tiêu đề / Tóm tắt** | Đảm bảo tài liệu luôn khớp với code: mọi route OpenAPI nằm trong `docs/api_contract.md`, `PRIVACY.md` mô tả đủ cột/bảng dữ liệu, bộ tài liệu bàn giao có đủ mục bắt buộc |
| **Điều kiện tiên quyết** | - Đã cập nhật `docs/api_contract.md` cho mọi route mới (vd: `/auth/change-password`, `/reports/{child_id}/current-policy`). |
| **Dữ liệu kiểm thử** | - **Test:** `test_ogk012_api_contract.py` (2), `test_ogk013_privacy_doc.py` (4), `test_ogk089_docs.py` (1) |
| **Các bước thực hiện** | 1. `cd openguard-server`.<br>2. Chạy: `.\.venv\Scripts\pytest.exe tests/test_ogk012_api_contract.py tests/test_ogk013_privacy_doc.py tests/test_ogk089_docs.py -v`.<br>3. *(Tùy chọn)* Thêm 1 route mới vào `app/routers/*.py` mà chưa ghi vào `docs/api_contract.md` → chạy lại → rồi hoàn tác. |
| **Kết quả mong đợi** | - Bước 2: `7 passed`.<br>- Bước 3: `test_openapi_docs_match_api_contract_and_no_api_prefix_drift` **FAIL** với thông báo `Route ... chưa có trong api_contract.md` → chứng tỏ tài liệu không thể lệch khỏi code mà không bị phát hiện.<br>- *Lưu ý:* nếu có route mới chưa được ghi vào `docs/api_contract.md` thì test này sẽ fail cho đến khi bổ sung. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTO-04 — Hồi quy (Regression) & Đồng bộ `shared utils` giữa Server và Agent

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTO-04` |
| **Tiêu đề / Tóm tắt** | Chạy các test hồi quy sau khi dọn dẹp mã nguồn và kiểm tra các hàm dùng chung (`schedule_utils`, `app_names`) ở Server và Agent giống nhau |
| **Điều kiện tiên quyết** | - Như `AUTO-01`; cả hai `.venv` (Server và Agent) đã sẵn sàng. |
| **Dữ liệu kiểm thử** | - **Server:** `test_schedule_utils.py`, `test_app_names.py`, `test_cleanup_regressions.py`<br>- **Agent:** `test_schedule_utils.py`, `test_app_names.py`, `test_cleanup_regressions.py` |
| **Các bước thực hiện** | 1. `cd openguard-server` → chạy: `.\.venv\Scripts\pytest.exe tests/test_schedule_utils.py tests/test_app_names.py tests/test_cleanup_regressions.py -v`.<br>2. `cd ..\openguard-agent` → chạy: `.\.venv\Scripts\pytest.exe tests/test_schedule_utils.py tests/test_app_names.py tests/test_cleanup_regressions.py -v`. |
| **Kết quả mong đợi** | - Cả hai lần chạy: tất cả test **passed**, trong đó có `test_shared_utils_stay_in_sync_with_agent` (bản sao `schedule_utils`/`app_names` ở Server và Agent không bị lệch nhau).<br>- Các test hồi quy khác (giới hạn hàng đợi `pending` của WebSocket, cache mã hóa, gộp truy vấn báo cáo) không lỗi. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTO-05 — Nghiệm thu lọc DNS `50` tên miền & Kiểm tra đóng gói EXE / Docker / Inno Setup

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTO-05` |
| **Tiêu đề / Tóm tắt** | Chạy bộ nghiệm thu DNS (`>= 95%`) trên Agent và kiểm tra cấu hình đóng gói: PyInstaller sinh đủ 2 file EXE, Inno Setup cài Service + ACL + Tray tự khởi động, Dockerfile Server chạy non-root cổng `8443` |
| **Điều kiện tiên quyết** | - Như `AUTO-04`. |
| **Dữ liệu kiểm thử** | - **Agent:** `tests/test_dns_acceptance_50.py` (3), `tests/packaging/test_ogk087_packaging_agent.py` (3)<br>- **Server:** `tests/test_ogk086_packaging_server.py` (2) |
| **Các bước thực hiện** | 1. `cd openguard-agent` → chạy: `.\.venv\Scripts\pytest.exe tests/test_dns_acceptance_50.py tests/packaging/test_ogk087_packaging_agent.py -v`.<br>2. `cd ..\openguard-server` → chạy: `.\.venv\Scripts\pytest.exe tests/test_ogk086_packaging_server.py -v`. |
| **Kết quả mong đợi** | - Bước 1: `6 passed` (gồm kiểm tra tạo `.ico` hợp lệ, `build_agent.spec` build cả `OGKAgent.exe` lẫn `OGKAgentTray.exe`, `openguard_kids_setup.iss` cài Service, đặt ACL và đăng ký Tray tự khởi động).<br>- Bước 2: `2 passed` (Dockerfile dùng người dùng không đặc quyền và cổng `8443`; `docker-compose`/`systemd` giữ SQLite và mount `certs`).<br>- Khớp `AG-NET-EDGE-07` (50 tên miền) và `AG-INS-05/06` (Service + Tray trên VM). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTO-06 — Kiểm thử nhanh API bằng Postman Collection (`Nhóm VII`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTO-06` |
| **Tiêu đề / Tóm tắt** | Import Postman Collection, đăng nhập và chạy các request mẫu để xác nhận API thật trả đúng mã và tự lưu biến (`csrf_token`, `child_id`, `device_id`...) |
| **Điều kiện tiên quyết** | - Server `:8443` đang chạy, đã `seed_demo_data.py`.<br>- Đã cài Postman. |
| **Dữ liệu kiểm thử** | - **Collection:** `postman\OpenGuard_Kids.postman_collection.json` — `8` folder, `40` request: `1. Health & Auth`, `2. Children & Overview`, `3. Enroll & Device Tokens`, `4. Policy & Heartbeat`, `5. Events Batch`, `6. Commands & Requests NT3`, `7. Reports, Audit & Privacy`, `8. Admin Console`<br>- **Tài khoản:** `phuhuynh.demo@example.com` / `DemoPassword123!` |
| **Các bước thực hiện** | 1. Postman → **Import** file collection; **Settings → General** → tắt `Enable SSL certificate verification`.<br>2. Chạy `1. Health & Auth` → `GET /health`, rồi `POST /auth/login`.<br>3. Chạy `2. Children & Overview` → `GET /children/overview`.<br>4. *(Tùy chọn)* Chạy `POST /enroll/create-code` → `POST /enroll/device` để lấy `device_token`, `refresh_token`.<br>5. Chạy lần lượt các folder `4`, `5`, `6`, `7` để thử Policy, Event Batch, Requests và Báo cáo. |
| **Kết quả mong đợi** | - Bước 2: `GET /health` trả `HTTP 200`; `POST /auth/login` trả `HTTP 200` và lưu cookie `ogk_session` + `csrf_token`.<br>- Bước 3: trả `200` và lưu `child_id`, `device_id`.<br>- Bước 4–5: các request ghi gắn `csrf_token` thành công; thiếu `csrf_token` thì trả `HTTP 403` (khớp `PAR-OV-EDGE-06`).<br>- Các API đã đăng nhập bằng phụ huynh nhưng gọi `/admin/*` trả `HTTP 403` (khớp `ADMIN-EDGE-06`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### AUTO-07 — Chạy toàn bộ bộ test Server + Agent & Build Web trước khi nộp

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `AUTO-07` |
| **Tiêu đề / Tóm tắt** | Chốt số liệu cuối cùng cho Chương 6 của báo cáo: chạy toàn bộ `pytest` của Server và Agent, build Web để chắc chắn không lỗi |
| **Điều kiện tiên quyết** | - Đã hoàn tất `AUTO-01`..`05` và cập nhật `docs/api_contract.md` cho mọi route mới. |
| **Dữ liệu kiểm thử** | - **Server:** thư mục `openguard-server\tests`<br>- **Agent:** thư mục `openguard-agent\tests`<br>- **Web:** `openguard-web` |
| **Các bước thực hiện** | 1. `cd openguard-server` → `.\.venv\Scripts\pytest.exe -o addopts="" -q`.<br>2. `cd ..\openguard-agent` → `.\.venv\Scripts\pytest.exe -o addopts="" -q`.<br>3. `cd ..\openguard-web` → `npm run build`.<br>4. Chụp màn hình dòng tổng kết của từng lệnh và cập nhật bảng ở mục 6.1 của báo cáo. |
| **Kết quả mong đợi** | - Server và Agent: không có test nào `failed` (không còn lỗi `test_ogk012_api_contract`); số test khớp với số ghi trong bảng ở mục 6.1.<br>- `npm run build` kết thúc thành công, không lỗi biên dịch. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
