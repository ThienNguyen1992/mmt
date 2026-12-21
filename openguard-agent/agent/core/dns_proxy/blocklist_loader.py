"""Trình nạp bảng phân loại tên miền 6 nhóm và các cấu hình lọc mặc định theo độ tuổi."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from agent.core.dns_proxy.domain_matcher import normalize_domain

# Danh sách 6 nhóm phân loại tên miền bắt buộc phải có khi đọc bảng phân loại.
REQUIRED_CATEGORIES = (
    "education",
    "entertainment",
    "social_media",
    "gaming",
    "inappropriate",
    "uncategorized",
)

# Nhóm tên miền bị chặn mặc định theo từng độ tuổi (age_preset) khi không cấu hình riêng.
DEFAULT_PRESET_BLOCKED: dict[str, set[str]] = {
    "6-11": {"social_media", "gaming", "inappropriate"},
    "12-15": {"inappropriate"},
}

# Các tên miền khởi tạo DNS-over-HTTPS (DoH) phổ biến cần nhận diện để chống vượt rào DNS.
DOH_BOOTSTRAP_DOMAINS: tuple[str, ...] = (
    "dns.google",
    "cloudflare-dns.com",
    "mozilla.cloudflare-dns.com",
    "dns.quad9.net",
    "dns.adguard-dns.com",
)


# Các bước thực hiện:
# 1. Lấy đường dẫn tuyệt đối của tệp hiện tại và khởi tạo danh sách đường dẫn ứng viên.
# 2. Nếu chạy từ bản đóng gói PyInstaller (_MEIPASS), thêm đường dẫn tới thư mục data đóng gói.
# 3. Bổ sung các đường dẫn tương đối tới thư mục data trong monorepo.
# 4. Duyệt danh sách và trả về đường dẫn đầu tiên tồn tại dưới dạng tệp, hoặc trả về ứng viên đầu tiên.
def resolve_default_categories_csv() -> Path:
    """Tìm đường dẫn tới tệp ``domain_categories.csv`` trong monorepo hoặc thư mục đóng gói.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: Path(".../data/domain_categories.csv")
    """
    here = Path(__file__).resolve()
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "data" / "domain_categories.csv")
    candidates.extend(
        [
            here.parents[4] / "openguard-server" / "data" / "domain_categories.csv",
            here.parents[3] / "data" / "domain_categories.csv",
            here.parents[2] / "data" / "domain_categories.csv",
        ]
    )
    for path in candidates:
        if path.is_file():
            return path
    return candidates[0]


# Các bước thực hiện:
# 1. Xác định đường dẫn tệp CSV (dùng csv_path nếu có, ngược lại gọi resolve_default_categories_csv).
# 2. Mở tệp CSV với utf-8 và đọc từng dòng qua csv.DictReader.
# 3. Chuẩn hóa tên miền và tên nhóm; bỏ qua dòng nếu tên miền rỗng hoặc nhóm không nằm trong REQUIRED_CATEGORIES.
# 4. Lưu cặp {domain: category} vào từ điển kết quả.
# 5. Nếu include_doh=True, bổ sung các tên miền trong DOH_BOOTSTRAP_DOMAINS với nhóm "doh" (không ghi đè nếu đã có).
def load_category_map(
    csv_path: Path | str | None = None, include_doh: bool = False
) -> dict[str, str]:
    """Đọc tệp CSV phân loại tên miền thành từ điển ``{domain: category}``.

    Ví dụ Input: csv_path="data/domain_categories.csv", include_doh=True
    Ví dụ Output: {"facebook.com": "social_media", "dns.google": "doh"}
    """
    path = Path(csv_path) if csv_path is not None else resolve_default_categories_csv()
    category_map: dict[str, str] = {}
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            domain = normalize_domain(row.get("domain") or "")
            category = (row.get("category") or "").strip().lower()
            if not domain or category not in REQUIRED_CATEGORIES:
                continue
            category_map[domain] = category
    if include_doh:
        for doh_domain in DOH_BOOTSTRAP_DOMAINS:
            category_map.setdefault(doh_domain, "doh")
    return category_map


# Các bước thực hiện:
# 1. Lấy từ điển domain_rules (mặc định {} nếu None) và kiểm tra trường blocked_categories.
# 2. Nếu blocked_categories được chỉ định rõ, chuẩn hóa chữ thường và trả về tập hợp các nhóm không rỗng.
# 3. Ngược lại, lấy age_preset (mặc định "6-11") và tra cứu tập nhóm bị chặn trong DEFAULT_PRESET_BLOCKED.
def get_blocked_categories_for_policy(domain_rules: dict | None) -> set[str]:
    """Lấy tập hợp các nhóm nội dung bị chặn từ chính sách ``domain_rules`` hoặc preset tuổi.

    Ví dụ Input: domain_rules={"age_preset": "6-11"}
    Ví dụ Output: {"social_media", "gaming", "inappropriate"}
    """
    rules = domain_rules or {}
    explicit = rules.get("blocked_categories")
    if explicit is not None:
        return {str(c).strip().lower() for c in explicit if str(c).strip()}
    preset = str(rules.get("age_preset", "6-11")).strip()
    return set(DEFAULT_PRESET_BLOCKED.get(preset, DEFAULT_PRESET_BLOCKED["6-11"]))
