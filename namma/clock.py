"""Clock for phrases like 'last month'. Override with NAMMA_TODAY=YYYY-MM-DD."""

import os
from datetime import date

BOOK_START = date(2026, 9, 1)
BOOK_END = date(2026, 11, 30)
BOOK_MONTHS = (9, 10, 11)


def today() -> date:
    raw = os.environ.get("NAMMA_TODAY")
    if raw:
        return date.fromisoformat(raw)
    return date.today()


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    month += delta
    while month < 1:
        month += 12
        year -= 1
    while month > 12:
        month -= 12
        year += 1
    return year, month


def relative_month(which: str) -> tuple[list[int], bool]:
    """Return ([month], clamped). Clamped means the calendar month is outside the books."""
    current = today()
    if which == "this":
        year, month = current.year, current.month
    else:
        year, month = shift_month(current.year, current.month, -1)
    if year == 2026 and month in BOOK_MONTHS:
        return [month], False
    return [11], True
