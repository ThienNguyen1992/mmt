"""Kiểm tra tính hợp lệ của ``data/domain_categories.csv`` (>= 200 domain, đủ 6 nhóm)."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

# Số lượng tên miền tối thiểu bắt buộc phải có cho từng nhóm phân loại nội dung.
MINIMUM_PER_CATEGORY = {
    "education": 45,
    "entertainment": 35,
    "social_media": 30,
    "gaming": 35,
    "inappropriate": 35,
    "uncategorized": 25,
}
# Danh sách từ khóa nhạy cảm tuyệt đối không được phép xuất hiện trong tệp dữ liệu mẫu.
FORBIDDEN_FRAGMENTS = ("porn", "xxx", "sex", "hentai", "xnxx", "xvideos")


def validate_csv(csv_path: Path | None = None) -> dict:
    """Đọc và kiểm tra định dạng, trùng lặp, từ khóa cấm và số lượng từng nhóm trong CSV.

    Ví dụ Input:
        csv_path=Path("data/domain_categories.csv")
    Ví dụ Output:
        {"total": 210, "counts": {"education": 46, "entertainment": 36, ...}}
    """
    path = csv_path or (Path(__file__).resolve().parents[1] / "data" / "domain_categories.csv")
    if not path.is_file():
        raise FileNotFoundError(f"Không tìm thấy {path}")

    seen: set[str] = set()
    counts: Counter[str] = Counter()

    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=2):
            domain = (row.get("domain") or "").strip().lower().rstrip(".")
            category = (row.get("category") or "").strip().lower()
            if not domain or "." not in domain:
                raise ValueError(f"Dòng {idx}: domain không hợp lệ {domain!r}")
            if any(bad in domain for bad in FORBIDDEN_FRAGMENTS):
                raise ValueError(f"Dòng {idx}: domain chứa từ khóa nhạy cảm bị cấm: {domain!r}")
            if domain in seen:
                raise ValueError(f"Dòng {idx}: domain trùng lặp {domain!r}")
            if category not in MINIMUM_PER_CATEGORY:
                raise ValueError(f"Dòng {idx}: category không hợp lệ {category!r}")
            seen.add(domain)
            counts[category] += 1

    total = sum(counts.values())
    if total < 200:
        raise ValueError(f"Tổng số domain {total} < 200")
    for cat, min_req in MINIMUM_PER_CATEGORY.items():
        if counts[cat] < min_req:
            raise ValueError(f"Nhóm '{cat}' chỉ có {counts[cat]} < {min_req}")

    return {"total": total, "counts": dict(counts)}


if __name__ == "__main__":
    summary = validate_csv()
    print(f"OK: {summary['total']} domains validated -> {summary['counts']}")
