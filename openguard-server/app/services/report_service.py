"""Report aggregation service backed by real E6/E7 Event records."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.event import Event, EventType


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _fetch_child_events(
    db: Session,
    child_id: str,
    event_type: EventType,
    start_date: date,
    end_date: date,
) -> list[Event]:
    start_dt = datetime(start_date.year, start_date.month, start_date.day, tzinfo=timezone.utc)
    end_dt = datetime(end_date.year, end_date.month, end_date.day, tzinfo=timezone.utc) + timedelta(
        days=1
    )
    return (
        db.query(Event)
        .filter(
            Event.child_id == child_id,
            Event.type == event_type,
            Event.ts >= start_dt,
            Event.ts < end_dt,
        )
        .all()
    )


def get_daily_app_usage(db: Session, child_id: str, target_date: date | None = None) -> list[dict]:
    day = target_date or _utc_today()
    events = _fetch_child_events(db, child_id, EventType.app_stop, day, day)
    totals: Counter[str] = Counter()
    for ev in events:
        if ev.subject:
            totals[ev.subject] += max(0, int(ev.duration_sec or 0))
    return [
        {"app": app_name, "duration_sec": sec, "minutes": round(sec / 60.0, 1)}
        for app_name, sec in totals.most_common()
    ]


def get_daily_hourly_usage(
    db: Session, child_id: str, target_date: date | None = None
) -> list[dict]:
    day = target_date or _utc_today()
    events = _fetch_child_events(db, child_id, EventType.app_stop, day, day)
    buckets: list[int] = [0] * 24
    for ev in events:
        hr = _as_utc(ev.ts).hour
        buckets[hr] += max(0, int(ev.duration_sec or 0))
    return [
        {"hour": h, "duration_sec": sec, "minutes": round(sec / 60.0, 1)}
        for h, sec in enumerate(buckets)
    ]


def get_weekly_trend(
    db: Session,
    child_id: str,
    num_days: int = 7,
    end_date: date | None = None,
) -> list[dict]:
    last_day = end_date or _utc_today()
    first_day = last_day - timedelta(days=max(1, num_days) - 1)
    events = _fetch_child_events(db, child_id, EventType.app_stop, first_day, last_day)

    by_day: defaultdict[date, int] = defaultdict(int)
    for ev in events:
        by_day[_as_utc(ev.ts).date()] += max(0, int(ev.duration_sec or 0))

    trend: list[dict] = []
    cur = first_day
    while cur <= last_day:
        sec = by_day[cur]
        trend.append(
            {"date": cur.isoformat(), "duration_sec": sec, "minutes": round(sec / 60.0, 1)}
        )
        cur += timedelta(days=1)
    return trend


def get_top_apps(
    db: Session,
    child_id: str,
    num_days: int = 7,
    limit: int = 10,
    end_date: date | None = None,
) -> list[dict]:
    last_day = end_date or _utc_today()
    first_day = last_day - timedelta(days=max(1, num_days) - 1)
    events = _fetch_child_events(db, child_id, EventType.app_stop, first_day, last_day)
    totals: Counter[str] = Counter()
    for ev in events:
        if ev.subject:
            totals[ev.subject] += max(0, int(ev.duration_sec or 0))
    return [
        {"app": name, "duration_sec": sec, "minutes": round(sec / 60.0, 1)}
        for name, sec in totals.most_common(limit)
    ]


def get_top_domains(
    db: Session,
    child_id: str,
    num_days: int = 7,
    limit: int = 10,
    end_date: date | None = None,
) -> list[dict]:
    last_day = end_date or _utc_today()
    first_day = last_day - timedelta(days=max(1, num_days) - 1)
    events = _fetch_child_events(db, child_id, EventType.domain_query, first_day, last_day)
    counts: Counter[str] = Counter(ev.subject for ev in events if ev.subject)
    return [{"domain": dom, "count": cnt} for dom, cnt in counts.most_common(limit)]


def _get_blocked_summary(
    db: Session,
    child_id: str,
    event_type: EventType,
    num_days: int = 7,
    limit: int = 20,
    end_date: date | None = None,
) -> list[dict]:
    last_day = end_date or _utc_today()
    first_day = last_day - timedelta(days=max(1, num_days) - 1)
    events = _fetch_child_events(db, child_id, event_type, first_day, last_day)
    counts: Counter[str] = Counter(ev.subject for ev in events if ev.subject)
    return [{"subject": subj, "count": cnt} for subj, cnt in counts.most_common(limit)]


def get_blocked_domains_summary(
    db: Session,
    child_id: str,
    num_days: int = 7,
    limit: int = 20,
    end_date: date | None = None,
) -> list[dict]:
    return _get_blocked_summary(db, child_id, EventType.blocked_domain, num_days, limit, end_date)


def get_blocked_apps_summary(
    db: Session,
    child_id: str,
    num_days: int = 7,
    limit: int = 20,
    end_date: date | None = None,
) -> list[dict]:
    return _get_blocked_summary(db, child_id, EventType.blocked_app, num_days, limit, end_date)
