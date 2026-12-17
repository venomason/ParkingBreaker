"""California business-day calendar for intake gates (DECISION-GRILL Pass 3.1)."""

from datetime import date, timedelta

# Fixed California holidays observed for intake (extend when years roll).
CA_STATE_HOLIDAYS: frozenset[date] = frozenset(
    {
        date(2026, 1, 1),
        date(2026, 1, 19),
        date(2026, 2, 16),
        date(2026, 3, 31),
        date(2026, 5, 25),
        date(2026, 7, 3),
        date(2026, 9, 7),
        date(2026, 11, 11),
        date(2026, 11, 26),
        date(2026, 11, 27),
        date(2026, 12, 25),
        date(2027, 1, 1),
        date(2027, 1, 18),
        date(2027, 2, 15),
        date(2027, 3, 31),
        date(2027, 5, 31),
        date(2027, 7, 5),
        date(2027, 9, 6),
        date(2027, 11, 11),
        date(2027, 11, 25),
        date(2027, 11, 26),
        date(2027, 12, 24),
        date(2027, 12, 31),
    }
)


def is_business_day(day: date, extra_closures: frozenset[date] | None = None) -> bool:
    if day.weekday() >= 5:
        return False
    if day in CA_STATE_HOLIDAYS:
        return False
    return not (extra_closures and day in extra_closures)


def business_days_remaining(
    intake_day: date, deadline_day: date, extra_closures: frozenset[date] | None = None
) -> int:
    """Complete business days strictly after intake_day through deadline_day inclusive."""
    if deadline_day <= intake_day:
        return 0
    count = 0
    day = intake_day + timedelta(days=1)
    while day <= deadline_day:
        if is_business_day(day, extra_closures):
            count += 1
        day += timedelta(days=1)
    return count
