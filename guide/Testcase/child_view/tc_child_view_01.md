# Phân vùng 1 — Child View (Web): Happy Cases & Demo Báo cáo Đồ án (`CV-DEMO-01`..`09`)

> **Phân vùng:** **Bắt buộc chạy khi Demo / Quay clip Báo cáo Đồ án** · **Số lượng:** `9 / 10` test case tối đa  
> **Xem tiếp Phân vùng 2 (Edge Cases — Có thể Skip):** [tc_child_view_02_edge_cases.md](./tc_child_view_02_edge_cases.md)  
> **URL giao diện:** `http://localhost:5173` · **API:** `/auth/child-view-code`, `/auth/child-login`, `/reports/{id}/*`, `/rewards`, `/audit`

## Tài khoản & Dữ liệu kiểm thử mẫu

| Vai trò | Email (User) / Cách vào | Mật khẩu / Mã | Ghi chú |
| --- | --- | --- | --- |
| Phụ huynh (mẫu) | `phuhuynh.demo@example.com` | `DemoPassword123!` | Tạo **Mã Trẻ em** (`Mã Trẻ em`) hoặc bấm **`Xem như Trẻ`** |
| Trẻ em (`child-view` thực) | Tab **Trẻ em (Chỉ đọc)** trên màn hình Đăng nhập | Mã 8 ký tự (hạn 10 phút, dùng 1 lần) | Phiên thực `role="child-view"` gắn chặt với 1 `child_id` (ví dụ **Bé An**) |

> **Tự động hóa:** các case này có test API tương ứng ở `openguard-server/tests/test_ogk076_child_view.py` (đăng nhập bằng mã, IDOR, audit) — phần giao diện (tên nút, nhãn, toast) phải kiểm tra tay.
> **Lưu ý tài khoản mới:** phụ huynh do Admin tạo phải đổi mật khẩu tạm ở lần đăng nhập đầu tiên (xem `tc_change_password.md`) rồi mới tạo được **Mã Trẻ em**; tài khoản demo `phuhuynh.demo@example.com` không bị ép đổi.

---

