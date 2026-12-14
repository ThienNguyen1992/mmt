"""Danh sách miễn chặn vĩnh viễn (an toàn khẩn cấp).

Các tên miền và tiến trình trong tệp này KHÔNG BAO GIỜ bị chặn, kể cả khi:
- phụ huynh thêm chúng vào danh sách chặn,
- thiết bị đang khóa theo giờ hoặc hết hạn mức,
- chế độ Fail-Closed đang bật.

Mục đích: trẻ luôn liên lạc được với tổng đài bảo vệ trẻ em 111, cổng thông tin
trường học và dịch vụ cứu hộ khẩn cấp; Windows luôn gọi được điện thoại khẩn cấp
và mở màn hình đăng nhập.
"""

from __future__ import annotations

# Hậu tố hợp lệ: khớp chính xác hoặc bất kỳ tên miền con nào.
ALWAYS_ALLOWED_DOMAINS: tuple[str, ...] = (
    # Tổng đài quốc gia bảo vệ trẻ em 111
    "tongdai111.vn",
    "tongdai111.gov.vn",
    "111.vn",
    # Cổng thông tin chính phủ, bộ, dịch vụ công
    "chinhphu.vn",
    "gov.vn",
    "moet.gov.vn",
    "molisa.gov.vn",
    "moh.gov.vn",
    "dichvucong.gov.vn",
    # Cổng thông tin trường học và nền tảng học tập phổ biến
    "edu.vn",
    "edu",
    "vnedu.vn",
    "hocmai.vn",
    "olm.vn",
    "violympic.vn",
    "ioe.vn",
    "azota.vn",
    "shub.edu.vn",
    "khanacademy.org",
    "classroom.google.com",
    "classdojo.com",
    "schoology.com",
    # Cứu hộ khẩn cấp và trợ giúp trẻ em
    "redcross.org",
    "redcross.org.vn",
    "childhelplineinternational.org",
    "unicef.org",
    "who.int",
)

# Tên tiến trình (chữ thường): gọi điện khẩn cấp, màn hình khóa/đăng nhập và trợ năng.
ALWAYS_ALLOWED_APPS: frozenset[str] = frozenset(
    {
        # Gọi điện qua Phone Link của Windows
        "phoneexperiencehost.exe",
        "yourphone.exe",
        "phone.exe",
        "microsoft.phone.exe",
        # Màn hình khóa, đăng nhập và hộp thoại đồng ý của Windows
        "logonui.exe",
        "lockapp.exe",
        "consent.exe",
        "credentialuibroker.exe",
        # Trợ năng: bàn phím ảo, trình đọc màn hình, kính lúp, menu trợ năng
        "utilman.exe",
        "sethc.exe",
        "osk.exe",
        "narrator.exe",
        "magnify.exe",
    }
)


def is_always_allowed_domain(domain: str) -> bool:
    """Kiểm tra tên miền thuộc danh sách miễn chặn vĩnh viễn (khớp cả tên miền con).

    Ví dụ Input: domain="portal.hcmus.edu.vn"
    Ví dụ Output: True
    """
    cleaned = (domain or "").strip().lower().rstrip(".")
    if not cleaned:
        return False
    return any(
        cleaned == allowed or cleaned.endswith(f".{allowed}")
        for allowed in ALWAYS_ALLOWED_DOMAINS
    )


def is_always_allowed_app(process_name: str) -> bool:
    """Kiểm tra tiến trình thuộc danh sách miễn chặn vĩnh viễn.

    Ví dụ Input: process_name="PhoneExperienceHost.exe"
    Ví dụ Output: True
    """
    return (process_name or "").strip().lower() in ALWAYS_ALLOWED_APPS
