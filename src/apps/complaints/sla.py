"""Business-hours arithmetic for SLA deadlines (constitution Art. 9.4).

Business time is Monday-Friday 09:00-17:00 in the campus time zone, excluding holidays.
Critical complaints count every hour (24x7).
"""

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

DAY_START = time(9, 0)
DAY_END = time(17, 0)


def _tz() -> ZoneInfo:
    return ZoneInfo(settings.TIME_ZONE)


def _holiday_set(holidays: Iterable[date] | None) -> set[date]:
    if holidays is not None:
        return set(holidays)
    from apps.administration.models import Holiday

    return set(Holiday.objects.values_list("date", flat=True))


def _is_workday(day: date, holidays: set[date]) -> bool:
    return day.weekday() < 5 and day not in holidays


def _window(day: date) -> tuple[datetime, datetime]:
    tz = _tz()
    return datetime.combine(day, DAY_START, tz), datetime.combine(day, DAY_END, tz)


def business_seconds_between(
    start: datetime, end: datetime, holidays: Iterable[date] | None = None
) -> int:
    """Seconds of business time between two moments (0 if end <= start)."""
    if end <= start:
        return 0
    hol = _holiday_set(holidays)
    tz = _tz()
    start, end = start.astimezone(tz), end.astimezone(tz)
    total = 0.0
    day = start.date()
    while day <= end.date():
        if _is_workday(day, hol):
            open_at, close_at = _window(day)
            lo, hi = max(start, open_at), min(end, close_at)
            if hi > lo:
                total += (hi - lo).total_seconds()
        day += timedelta(days=1)
    return int(total)


def add_business_seconds(
    start: datetime, seconds: int, holidays: Iterable[date] | None = None
) -> datetime:
    """The moment that is *seconds* of business time after *start*."""
    hol = _holiday_set(holidays)
    tz = _tz()
    current = start.astimezone(tz)
    remaining = float(seconds)
    for _ in range(3660):  # ten years of days: a safety stop, never reached in practice
        day = current.date()
        if _is_workday(day, hol):
            open_at, close_at = _window(day)
            begin = max(current, open_at)
            if begin < close_at:
                available = (close_at - begin).total_seconds()
                if remaining <= available:
                    return begin + timedelta(seconds=remaining)
                remaining -= available
        current = datetime.combine(day + timedelta(days=1), DAY_START, tz)
    raise ValueError("Could not place the deadline within ten years.")


def deadline(
    start: datetime,
    hours: int,
    *,
    business_hours_only: bool,
    extra_seconds: int = 0,
    holidays: Iterable[date] | None = None,
) -> datetime:
    """Due time for an SLA window of *hours*, shifted by paused (ON_HOLD) time."""
    seconds = hours * 3600 + extra_seconds
    if not business_hours_only:
        return start + timedelta(seconds=seconds)
    return add_business_seconds(start, seconds, holidays)


def elapsed_seconds(
    start: datetime,
    end: datetime | None = None,
    *,
    business_hours_only: bool,
    holidays: Iterable[date] | None = None,
) -> int:
    end = end or timezone.now()
    if not business_hours_only:
        return max(0, int((end - start).total_seconds()))
    return business_seconds_between(start, end, holidays)
