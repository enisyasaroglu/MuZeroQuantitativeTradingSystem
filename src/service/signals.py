"""
Signals: one number per asset for the decision day, from data known by its close.

Each signal is a small, documented measurement that a strategy can trade on
its own, or that signal stacking (a later step) can combine. Positive means
"favour this asset". All of them use only rows up to the last one they are
given, so a strategy fed prices up to day t never sees day t+1.

  trend_strength   average sign of the 1, 3 and 12-month returns, -1 to +1
  momentum_12_1    the past year's return, skipping the latest month
  reversal         minus the latest month's return (recent losers rebound)
  volatility       annualised standard deviation of daily returns
  income_yield     the past year's dividends or distributions / today's price
  carry            income yield minus the cash (T-bill) rate
  month_to_date    each asset's return since the last close of the previous month

Calendar helpers say where a day sits in its month on the NYSE calendar,
for the strategies that trade predictable flows around month-ends.
"""

from datetime import date, timedelta
from typing import List, Sequence

import numpy as np
import pandas as pd

from src.service.exchange_calendar import is_session

TRADING_DAYS = 252
TREND_WINDOWS = (21, 63, 252)


def trend_strength(prices: pd.DataFrame, windows: Sequence[int] = TREND_WINDOWS) -> pd.Series:
    """Average of the signs of each window's return: +1 when every horizon is up, -1 when every
    one is down. Mixing speeds is how trend-following funds avoid betting on one horizon."""
    last = prices.iloc[-1]
    return sum(np.sign(last / prices.iloc[-1 - w] - 1.0) for w in windows) / len(windows)


def momentum_12_1(prices: pd.DataFrame) -> pd.Series:
    """Return from 12 months ago to 1 month ago (the classic momentum measure; the latest month
    is skipped because it tends to reverse)."""
    return prices.iloc[-22] / prices.iloc[-253] - 1.0


def reversal(prices: pd.DataFrame, days: int = 21) -> pd.Series:
    """Minus the return over the last `days`: the latest losers score highest."""
    return -(prices.iloc[-1] / prices.iloc[-1 - days] - 1.0)


def volatility(prices: pd.DataFrame, days: int = 63) -> pd.Series:
    return prices.pct_change().iloc[-days:].std() * np.sqrt(TRADING_DAYS)


def income_yield(close: pd.DataFrame, dividends: pd.DataFrame, days: int = TRADING_DAYS) -> pd.Series:
    """Dividends (or a fund's distributions) per share paid over the last `days`, divided by
    today's close. Bond funds' monthly distributions make this their running yield."""
    paid = dividends.reindex(columns=close.columns).fillna(0.0).iloc[-days:].sum()
    return paid / close.iloc[-1]


def carry(close: pd.DataFrame, dividends: pd.DataFrame, cash_rate: float, days: int = TRADING_DAYS) -> pd.Series:
    """What holding the asset pays, above holding cash: income yield minus the T-bill rate.
    An asset that pays nothing (gold) has negative carry: it costs the cash it ties up."""
    return income_yield(close, dividends, days) - cash_rate


def month_to_date(prices: pd.DataFrame) -> pd.Series:
    """Each asset's return since the last close of the previous month."""
    day = prices.index[-1]
    before = prices.loc[prices.index < day.replace(day=1)]
    if before.empty:
        return pd.Series(np.nan, index=prices.columns)
    return prices.iloc[-1] / before.iloc[-1] - 1.0


# ---------- the NYSE calendar around month-ends ----------

def next_sessions(day: date, n: int) -> List[date]:
    """The next `n` NYSE sessions after `day`."""
    out, cursor = [], day
    while len(out) < n:
        cursor += timedelta(days=1)
        if is_session(cursor):
            out.append(cursor)
    return out


def sessions_left_in_month(day: date) -> int:
    """How many sessions of `day`'s month come after it (0 on the month's last session)."""
    count, cursor = 0, day + timedelta(days=1)
    while cursor.month == day.month:
        count += is_session(cursor)
        cursor += timedelta(days=1)
    return count


def session_of_month(day: date) -> int:
    """1 for the month's first session, 2 for the second, and so on."""
    count, cursor = 0, day.replace(day=1)
    while cursor <= day:
        count += is_session(cursor)
        cursor += timedelta(days=1)
    return count


def in_turn_of_month(day: date, before: int, after: int) -> bool:
    """Whether `day` is one of the last `before` sessions of its month or the first `after` of it."""
    return sessions_left_in_month(day) < before or session_of_month(day) <= after


# Orders are decided after a close and filled at the next session's close (the service's
# default), so a position decided on day t earns the returns from day t+2 on. Calendar
# strategies therefore look this many sessions ahead to be invested on the right days.
FILL_LEAD = 2


def return_day(decision_day: date) -> date:
    """The first session whose return a position decided at `decision_day`'s close earns."""
    return next_sessions(decision_day, FILL_LEAD)[-1]
