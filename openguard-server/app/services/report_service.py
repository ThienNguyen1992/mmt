"""Dịch vụ tổng hợp báo cáo hoạt động của trẻ từ các bản ghi Event (E6/E7)."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.helpers import as_utc
from app.models.app_name import AppDisplayName
from app.models.device import Device
from app.models.event import Event, EventType
from app.shared_utils.app_names import resolve_app_display_name
from app.shared_utils.tracking_domains import is_hidden_from_reports

# Loại sự kiện tên miền: bỏ quảng cáo/CDN do trang tự gọi, chỉ giữ trang trẻ chủ động mở
_DOMAIN_EVENT_TYPES = (EventType.domain_query, EventType.blocked_domain)


# Dung sai lệch đồng hồ giữa máy trẻ và Server khi so với mốc cài đặt
_INSTALL_CLOCK_SKEW = timedelta(minutes=2)


# Lấy mốc "cài xong" của từng máy của trẻ:
# 1. Đọc enrolled_at của các thiết bị (máy cũ chưa có mốc thì không lọc).
# 2. Trừ dung sai lệch đồng hồ để không mất sự kiện đầu tiên sau khi cài.
def _install_cutoffs(db: Session, child_id: str) -> dict[str, datetime]:
    """Trả về ``{device_id: mốc bắt đầu đếm}`` theo lần ghép đôi gần nhất của từng máy.

    Ví dụ Output: {"dev-1": datetime(2026, 12, 20, 15, 58, tzinfo=timezone.utc)}
    """
    rows = db.query(Device.id, Device.enrolled_at).filter(Device.child_id == child_id).all()
    return {dev_id: as_utc(ts) - _INSTALL_CLOCK_SKEW for dev_id, ts in rows if ts is not None}


# Chỉ giữ sự kiện đếm được trong báo cáo:
# 1. Bỏ sự kiện xảy ra trước lần cài gần nhất của máy đó (cài lại cùng máy dùng chung device_id).
# 2. Bỏ sự kiện tên miền quảng cáo/theo dõi/CDN (kể cả dữ liệu ghi trước khi Agent có bộ lọc).
def _visible_events(db: Session, child_id: str, events: list[Event]) -> list[Event]:
    """Lọc sự kiện trước lúc cài và tên miền không phải trang trẻ chủ động mở.

    Ví dụ Input: [Event(type=domain_query, subject="vnexpress.net"),
                  Event(type=domain_query, subject="deepintent.com")]
    Ví dụ Output: [Event(type=domain_query, subject="vnexpress.net")]
    """
    cutoffs = _install_cutoffs(db, child_id) if events else {}
    visible: list[Event] = []
    for ev in events:
        cutoff = cutoffs.get(ev.device_id)
        if cutoff is not None and as_utc(ev.ts) < cutoff:
            continue
        if ev.type in _DOMAIN_EVENT_TYPES and is_hidden_from_reports(ev.subject):
            continue
        visible.append(ev)
    return visible


# Nạp ánh xạ tên tiến trình sang tên hiển thị ứng dụng cho một trẻ:
# 1. Truy vấn AppDisplayName theo child_id, sắp xếp updated_at tăng dần để bản cập nhật sau cùng ghi đè.
# 2. Trả về dict {process_name: display_name}.
def load_app_names(db: Session, child_id: str) -> dict[str, str]:
    """Nạp danh bạ tên ứng dụng do các thiết bị của trẻ báo lên (bản mới nhất thắng).

    Ví dụ Input: child_id="child-1"
    Ví dụ Output: {"r5apex.exe": "Apex Legends"}
    """
    rows = (
        db.query(AppDisplayName)
        .filter(AppDisplayName.child_id == child_id)
        .order_by(AppDisplayName.updated_at.asc())
        .all()
    )
    return {row.process_name: row.display_name for row in rows}


# Lấy ngày hiện tại theo múi giờ UTC:
# 1. Trả về phần date của datetime.now(timezone.utc).
def _utc_today() -> date:
    """Trả về ngày hiện tại theo múi giờ UTC.

    Ví dụ Output:
        date(2026, 5, 1)
    """
    return datetime.now(timezone.utc).date()


# Tạo đối tượng timezone cố định từ số phút lệch UTC:
# 1. Giới hạn tz_offset_min trong khoảng [-720, 840] và trả về timezone tương ứng.
def _tz(tz_offset_min: int) -> timezone:
    """Múi giờ cố định theo số phút lệch UTC (vd 420 = UTC+7).

    Ví dụ Input: tz_offset_min=420
    Ví dụ Output: timezone(timedelta(hours=7))
    """
    return timezone(timedelta(minutes=max(-720, min(840, int(tz_offset_min)))))


# Lấy ngày hiện tại theo múi giờ người xem:
# 1. Quy đổi thời điểm hiện tại sang _tz(tz_offset_min) và trả về phần date.
def _local_today(tz_offset_min: int = 0) -> date:
    """Ngày hôm nay theo múi giờ của người xem.

    Ví dụ Input: tz_offset_min=420
    Ví dụ Output: date(2026, 12, 14)
    """
    return datetime.now(_tz(tz_offset_min)).date()


# Truy vấn danh sách Event của trẻ trong khoảng ngày [start_date, end_date] theo múi giờ địa phương:
# 1. Tạo mốc đầu start_date và cuối end_date (cộng 1 ngày) theo _tz(tz_offset_min) rồi đổi sang UTC.
# 2. Lọc Event theo child_id, tập event_type và khoảng thời gian [start_utc, end_utc) rồi trả về toàn bộ.
def _fetch_child_events(
    db: Session,
    child_id: str,
    event_type: EventType | tuple[EventType, ...],
    start_date: date,
    end_date: date,
    tz_offset_min: int = 0,
) -> list[Event]:
    """Truy vấn các Event của một trẻ theo loại trong khoảng ngày [start, end] theo múi giờ.

    Ví dụ Input:
        child_id="child-1", event_type=EventType.app_stop,
        start_date=date(2026, 5, 1), end_date=date(2026, 5, 1), tz_offset_min=0
    Ví dụ Output:
        [Event(type=EventType.app_stop, subject="word.exe", duration_sec=1800)]
    """
    tz = _tz(tz_offset_min)
    start_dt = datetime(start_date.year, start_date.month, start_date.day, tzinfo=tz)
    end_dt = datetime(end_date.year, end_date.month, end_date.day, tzinfo=tz) + timedelta(days=1)
    types = event_type if isinstance(event_type, tuple) else (event_type,)
    events = (
        db.query(Event)
        .filter(
            Event.child_id == child_id,
            Event.type.in_(types),
            Event.ts >= start_dt.astimezone(timezone.utc),
            Event.ts < end_dt.astimezone(timezone.utc),
        )
        .all()
    )
    return _visible_events(db, child_id, events)


def _aggregate_daily_app_usage(
    events: list[Event],
    names: dict[str, str],
) -> list[dict]:
    """Tổng hợp thời lượng từng ứng dụng từ danh sách Event app_stop đã truy vấn."""
    totals: Counter[str] = Counter()
    for ev in events:
        if ev.type == EventType.app_stop and ev.subject:
            totals[ev.subject] += max(0, int(ev.duration_sec or 0))
    return [
        {
            "app": app_name,
            "display_name": resolve_app_display_name(app_name, overrides=names),
            "duration_sec": sec,
            "minutes": round(sec / 60.0, 1),
        }
        for app_name, sec in totals.most_common()
    ]


def _aggregate_daily_hourly(
    events: list[Event],
    day: date,
    tz_offset_min: int,
) -> list[dict]:
    """Phân bố thời lượng sử dụng từ Event app_stop thành 24 khung giờ địa phương."""
    tz = _tz(tz_offset_min)
    day_start = datetime(day.year, day.month, day.day, tzinfo=tz)
    day_end = day_start + timedelta(days=1)
    buckets: list[float] = [0.0] * 24
    for ev in events:
        if ev.type != EventType.app_stop:
            continue
        end = as_utc(ev.ts).astimezone(tz)
        start = end - timedelta(seconds=max(0, int(ev.duration_sec or 0)))
        cursor = max(start, day_start)
        stop = min(end, day_end)
        while cursor < stop:
            next_hour = cursor.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            seg_end = min(next_hour, stop)
            buckets[cursor.hour] += (seg_end - cursor).total_seconds()
            cursor = seg_end
    return [
        {"hour": h, "duration_sec": int(round(sec)), "minutes": round(sec / 60.0, 1)}
        for h, sec in enumerate(buckets)
    ]


def get_daily_report(
    db: Session,
    child_id: str,
    target_date: date | None = None,
    tz_offset_min: int = 0,
) -> dict:
    """Tổng hợp báo cáo ngày (tóm tắt, theo ứng dụng, 24 giờ) chỉ với 1 truy vấn Event."""
    day = target_date or _local_today(tz_offset_min)
    names = load_app_names(db, child_id)
    events = _fetch_child_events(
        db,
        child_id,
        (EventType.app_stop, EventType.blocked_app, EventType.blocked_domain),
        day,
        day,
        tz_offset_min,
    )
    total_sec = 0
    blocked_count = 0
    for ev in events:
        if ev.type == EventType.app_stop:
            total_sec += max(0, int(ev.duration_sec or 0))
        elif ev.type in (EventType.blocked_app, EventType.blocked_domain):
            blocked_count += 1
    return {
        "date": day.isoformat(),
        "total_minutes": round(total_sec / 60.0, 1),
        "total_seconds": total_sec,  # chính xác đến giây để trang của trẻ hiện giống Tray
        "blocked_count": blocked_count,
        "apps": _aggregate_daily_app_usage(events, names),
        "hourly": _aggregate_daily_hourly(events, day, tz_offset_min),
    }


def get_transparency_report(db: Session, child_id: str, num_days: int = 7) -> dict:
    """Tổng hợp toàn bộ dữ liệu xuất minh bạch trong 7 ngày chỉ với 1 truy vấn Event."""
    names = load_app_names(db, child_id)
    last_day = _utc_today()
    first_day = last_day - timedelta(days=max(1, num_days) - 1)
    events = _fetch_child_events(
        db,
        child_id,
        (
            EventType.app_stop,
            EventType.domain_query,
            EventType.blocked_app,
            EventType.blocked_domain,
        ),
        first_day,
        last_day,
    )
    today_app_totals: Counter[str] = Counter()
    all_app_totals: Counter[str] = Counter()
    by_day: defaultdict[date, int] = defaultdict(int)
    domain_counts: Counter[str] = Counter()
    blocked_domains: Counter[str] = Counter()
    blocked_apps: Counter[str] = Counter()

    for ev in events:
        ev_day = as_utc(ev.ts).date()
        if ev.type == EventType.app_stop:
            dur = max(0, int(ev.duration_sec or 0))
            by_day[ev_day] += dur
            if ev.subject:
                all_app_totals[ev.subject] += dur
                if ev_day == last_day:
                    today_app_totals[ev.subject] += dur
        elif ev.type == EventType.domain_query and ev.subject:
            domain_counts[ev.subject] += 1
        elif ev.type == EventType.blocked_domain and ev.subject:
            blocked_domains[ev.subject] += 1
        elif ev.type == EventType.blocked_app and ev.subject:
            blocked_apps[ev.subject] += 1

    trend: list[dict] = []
    cur = first_day
    while cur <= last_day:
        sec = by_day[cur]
        trend.append({"date": cur.isoformat(), "duration_sec": sec, "minutes": round(sec / 60.0, 1)})
        cur += timedelta(days=1)

    return {
        "daily_apps": [
            {
                "app": app_name,
                "display_name": resolve_app_display_name(app_name, overrides=names),
                "duration_sec": sec,
                "minutes": round(sec / 60.0, 1),
            }
            for app_name, sec in today_app_totals.most_common()
        ],
        "weekly_trend": trend,
        "top_apps": [
            {
                "app": name,
                "display_name": resolve_app_display_name(name, overrides=names),
                "duration_sec": sec,
                "minutes": round(sec / 60.0, 1),
            }
            for name, sec in all_app_totals.most_common(10)
        ],
        "top_domains": [{"domain": dom, "count": cnt} for dom, cnt in domain_counts.most_common(10)],
        "blocked": {
            "domains": [
                {"subject": subj, "count": cnt} for subj, cnt in blocked_domains.most_common(20)
            ],
            "apps": [
                {
                    "subject": subj,
                    "display_name": resolve_app_display_name(subj, overrides=names),
                    "count": cnt,
                }
                for subj, cnt in blocked_apps.most_common(20)
            ],
        },
    }


# Tính tổng thời lượng sử dụng từng ứng dụng của trẻ trong một ngày:
# 1. Nạp tên hiển thị ứng dụng, xác định ngày cần xem và lấy các Event app_stop trong ngày.
# 2. Cộng dồn duration_sec theo từng subject vào Counter và trả về danh sách sắp giảm dần kèm display_name và số phút.
def get_daily_app_usage(
    db: Session, child_id: str, target_date: date | None = None, tz_offset_min: int = 0
) -> list[dict]:
    """Tính tổng thời gian sử dụng từng ứng dụng của trẻ trong một ngày chỉ định.

    Ví dụ Input:
        db=Session(), child_id="child-1", target_date=date(2026, 5, 1)
    Ví dụ Output:
        [{"app": "word.exe", "duration_sec": 1800, "minutes": 30.0}]
    """
    names = load_app_names(db, child_id)
    day = target_date or _local_today(tz_offset_min)
    events = _fetch_child_events(db, child_id, EventType.app_stop, day, day, tz_offset_min)
    return _aggregate_daily_app_usage(events, names)


# Tổng hợp số liệu tóm tắt trong ngày của trẻ:
# 1. Xác định ngày cần xem, truy vấn các Event app_stop và các Event bị chặn (blocked_app, blocked_domain).
# 2. Tính tổng số phút sử dụng, đếm số lượt bị chặn và trả về dict tóm tắt.
def get_daily_summary(
    db: Session, child_id: str, target_date: date | None = None, tz_offset_min: int = 0
) -> dict:
    """Số liệu tóm tắt một ngày: ngày, tổng phút sử dụng, số lần bị chặn (app + web).

    Ví dụ Input:
        db=Session(), child_id="child-1", target_date=date(2026, 5, 1)
    Ví dụ Output:
        {"date": "2026-05-01", "total_minutes": 42.5, "blocked_count": 3}
    """
    day = target_date or _local_today(tz_offset_min)
    events = _fetch_child_events(
        db,
        child_id,
        (EventType.app_stop, EventType.blocked_app, EventType.blocked_domain),
        day,
        day,
        tz_offset_min,
    )
    total_sec = 0
    blocked_count = 0
    for ev in events:
        if ev.type == EventType.app_stop:
            total_sec += max(0, int(ev.duration_sec or 0))
        else:
            blocked_count += 1
    return {
        "date": day.isoformat(),
        "total_minutes": round(total_sec / 60.0, 1),
        "total_seconds": total_sec,
        "blocked_count": blocked_count,
    }


# Phân bố thời lượng sử dụng thiết bị theo 24 giờ địa phương trong ngày:
# 1. Xác định ranh giới ngày [day_start, day_end) theo múi giờ và lấy các Event app_stop trong ngày.
# 2. Với mỗi phiên app, tính khoảng [start, end] giao với ngày hiện tại rồi chia nhỏ qua từng ranh giới giờ để cộng giây vào 24 bucket.
# 3. Trả về danh sách 24 khung giờ gồm hour, duration_sec và minutes.
def get_daily_hourly_usage(
    db: Session, child_id: str, target_date: date | None = None, tz_offset_min: int = 0
) -> list[dict]:
    """Phân bố thời lượng sử dụng thiết bị của trẻ theo 24 khung giờ (giờ địa phương) trong ngày.

    Thời lượng của mỗi phiên app được trải ngược từ lúc kết thúc về lúc bắt đầu, nên một phiên
    08:50–09:20 được chia 10 phút cho 8 giờ và 20 phút cho 9 giờ.

    Ví dụ Input:
        db=Session(), child_id="child-1", target_date=date(2026, 5, 1)
    Ví dụ Output:
        [{"hour": 0, "duration_sec": 0, "minutes": 0.0}, ..., {"hour": 23, ...}]
    """
    day = target_date or _local_today(tz_offset_min)
    events = _fetch_child_events(db, child_id, EventType.app_stop, day, day, tz_offset_min)
    return _aggregate_daily_hourly(events, day, tz_offset_min)


# Tổng hợp xu hướng sử dụng thiết bị theo từng ngày trong num_days gần nhất:
# 1. Xác định khoảng [first_day, last_day] theo múi giờ và truy vấn Event app_stop trong khoảng này.
# 2. Gom tổng duration_sec theo ngày địa phương của từng event, điền đủ mọi ngày trong khoảng (kể cả 0) và trả về danh sách trend.
def get_weekly_trend(
    db: Session,
    child_id: str,
    num_days: int = 7,
    end_date: date | None = None,
    tz_offset_min: int = 0,
) -> list[dict]:
    """Tổng hợp thời lượng sử dụng thiết bị mỗi ngày (giờ địa phương) trong num_days gần nhất.

    Ví dụ Input:
        db=Session(), child_id="child-1", num_days=7, end_date=date(2026, 5, 7)
    Ví dụ Output:
        [{"date": "2026-05-01", "duration_sec": 1800, "minutes": 30.0}, ...]
    """
    tz = _tz(tz_offset_min)
    last_day = end_date or _local_today(tz_offset_min)
    first_day = last_day - timedelta(days=max(1, num_days) - 1)
    events = _fetch_child_events(
        db, child_id, EventType.app_stop, first_day, last_day, tz_offset_min
    )

    by_day: defaultdict[date, int] = defaultdict(int)
    for ev in events:
        by_day[as_utc(ev.ts).astimezone(tz).date()] += max(0, int(ev.duration_sec or 0))

    trend: list[dict] = []
    cur = first_day
    while cur <= last_day:
        sec = by_day[cur]
        trend.append(
            {"date": cur.isoformat(), "duration_sec": sec, "minutes": round(sec / 60.0, 1)}
        )
        cur += timedelta(days=1)
    return trend


# Lấy top ứng dụng được sử dụng nhiều nhất trong num_days gần đây:
# 1. Nạp tên hiển thị ứng dụng, xác định khoảng ngày UTC và lấy các Event app_stop.
# 2. Cộng dồn duration_sec theo subject, lấy top limit qua Counter.most_common và trả về kèm display_name và minutes.
def get_top_apps(
    db: Session,
    child_id: str,
    num_days: int = 7,
    limit: int = 10,
    end_date: date | None = None,
) -> list[dict]:
    """Trả về top ứng dụng được trẻ dùng lâu nhất trong khoảng num_days gần đây.

    Ví dụ Input:
        db=Session(), child_id="child-1", num_days=7, limit=5
    Ví dụ Output:
        [{"app": "word.exe", "duration_sec": 5400, "minutes": 90.0}]
    """
    names = load_app_names(db, child_id)
    last_day = end_date or _utc_today()
    first_day = last_day - timedelta(days=max(1, num_days) - 1)
    events = _fetch_child_events(db, child_id, EventType.app_stop, first_day, last_day)
    totals: Counter[str] = Counter()
    for ev in events:
        if ev.subject:
            totals[ev.subject] += max(0, int(ev.duration_sec or 0))
    return [
        {
            "app": name,
            "display_name": resolve_app_display_name(name, overrides=names),
            "duration_sec": sec,
            "minutes": round(sec / 60.0, 1),
        }
        for name, sec in totals.most_common(limit)
    ]


# Lấy top tên miền được truy cập nhiều nhất trong num_days gần đây:
# 1. Xác định khoảng ngày UTC và truy vấn các Event domain_query trong khoảng đó.
# 2. Đếm số lượt theo subject bằng Counter và trả về top limit tên miền.
def get_top_domains(
    db: Session,
    child_id: str,
    num_days: int = 7,
    limit: int = 10,
    end_date: date | None = None,
) -> list[dict]:
    """Trả về top tên miền được trẻ truy cập nhiều lượt nhất trong num_days ngày.

    Ví dụ Input:
        db=Session(), child_id="child-1", num_days=7, limit=5
    Ví dụ Output:
        [{"domain": "hocmai.vn", "count": 14}]
    """
    last_day = end_date or _utc_today()
    first_day = last_day - timedelta(days=max(1, num_days) - 1)
    events = _fetch_child_events(db, child_id, EventType.domain_query, first_day, last_day)
    counts: Counter[str] = Counter(ev.subject for ev in events if ev.subject)
    return [{"domain": dom, "count": cnt} for dom, cnt in counts.most_common(limit)]


# Hàm dùng chung tổng hợp các đối tượng (domain hoặc app) bị chặn nhiều nhất:
# 1. Nạp tên hiển thị ứng dụng, xác định khoảng ngày UTC và truy vấn Event theo event_type.
# 2. Đếm số lượt theo subject bằng Counter; nếu là blocked_app thì gắn thêm display_name rồi trả về top limit.
def _get_blocked_summary(
    db: Session,
    child_id: str,
    event_type: EventType,
    num_days: int = 7,
    limit: int = 20,
    end_date: date | None = None,
) -> list[dict]:
    """Hàm dùng chung đếm số lần bị chặn theo đối tượng (domain hoặc app).

    Ví dụ Input:
        child_id="child-1", event_type=EventType.blocked_domain, num_days=7, limit=10
    Ví dụ Output:
        [{"subject": "example-blocked.test", "count": 3}]
    """
    names = load_app_names(db, child_id)
    last_day = end_date or _utc_today()
    first_day = last_day - timedelta(days=max(1, num_days) - 1)
    events = _fetch_child_events(db, child_id, event_type, first_day, last_day)
    counts: Counter[str] = Counter(ev.subject for ev in events if ev.subject)
    if event_type == EventType.blocked_app:
        return [
            {
                "subject": subj,
                "display_name": resolve_app_display_name(subj, overrides=names),
                "count": cnt,
            }
            for subj, cnt in counts.most_common(limit)
        ]
    return [{"subject": subj, "count": cnt} for subj, cnt in counts.most_common(limit)]


# Lấy thống kê các tên miền bị chặn nhiều nhất của trẻ:
# 1. Gọi _get_blocked_summary với EventType.blocked_domain theo các tham số truyền vào.
def get_blocked_domains_summary(
    db: Session,
    child_id: str,
    num_days: int = 7,
    limit: int = 20,
    end_date: date | None = None,
) -> list[dict]:
    """Tổng hợp danh sách các tên miền bị chặn nhiều nhất của trẻ.

    Ví dụ Input:
        db=Session(), child_id="child-1", num_days=7, limit=10
    Ví dụ Output:
        [{"subject": "example-blocked.test", "count": 3}]
    """
    return _get_blocked_summary(db, child_id, EventType.blocked_domain, num_days, limit, end_date)


# Lấy thống kê các ứng dụng bị chặn nhiều nhất của trẻ:
# 1. Gọi _get_blocked_summary với EventType.blocked_app theo các tham số truyền vào.
def get_blocked_apps_summary(
    db: Session,
    child_id: str,
    num_days: int = 7,
    limit: int = 20,
    end_date: date | None = None,
) -> list[dict]:
    """Tổng hợp danh sách các ứng dụng bị chặn nhiều nhất của trẻ.

    Ví dụ Input:
        db=Session(), child_id="child-1", num_days=7, limit=10
    Ví dụ Output:
        [{"subject": "steam.exe", "count": 5}]
    """
    return _get_blocked_summary(db, child_id, EventType.blocked_app, num_days, limit, end_date)


# Tổng hợp ma trận hoạt động theo từng khung giờ (mặc định 15 phút) trong num_days gần nhất:
# 1. Nạp tên hiển thị, tính số ô mỗi ngày (slots_per_day), danh sách ngày theo múi giờ và truy vấn các Event liên quan.
# 2. Khởi tạo các lưới sec_grid, used_grid, blocked_grid, apps_grid; đánh dấu sự kiện điểm hoặc chia khoảng thời lượng app_stop vào từng ô tương ứng.
# 3. Chuẩn hóa dữ liệu từng ngày (giới hạn giây mỗi ô, đổi sang phút, lấy tối đa 4 tên app) và trả về dict kết quả.
def get_activity_slots(
    db: Session,
    child_id: str,
    num_days: int = 4,
    slot_minutes: int = 15,
    tz_offset_min: int = 420,
    end_date: date | None = None,
) -> dict:
    """Tổng hợp hoạt động của trẻ theo từng ô 15 phút (4 ô/giờ = 96 ô/ngày) trong ``num_days`` ngày.

    Ví dụ Input:
        db=Session(), child_id="child-1", num_days=4, slot_minutes=15
    Ví dụ Output:
        {"slot_minutes": 15, "slots_per_day": 96, "days": [{"date": "2026-12-13", ...}]}
    """
    names = load_app_names(db, child_id)
    slot_min = max(5, min(60, int(slot_minutes)))
    slots_per_day = (24 * 60) // slot_min
    tz = timezone(timedelta(minutes=int(tz_offset_min)))
    last_day = end_date or datetime.now(tz).date()
    days_list = [last_day - timedelta(days=i) for i in range(max(1, num_days))]

    start_local = datetime(days_list[-1].year, days_list[-1].month, days_list[-1].day, tzinfo=tz)
    end_local = datetime(last_day.year, last_day.month, last_day.day, tzinfo=tz) + timedelta(days=1)
    start_utc = start_local.astimezone(timezone.utc) - timedelta(hours=12)
    end_utc = end_local.astimezone(timezone.utc)

    target_types = (
        EventType.app_stop,
        EventType.app_start,
        EventType.domain_query,
        EventType.blocked_app,
        EventType.blocked_domain,
    )
    events = _visible_events(
        db,
        child_id,
        db.query(Event)
        .filter(
            Event.child_id == child_id,
            Event.type.in_(target_types),
            Event.ts >= start_utc,
            Event.ts < end_utc,
        )
        .all()
    )

    day_index_map = {d: idx for idx, d in enumerate(days_list)}
    sec_grid: list[list[float]] = [[0.0] * slots_per_day for _ in days_list]
    used_grid: list[list[bool]] = [[False] * slots_per_day for _ in days_list]
    blocked_grid: list[list[int]] = [[0] * slots_per_day for _ in days_list]
    apps_grid: list[list[set[str]]] = [[set() for _ in range(slots_per_day)] for _ in days_list]

    # Đánh dấu một sự kiện tức thời (chặn hoặc mở app/truy vấn) vào đúng ô ngày và khung giờ trên lưới:
    # 1. Tìm chỉ số ngày và ô giờ tương ứng; tăng bộ đếm blocked_grid nếu bị chặn, hoặc bật cờ used_grid và thêm tên app nếu không.
    def _mark_point(dt_local: datetime, subject: str | None, is_block: bool) -> None:
        d_idx = day_index_map.get(dt_local.date())
        if d_idx is None:
            return
        s_idx = min(slots_per_day - 1, (dt_local.hour * 60 + dt_local.minute) // slot_min)
        if is_block:
            blocked_grid[d_idx][s_idx] += 1
        else:
            used_grid[d_idx][s_idx] = True
            if subject:
                apps_grid[d_idx][s_idx].add(resolve_app_display_name(subject, overrides=names))

    for ev in events:
        ev_local = as_utc(ev.ts).astimezone(tz)
        if ev.type in (EventType.blocked_app, EventType.blocked_domain):
            _mark_point(ev_local, ev.subject, is_block=True)
            continue

        if ev.type != EventType.app_stop or not ev.duration_sec or int(ev.duration_sec) <= 0:
            _mark_point(ev_local, ev.subject if ev.type == EventType.app_start else None, False)
            continue

        dur = min(int(ev.duration_sec), 12 * 3600)
        iv_start = max(start_local, ev_local - timedelta(seconds=dur))
        iv_end = min(end_local, ev_local)
        if iv_end <= iv_start:
            continue

        cursor = iv_start
        app_label = resolve_app_display_name(ev.subject, overrides=names) if ev.subject else None
        while cursor < iv_end:
            d_idx = day_index_map.get(cursor.date())
            mins_in_day = cursor.hour * 60 + cursor.minute
            s_idx = min(slots_per_day - 1, mins_in_day // slot_min)
            bucket_start = datetime(cursor.year, cursor.month, cursor.day, tzinfo=tz) + timedelta(
                minutes=s_idx * slot_min
            )
            bucket_end = bucket_start + timedelta(minutes=slot_min)
            seg_end = min(iv_end, bucket_end)
            overlap = max(0.0, (seg_end - cursor).total_seconds())
            if d_idx is not None and overlap > 0:
                sec_grid[d_idx][s_idx] += overlap
                used_grid[d_idx][s_idx] = True
                if app_label:
                    apps_grid[d_idx][s_idx].add(app_label)
            cursor = bucket_end

    weekday_names = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    out_days = []
    for d_idx, d in enumerate(days_list):
        slots = []
        total_sec = 0.0
        for s_idx in range(slots_per_day):
            sec = min(slot_min * 60.0, sec_grid[d_idx][s_idx])
            total_sec += sec
            slots.append(
                {
                    "idx": s_idx,
                    "used": used_grid[d_idx][s_idx],
                    "minutes": round(sec / 60.0, 1),
                    "blocked": blocked_grid[d_idx][s_idx],
                    "apps": sorted(apps_grid[d_idx][s_idx])[:4],
                }
            )
        out_days.append(
            {
                "date": d.isoformat(),
                "label": f"{weekday_names[d.weekday()]} {d.strftime('%d/%m')}",
                "total_minutes": round(total_sec / 60.0, 1),
                "slots": slots,
            }
        )

    return {
        "slot_minutes": slot_min,
        "slots_per_day": slots_per_day,
        "days": out_days,
    }
