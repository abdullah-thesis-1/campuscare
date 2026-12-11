"""Business-hours SLA arithmetic (Art. 9.4). Boundary values around the 09:00-17:00 window."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import allure
import pytest

from apps.complaints import sla

pytestmark = [
    pytest.mark.unit,
    pytest.mark.complaints,
    allure.epic("Complaints"),
    allure.feature("SLA"),
]
K = ZoneInfo("Asia/Karachi")
NO_HOLIDAYS: list[date] = []


def at(day: int, hour: int, minute: int = 0) -> datetime:
    """A moment in December 2026 (11 Dec is a Friday)."""
    return datetime(2026, 12, day, hour, minute, tzinfo=K)


@pytest.mark.tc("TC-SLA-001")
@pytest.mark.parametrize(
    ("start", "hours", "expected"),
    [
        (at(14, 9), 8, at(14, 17)),  # Monday, one full working day
        (at(14, 9), 1, at(14, 10)),
        (at(11, 16), 8, at(14, 16)),  # Friday 16:00 + 8h skips the weekend
        (at(11, 17), 8, at(14, 17)),  # exactly at closing time
        (at(12, 10), 1, at(14, 10)),  # Saturday start counts from Monday 09:00
        (at(14, 7), 1, at(14, 10)),  # before opening
        (at(14, 20), 1, at(15, 10)),  # after closing
        (at(14, 9), 40, at(18, 17)),  # Medium: 5 working days
    ],
)
def test_business_deadline(start, hours, expected):
    assert sla.deadline(start, hours, business_hours_only=True, holidays=NO_HOLIDAYS) == expected


@pytest.mark.tc("TC-SLA-002")
def test_holiday_is_skipped():
    got = sla.deadline(at(11, 16), 8, business_hours_only=True, holidays=[date(2026, 12, 14)])
    assert got == at(15, 16)


@pytest.mark.tc("TC-SLA-003")
def test_critical_counts_round_the_clock():
    assert sla.deadline(at(11, 16), 24, business_hours_only=False) == at(12, 16)


@pytest.mark.tc("TC-SLA-004")
@pytest.mark.parametrize(
    ("start", "end", "hours"),
    [
        (at(14, 9), at(14, 17), 8),
        (at(11, 16), at(14, 10), 2),
        (at(12, 9), at(13, 18), 0),  # whole weekend
        (at(14, 12), at(14, 11), 0),  # end before start
        (at(14, 8), at(14, 9), 0),  # before opening
    ],
)
def test_business_seconds_between(start, end, hours):
    assert sla.business_seconds_between(start, end, NO_HOLIDAYS) == hours * 3600


@pytest.mark.tc("TC-SLA-005")
def test_paused_time_extends_deadline():
    base = sla.deadline(at(14, 9), 8, business_hours_only=True, holidays=NO_HOLIDAYS)
    later = sla.deadline(
        at(14, 9), 8, business_hours_only=True, extra_seconds=3600, holidays=NO_HOLIDAYS
    )
    assert base == at(14, 17)
    assert later == at(15, 10)


@pytest.mark.tc("TC-SLA-006")
def test_elapsed_wall_clock_for_critical():
    assert sla.elapsed_seconds(at(14, 9), at(14, 21), business_hours_only=False) == 12 * 3600
