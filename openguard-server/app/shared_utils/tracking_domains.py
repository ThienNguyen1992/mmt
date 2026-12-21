"""Tên miền quảng cáo/theo dõi và hạ tầng (CDN, chứng chỉ, cập nhật hệ điều hành).

Đây không phải những trang trẻ chủ động mở.

Khi trẻ mở một trang (ví dụ ``vnexpress.net``), trình duyệt tự tra cứu thêm hàng chục tên miền
bên thứ ba: mạng quảng cáo (``deepintent.com``, ``smaato.net``, ``rtb.mx``...), công cụ đo lường
và CDN. DNS không phân biệt được truy vấn do trẻ gõ hay do trang tự gọi, nên:

- ``AD_TRACKER_DOMAINS``: Agent chặn im lặng (NXDOMAIN, không popup, không ghi sự kiện).
- ``INFRA_DOMAINS``: Agent vẫn phân giải bình thường nhưng không ghi sự kiện.
- Server ẩn cả hai nhóm khỏi báo cáo (kể cả dữ liệu ghi trước khi có bộ lọc này).

So khớp theo hậu tố: ``ads.deepintent.com`` khớp ``deepintent.com``.
Module dùng chung giữa Agent và Server (giữ hai bản sao giống hệt nhau).
"""

from __future__ import annotations

# Mạng quảng cáo, đấu giá quảng cáo (RTB/header bidding) và công cụ theo dõi người dùng.
AD_TRACKER_DOMAINS: frozenset[str] = frozenset(
    {
        # Google Ads / Analytics
        "doubleclick.net",
        "googlesyndication.com",
        "googleadservices.com",
        "googletagservices.com",
        "googletagmanager.com",
        "google-analytics.com",
        "adservice.google.com",
        "adtrafficquality.google",
        # Sàn quảng cáo / RTB quốc tế
        "deepintent.com",
        "smaato.net",
        "rtb.mx",
        "adnxs.com",
        "adsrvr.org",
        "criteo.com",
        "criteo.net",
        "pubmatic.com",
        "rubiconproject.com",
        "openx.net",
        "casalemedia.com",
        "indexww.com",
        "3lift.com",
        "sharethrough.com",
        "smartadserver.com",
        "adform.net",
        "amazon-adsystem.com",
        "media.net",
        "yieldmo.com",
        "teads.tv",
        "sonobi.com",
        "lijit.com",
        "sovrn.com",
        "bidswitch.net",
        "contextweb.com",
        "spotxchange.com",
        "onetag-sys.com",
        "gumgum.com",
        "33across.com",
        "taboola.com",
        "outbrain.com",
        "mgid.com",
        "advertising.com",
        "adsafeprotected.com",
        "moatads.com",
        "doubleverify.com",
        "scorecardresearch.com",
        "quantserve.com",
        "hotjar.com",
        "cloudflareinsights.com",
        # Mạng quảng cáo Việt Nam
        "eclick.vn",
        "admicro.vn",
        "adtima.vn",
    }
)

# Hạ tầng tải trang: CDN, font/thư viện tĩnh, chứng chỉ (OCSP) và kiểm tra/cập nhật hệ điều hành.
INFRA_DOMAINS: frozenset[str] = frozenset(
    {
        "gstatic.com",
        "googleapis.com",
        "ggpht.com",
        "gvt1.com",
        "gvt2.com",
        "jsdelivr.net",
        "unpkg.com",
        "cloudfront.net",
        "akamaihd.net",
        "akamaized.net",
        "akamai.net",
        "edgekey.net",
        "edgesuite.net",
        "fastly.net",
        "fastly-edge.com",
        "azureedge.net",
        "vnecdn.net",
        "msftconnecttest.com",
        "msftncsi.com",
        "windowsupdate.com",
        "digicert.com",
        "lencr.org",
        "pki.goog",
        "sectigo.com",
        "globalsign.com",
        "msftauth.net",
        "msauth.net",
        # Nền của Windows / Edge / Office (không phải trang trẻ mở)
        "msedge.net",
        "footprintdns.com",
        "onenote.net",
        "office.net",
        "windows.com",
        "trafficmanager.net",
        "azurefd.net",
        "s-microsoft.com",
        # Chỉ chặn ghi đúng tên miền con chạy ngầm, trang chính vẫn được ghi khi trẻ vào thật
        "events.data.microsoft.com",
        "edge.microsoft.com",
        "smartscreen.microsoft.com",
        "smartscreen-prod.microsoft.com",
        "config.edge.skype.com",
        "ntp.msn.com",
        "assets.msn.com",
        "api.msn.com",
        "c.msn.com",
        "edgeservices.bing.com",
        "clients1.google.com",
        "clients2.google.com",
        "clients3.google.com",
        "clients4.google.com",
        "clients5.google.com",
        "clients6.google.com",
        "safebrowsing.google.com",
    }
)


def _normalize(domain: object) -> str:
    """Chuẩn hóa tên miền về chữ thường, bỏ khoảng trắng và dấu chấm cuối.

    Ví dụ Input: " Ads.DeepIntent.com. "
    Ví dụ Output: "ads.deepintent.com"
    """
    return str(domain or "").strip().lower().rstrip(".")


def _matches_any(domain: object, suffixes: frozenset[str]) -> bool:
    """Kiểm tra tên miền trùng hoặc là tên miền con của một mục trong danh sách.

    Ví dụ Input: domain="sdk.smaato.net", suffixes={"smaato.net"}
    Ví dụ Output: True
    """
    name = _normalize(domain)
    if not name:
        return False
    parts = name.split(".")
    return any(".".join(parts[i:]) in suffixes for i in range(len(parts)))


def is_ad_tracker_domain(domain: object) -> bool:
    """Cho biết tên miền thuộc mạng quảng cáo/theo dõi (Agent chặn im lặng).

    Ví dụ Input: "bid.rtb.mx"
    Ví dụ Output: True
    """
    return _matches_any(domain, AD_TRACKER_DOMAINS)


def is_infra_domain(domain: object) -> bool:
    """Cho biết tên miền là hạ tầng tải trang (CDN, chứng chỉ, cập nhật hệ điều hành).

    Ví dụ Input: "s1.vnecdn.net"
    Ví dụ Output: True
    """
    return _matches_any(domain, INFRA_DOMAINS)


def is_hidden_from_reports(domain: object) -> bool:
    """Cho biết tên miền không phải trang trẻ chủ động mở nên không đưa vào báo cáo.

    Ví dụ Input: "deepintent.com" -> True; "vnexpress.net" -> False
    """
    return is_ad_tracker_domain(domain) or is_infra_domain(domain)