### CV-DEMO-01 — Đăng nhập phiên `child-view` thực bằng mã 8 ký tự & Kiểm tra giao diện tối giản

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-DEMO-01` |
| **Tiêu đề / Tóm tắt** | Phụ huynh cấp mã 8 ký tự, trẻ đăng nhập thành công và chỉ thấy đúng 3 mục minh bạch cho trẻ |
| **Điều kiện tiên quyết** | - Phụ huynh đang đăng nhập `phuhuynh.demo@example.com` / `DemoPassword123!` và có hồ sơ **Bé An**.<br>- Đã có sẵn trình duyệt khác / tab ẩn danh để đóng vai máy/trình duyệt của trẻ. |
| **Dữ liệu kiểm thử** | - **Phụ huynh cấp mã:** `phuhuynh.demo@example.com` / `DemoPassword123!`<br>- **Mã 8 ký tự:** Sinh từ nút **Mã Trẻ em** trên thẻ **Bé An** (ví dụ `K7M9P2XQ`) |
| **Các bước thực hiện** | 1. Trên trình duyệt Phụ huynh, vào **Tổng quan**, trên thẻ **Bé An** bấm **Mã Trẻ em** (`POST /auth/child-view-code`) để lấy mã 8 ký tự.<br>2. Mở tab ẩn danh vào `http://localhost:5173` → chuyển sang tab **Trẻ em (Chỉ đọc)** → nhập mã vừa lấy → bấm **Vào Chế độ Trẻ em**.<br>3. Quan sát thanh menu bên trái (Sidebar) và góc trên bên phải (Topbar). |
| **Kết quả mong đợi** | - `POST /auth/child-login` trả `HTTP 200`, `role: "child-view"`, gắn đúng `child_id` của Bé An; `GET /auth/me` trả cùng `role`/`child_id`.<br>- Sidebar chỉ có **3 mục**: **Hôm nay em đã dùng gì**, **Nhiệm vụ thưởng giờ**, **Nhật ký Audit** (không có Tổng quan, Yêu cầu hay nút chỉnh Luật).<br>- Topbar hiện badge vai trò **`Chế độ Trẻ em`** và **không có** nút `← Quay lại Phụ huynh`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### CV-DEMO-02 — Màn hình "Hôm nay em đã dùng gì", Biểu đồ 7 ngày & Thẻ "Bố mẹ đã đổi luật gì?" (NT5)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-DEMO-02` |
| **Tiêu đề / Tóm tắt** | Hiển thị ngôn ngữ thân thiện cho trẻ về thời lượng hôm nay, xu hướng 7 ngày, luật hiện tại đang áp dụng & lịch sử đổi luật |
| **Điều kiện tiên quyết** | - Đang ở phiên `child-view` của **Bé An** (`CV-DEMO-01`).<br>- Bé An có dữ liệu sự kiện mẫu (từ `seed_demo_data.py` hoặc Agent sync lên); thiết bị có Policy mặc định hoặc đã có chỉnh sửa. |
| **Dữ liệu kiểm thử** | - **Phiên:** `child-view` (Bé An) |
| **Các bước thực hiện** | 1. Tại tab **Hôm nay em đã dùng gì**, quan sát thẻ `KidTodayCard` ở trên cùng.<br>2. Cuộn xuống xem biểu đồ cột **7 ngày qua em dùng máy bao nhiêu?** (`UsageBarChart`).<br>3. Cuộn xuống thẻ **Luật hiện tại & Lịch sử thay đổi** (`KidRulesCard`). |
| **Kết quả mong đợi** | - `KidTodayCard` diễn đạt thời lượng hôm nay, trang web hay mở và số lượt bị chặn bằng câu chữ tự nhiên dễ hiểu cho trẻ.<br>- Thời lượng tổng và của từng ứng dụng hiện **giờ phút giây** giống Tray (ví dụ `1 giờ 15 phút 30 giây`; dưới 1 phút chỉ hiện `45 giây`).<br>- Biểu đồ 7 ngày hiển thị đủ 7 cột theo ngày Việt Nam (tô sáng ngày hôm nay).<br>- `KidRulesCard` **luôn hiển thị mục `Luật hiện tại đang áp dụng`** (giờ ngày thường/cuối tuần, lịch tuần, nhóm web/app đang chặn, SafeSearch) dù bố mẹ chưa đổi luật bao giờ, và hiện tiếp **Lịch sử thay đổi gần đây** bên dưới nếu có chỉnh sửa. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### CV-DEMO-03 — Mở rộng "Xem báo cáo chi tiết như bố mẹ" & Ẩn nút Xóa dữ liệu (F3)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-DEMO-03` |
| **Tiêu đề / Tóm tắt** | Trẻ có thể bấm xem chi tiết Top App, Top Domain, Heatmap 15 phút như bố mẹ nhưng không thấy nút xóa dữ liệu |
| **Điều kiện tiên quyết** | - Đang ở tab **Hôm nay em đã dùng gì** trong phiên `child-view` của Bé An. |
| **Dữ liệu kiểm thử** | - **Phiên:** `child-view` (Bé An) |
| **Các bước thực hiện** | 1. Ở cuối trang **Hôm nay em đã dùng gì**, bấm nút **Xem báo cáo chi tiết như bố mẹ**.<br>2. Quan sát các bảng/biểu đồ mở ra và kiểm tra góc trên bên phải tiêu đề trang. |
| **Kết quả mong đợi** | - Mở ra đầy đủ Top App (hiển thị tên thân thiện), Top Domain (`eTLD+1` — không lộ URL đầy đủ theo NT2), danh sách mục bị chặn và Heatmap 15 phút.<br>- **Không hiển thị** nút đỏ **Xóa toàn bộ dữ liệu** ở đầu trang (`user.role !== "child-view"`). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### CV-DEMO-04 — Trẻ xem & báo hoàn thành Nhiệm vụ thưởng giờ (`RewardsPage`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-DEMO-04` |
| **Tiêu đề / Tóm tắt** | Trẻ xem danh sách nhiệm vụ bố mẹ giao, bấm **Làm**, nhập ghi chú ngắn rồi bấm **Hoàn thành** |
| **Điều kiện tiên quyết** | - Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`) đã giao trước 1 nhiệm vụ cho Bé An ở tab **Nhiệm vụ thưởng giờ** (ví dụ: *"Làm xong 5 bài Toán"*, `+15 phút`, trạng thái `assigned`).<br>- Đang đăng nhập phiên `child-view` của Bé An. |
| **Dữ liệu kiểm thử** | - **Phiên:** `child-view` (Bé An)<br>- **Ghi chú của trẻ:** `Con đã làm xong hết rồi ạ!` |
| **Các bước thực hiện** | 1. Trong phiên `child-view`, bấm tab **Nhiệm vụ thưởng giờ**.<br>2. Kiểm tra trên trang không có form **Giao nhiệm vụ mới** của phụ huynh.<br>3. Ở nhiệm vụ **Mới giao**, bấm **Làm** (`POST /rewards/{task_id}/child-action`, `action: "accept"`).<br>4. Nhập ghi chú `Con đã làm xong hết rồi ạ!` → bấm **Hoàn thành** (`action: "complete"`) → bấm OK. |
| **Kết quả mong đợi** | - Sau bước 3: nhãn **Trẻ đang làm**, nút đổi thành **Hoàn thành / Bỏ qua**.<br>- Sau bước 4: `HTTP 200` (`status: "completed_pending"`), toast `"Đã báo hoàn thành! Đang chờ bố mẹ duyệt."`, nhãn **Trẻ báo xong — chờ duyệt**.<br>- Trẻ không có nút Duyệt / Không duyệt / Xóa của phụ huynh.<br>- Nhật ký Audit có **Trẻ nhận làm nhiệm vụ** và **Trẻ báo hoàn thành nhiệm vụ**. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### CV-DEMO-05 — Trẻ xem Nhật ký Audit chỉ đọc & Lọc thay đổi luật (`AuditPage`)

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-DEMO-05` |
| **Tiêu đề / Tóm tắt** | Trẻ tự kiểm tra toàn bộ lịch sử thao tác của bố mẹ và Admin đối với mình (Minh bạch NT5) |
| **Điều kiện tiên quyết** | - Đang đăng nhập phiên `child-view` của Bé An. |
| **Dữ liệu kiểm thử** | - **Phiên:** `child-view` (Bé An) |
| **Các bước thực hiện** | 1. Trong phiên `child-view`, bấm tab **Nhật ký Audit**.<br>2. Bấm thử bộ lọc **Thay đổi luật (n)** vs **Tất cả**.<br>3. Bấm **Xem chi tiết** ở cột `Giá trị cũ` / `Giá trị mới` của 1 dòng `Cập nhật Luật & Lịch`. |
| **Kết quả mong đợi** | - `GET /audit` trả `HTTP 200`, chỉ gồm các bản ghi có `child_id` **đúng của Bé An** (log riêng của anh/chị/em và log chung cấp gia đình `child_id=null` **không** hiển thị cho trẻ).<br>- Bảng có đủ cột `Thời gian`, `Vai trò`, `Hành động`, `Giá trị cũ`, `Giá trị mới`, `IP`; vai trò của chính trẻ hiện là `Chế độ Trẻ em`; giao diện hoàn toàn chỉ đọc.<br>- Việc phụ huynh tạo mã (`Tạo mã Chế độ Trẻ em`) và trẻ vào chế độ (`Chuyển sang Chế độ Trẻ em`) cũng nằm trong danh sách (minh bạch). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### CV-DEMO-06 — Phụ huynh bấm "Xem thử như Trẻ" từ Trang Tổng quan

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-DEMO-06` |
| **Tiêu đề / Tóm tắt** | Phụ huynh xem thử nhanh góc nhìn của con ngay trong phiên Phụ huynh và quay lại dễ dàng |
| **Điều kiện tiên quyết** | - Đang đăng nhập bằng tài khoản Phụ huynh (`phuhuynh.demo@example.com` / `DemoPassword123!`). |
| **Dữ liệu kiểm thử** | - **Tài khoản Phụ huynh:** `phuhuynh.demo@example.com` / `DemoPassword123!` |
| **Các bước thực hiện** | 1. Tại **Tổng quan**, trên thẻ của **Bé An**, bấm nút **Xem như Trẻ**.<br>2. Quan sát giao diện chuyển sang màn hình của Bé An (tương tự `CV-DEMO-02`).<br>3. Bấm nút **`← Quay lại Phụ huynh`** trên thanh Topbar góc phải. |
| **Kết quả mong đợi** | - Bước 2: Hiển thị giao diện trẻ cho Bé An (chỉ là xem thử ở phía trình duyệt, vẫn dùng phiên Phụ huynh), trên Topbar hiện nút **`← Quay lại Phụ huynh`** và badge chuyển thành **`Chế độ Trẻ em`**.<br>- Bước 3: Thoát chế độ xem thử và quay ngay về trang **Tổng quan** của Phụ huynh mà không cần đăng nhập lại. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### CV-DEMO-07 — Đối chiếu số liệu Minh bạch NT2/NT5 giữa Web Trẻ em & Web Phụ huynh

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-DEMO-07` |
| **Tiêu đề / Tóm tắt** | Xác minh dữ liệu thời lượng, Top App, Top Domain và lượt chặn trên màn hình của Trẻ khớp 100% với Phụ huynh |
| **Điều kiện tiên quyết** | - Mở 2 cửa sổ trình duyệt: 1 cửa sổ Phụ huynh (`phuhuynh.demo@example.com`), 1 cửa sổ `child-view` của **Bé An**. |
| **Dữ liệu kiểm thử** | - **Phụ huynh:** `phuhuynh.demo@example.com` / `DemoPassword123!`<br>- **Trẻ:** Phiên `child-view` của Bé An |
| **Các bước thực hiện** | 1. Ở cửa sổ Phụ huynh, mở **Báo cáo** của Bé An.<br>2. Ở cửa sổ Trẻ em, mở **Hôm nay em đã dùng gì** → bấm **Xem báo cáo chi tiết như bố mẹ**.<br>3. So sánh Tổng phút hôm nay, Top App, Top Domain và số lượt chặn giữa 2 màn hình. |
| **Kết quả mong đợi** | - Hai màn hình cùng gọi các API `/reports/{child_id}/*` nên số phút hôm nay, Top App, Top Domain và danh sách bị chặn **khớp hoàn toàn 100%** (trẻ và bố mẹ nhìn thấy cùng một sự thật, không giấu dữ liệu). |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### CV-DEMO-08 — Nhiệm vụ trên máy trẻ (Tray): thông báo → Làm → Hoàn thành → bố mẹ duyệt tùy số phút

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-DEMO-08` |
| **Tiêu đề / Tóm tắt** | Bố mẹ giao nhiệm vụ trên Web, máy trẻ hiện thông báo; trẻ thao tác trong mục **Nhiệm vụ của em** của Tray; bố mẹ tải lại Web và duyệt với số phút tự chọn |
| **Điều kiện tiên quyết** | - VM máy trẻ đã cài Agent bản mới (có mục **Nhiệm vụ của em** trên menu biểu tượng khiên) và đang online.<br>- Phụ huynh đăng nhập Web. |
| **Dữ liệu kiểm thử** | - **Nhiệm vụ:** `Dọn phòng`, `+15 phút`<br>- **Số phút khi duyệt:** `20` |
| **Các bước thực hiện** | 1. Web phụ huynh → **Nhiệm vụ thưởng giờ** → giao `Dọn phòng` +15 phút cho Bé An.<br>2. Trên VM, chờ thông báo **"🎯 Bố mẹ giao nhiệm vụ mới"** (vài giây nếu WebSocket đang nối, tối đa ~30 giây).<br>3. Chuột phải biểu tượng khiên → **Nhiệm vụ của em** → ở thẻ `Dọn phòng` bấm **Làm**.<br>4. Bấm **Hoàn thành** → **Yes**.<br>5. Web phụ huynh bấm **Tải lại**; ở dòng `Dọn phòng` đổi ô số phút thành `20` → bấm **Duyệt & Thưởng**.<br>6. Trên VM mở lại **Nhiệm vụ của em** và xem thời gian còn lại trên Tray. |
| **Kết quả mong đợi** | - Bước 2: thông báo có tên nhiệm vụ và "thưởng 15 phút".<br>- Bước 3: thẻ đổi sang **⏳ Em đang làm**, nút **Hoàn thành / Bỏ qua**; Web phụ huynh (sau Tải lại) thấy **Trẻ đang làm** và **không có nút Xóa**.<br>- Bước 4: thẻ **📨 Đã báo xong, chờ bố mẹ duyệt**.<br>- Bước 5: `POST /rewards/{id}/review` với `reward_minutes: 20` trả `HTTP 200`, nhãn **Đã thưởng +20p**.<br>- Bước 6: thẻ **✅ Bố mẹ đã duyệt +20 phút**; thời gian còn lại của trẻ tăng 20 phút. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |

---

### CV-DEMO-09 — Từ chối / Bỏ qua nhiệm vụ & chỉ xóa được nhiệm vụ Mới giao

| Trường thông tin | Nội dung |
| --- | --- |
| **Test Case ID** | `CV-DEMO-09` |
| **Tiêu đề / Tóm tắt** | Trẻ từ chối hoặc bỏ qua thì Web hiện **Trẻ từ chối / bỏ qua** và giữ lại để lưu vết; bố mẹ chỉ xóa được nhiệm vụ **Mới giao**, khi đó trẻ thấy **Bố mẹ đã hủy** |
| **Điều kiện tiên quyết** | Như `CV-DEMO-08`. |
| **Dữ liệu kiểm thử** | - Nhiệm vụ A: `Rửa bát`<br>- Nhiệm vụ B: `Đọc sách`<br>- Nhiệm vụ C: `Tưới cây` |
| **Các bước thực hiện** | 1. Giao 3 nhiệm vụ A, B, C.<br>2. Trên Tray: A bấm **Từ chối** → Yes. B bấm **Làm** rồi **Bỏ qua** → Yes. C không bấm gì.<br>3. Web phụ huynh bấm **Tải lại**.<br>4. Bấm **Xóa** ở C → OK.<br>5. Trên VM mở lại **Nhiệm vụ của em**. |
| **Kết quả mong đợi** | - Bước 3: A và B có nhãn **Trẻ từ chối / bỏ qua**, **không có nút Xóa** (hiện dòng "Trẻ đã phản hồi, giữ lại để lưu vết"); chỉ C (**Mới giao**) có nút **Xóa**.<br>- Bước 4: C biến khỏi danh sách của phụ huynh; VM hiện thông báo **"🗑️ Bố mẹ đã hủy nhiệm vụ"**. A và B vẫn còn trên Web.<br>- Bước 5: Tray giữ lịch sử: A, B **🙅 Em đã từ chối / bỏ qua**, C **🗑️ Bố mẹ đã hủy**, không còn nút bấm.<br>- Gọi thẳng `DELETE /rewards/{id}` cho nhiệm vụ khác **Mới giao** trả `409`. |
| **Kết quả thực tế** | *(Chưa chạy — điền khi thực hiện kiểm thử)* |
| **Trạng thái** | `Not Run` |
