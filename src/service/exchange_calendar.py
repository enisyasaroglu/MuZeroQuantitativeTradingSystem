"""
The New York Stock Exchange calendar: which days trade and when they close.

Full-day holidays follow NYSE's published rules (Rule 7.2):
New Year's Day, Martin Luther King Jr. Day, Washington's Birthday, Good
Friday, Memorial Day, Juneteenth (from 2022), Independence Day, Labor Day,
Thanksgiving and Christmas. A holiday on a Saturday is observed on the
Friday before, on a Sunday on the Monday after; except New Year's Day on a
Saturday, which is not observed (that Friday closes a year).

Early closes at 1pm ET: the day after Thanksgiving, and July 3 and
December 24 when they fall on Monday to Thursday.

One-off closures (weather, national days of mourning) are listed in
SPECIAL_CLOSURES; add new ones as NYSE announces them. A missing entry is
not dangerous: the price data has no bar for that day, so the service
reports the day's prices as missing instead of trading.
"""

from datetime import date, time, timedelta
from functools import lru_cache

REGULAR_CLOSE, EARLY_CLOSE = time(16, 0), time(13, 0)
SPECIAL_CLOSURES = {
    date(2007, 1, 2),    # President Ford, national day of mourning
    date(2012, 10, 29),  # Hurricane Sandy
    date(2012, 10, 30),
    date(2018, 12, 5),   # President George H. W. Bush
    date(2025, 1, 9),    # President Carter
}


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """The n-th given weekday (Monday = 0) of a month; n = -1 is the last."""
    if n > 0:
        first = date(year, month, 1)
        return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _easter(year: int) -> date:
    """Western Easter Sunday (the anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def _observed(day: date) -> date:
    if day.weekday() == 5:
        return day - timedelta(days=1)
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


@lru_cache(maxsize=None)
def holidays(year: int) -> frozenset:
    days = {
        _nth_weekday(year, 1, 0, 3),    # Martin Luther King Jr. Day
        _nth_weekday(year, 2, 0, 3),    # Washington's Birthday
        _easter(year) - timedelta(days=2),  # Good Friday
        _nth_weekday(year, 5, 0, -1),   # Memorial Day
        _observed(date(year, 7, 4)),    # Independence Day
        _nth_weekday(year, 9, 0, 1),    # Labor Day
        _nth_weekday(year, 11, 3, 4),   # Thanksgiving
        _observed(date(year, 12, 25)),  # Christmas
    }
    new_year = date(year, 1, 1)
    if new_year.weekday() != 5:  # on a Saturday it is not observed
        days.add(_observed(new_year))
    if year >= 2022:
        days.add(_observed(date(year, 6, 19)))  # Juneteenth
    days |= {d for d in SPECIAL_CLOSURES if d.year == year}
    return frozenset(days)


def is_session(day: date) -> bool:
    return day.weekday() < 5 and day not in holidays(day.year)


def close_time(day: date) -> time:
    """The session's closing time in New York (call only for a session)."""
    early = {_nth_weekday(day.year, 11, 3, 4) + timedelta(days=1)}
    early |= {d for d in (date(day.year, 7, 3), date(day.year, 12, 24)) if d.weekday() <= 3}
    return EARLY_CLOSE if day in early else REGULAR_CLOSE


def previous_session(day: date) -> date:
    """The latest session on or before `day`."""
    while not is_session(day):
        day -= timedelta(days=1)
    return day
