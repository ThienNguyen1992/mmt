"""Quy tắc giới hạn số lần xin thêm 15 phút theo ngày và thời gian còn lại trước 24:00."""

from __future__ import annotations

from datetime import datetime

MAX_EXTRA_TIME_REQUESTS_PER_DAY = 3
EXTRA_TIME_STEP_MINUTES = 15


def max_extra_time_requests_for_time(local_dt: datetime) -> int:
    """Tính số lần tối đa trẻ được xin thêm 15 phút trong ngày dựa trên giờ địa phương.

    - <= 23:15 (còn >= 45 phút): tối đa 3 lần (45 phút)
    - 23:16..23:30 (còn 30..44 phút): tối đa 2 lần (30 phút)
    - 23:31..23:45 (còn 15..29 phút): tối đa 1 lần (15 phút)
    - > 23:45 (còn < 15 phút): 0 lần
    """
    remaining_minutes = (24 * 60) - (local_dt.hour * 60 + local_dt.minute)
    if remaining_minutes < EXTRA_TIME_STEP_MINUTES:
        return 0
    return min(MAX_EXTRA_TIME_REQUESTS_PER_DAY, remaining_minutes // EXTRA_TIME_STEP_MINUTES)
