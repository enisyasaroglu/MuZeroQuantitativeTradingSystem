"""
Daily prices for the service, with the checks a live system needs.

Two price series per asset:
  * adjusted close (dividends and splits folded in): for signals, so a
    dividend never looks like a price drop;
  * raw close: what an order at the close would actually trade at, so
    fills and valuations use real prices.

The service only ever trades on a *finished* trading session. A bar is
finished when the US market has closed for that day and every asset has
a close; Yahoo sometimes shows a bar with a missing close for hours after
the close, and that bar is ignored until it is complete.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Dict, Optional, Protocol, Sequence
from zoneinfo import ZoneInfo

import pandas as pd

MARKET_TZ = ZoneInfo("America/New_York")
# 15 minutes after the 16:00 close, so the closing auction has printed.
SESSION_FINAL_AFTER = time(16, 15)
# If the newest complete bar is older than this, the feed is broken
# (a long weekend plus a holiday is at most 4 days).
MAX_STALENESS_DAYS = 5


class DataError(RuntimeError):
    """Market data is missing, incomplete or stale; do not trade on it."""


BAR_FIELDS = ("open", "high", "low", "volume")


@dataclass(frozen=True)
class PriceHistory:
    adjusted: pd.DataFrame  # index: dates, columns: tickers
    close: pd.DataFrame
    # Raw (unadjusted) open, high, low and volume, same shape as `close`.
    # Optional: only strategies built on daily bars (MuZero) need them.
    bars: Optional[Dict[str, pd.DataFrame]] = None

    def up_to(self, day: date) -> "PriceHistory":
        """Only the rows on or before `day`: what was known at that close."""
        stamp = pd.Timestamp(day)
        bars = None if self.bars is None else {k: v.loc[:stamp] for k, v in self.bars.items()}
        return PriceHistory(self.adjusted.loc[:stamp], self.close.loc[:stamp], bars)

    def select(self, tickers: Sequence[str]) -> "PriceHistory":
        """The same history for `tickers` only."""
        tickers = list(tickers)
        if list(self.close.columns) == tickers:
            return self
        bars = None if self.bars is None else {k: v[tickers] for k, v in self.bars.items()}
        return PriceHistory(self.adjusted[tickers], self.close[tickers], bars)

    @property
    def last_date(self) -> date:
        return self.close.index[-1].date()


class MarketData(Protocol):
    def history(self, tickers: Sequence[str], start: date, end: date) -> PriceHistory: ...


class YahooMarketData:
    """Yahoo Finance daily bars (free; fine for paper trading, not for money)."""

    def history(self, tickers, start, end):
        import yfinance as yf

        raw = yf.download(list(tickers), start=start.isoformat(),
                          end=(end + timedelta(days=1)).isoformat(),  # Yahoo's end is exclusive
                          auto_adjust=False, progress=False, threads=False)
        if raw is None or raw.empty:
            raise DataError(f"Yahoo returned no data for {list(tickers)} {start}..{end}")
        bars = {name: raw[name.capitalize()][list(tickers)] for name in BAR_FIELDS}
        return PriceHistory(adjusted=raw["Adj Close"][list(tickers)], close=raw["Close"][list(tickers)], bars=bars)


def last_finished_session(now: datetime) -> date:
    """The latest weekday whose session has closed at `now` (any timezone).

    Exchange holidays are not modelled here: on a holiday there is simply
    no bar for that date, and the data decides.
    """
    local = now.astimezone(MARKET_TZ)
    day = local.date() if local.time() >= SESSION_FINAL_AFTER else local.date() - timedelta(days=1)
    while day.weekday() >= 5:  # Saturday, Sunday
        day -= timedelta(days=1)
    return day


def clean_history(history: PriceHistory, tickers: Sequence[str], cutoff: date) -> PriceHistory:
    """Drop unfinished bars and check the rest is usable; raise DataError if not.

    Rows after the cutoff and rows where any asset lacks a close are
    removed (an incomplete day is not traded on). What remains must cover
    every ticker, have positive prices and be recent.
    """
    missing = [t for t in tickers if t not in history.close.columns or t not in history.adjusted.columns
               or history.close[t].isna().all()]
    if missing:
        raise DataError(f"No prices for {missing}")

    adjusted = history.adjusted[list(tickers)].sort_index()
    close = history.close[list(tickers)].sort_index()
    complete = adjusted.notna().all(axis=1) & close.notna().all(axis=1)
    complete &= adjusted.index <= pd.Timestamp(cutoff)
    adjusted, close = adjusted[complete], close[complete]

    if close.empty:
        raise DataError("No complete trading day in the downloaded prices")
    if (close <= 0).any().any() or (adjusted <= 0).any().any():
        raise DataError("Non-positive prices in the data")
    if adjusted.index.has_duplicates:
        raise DataError("Duplicate dates in the data")

    # Bars are kept on the same days; a missing bar is left as NaN for the
    # strategies that need bars to reject, rather than dropping the day.
    bars = None
    if history.bars is not None:
        bars = {k: v.reindex(index=adjusted.index, columns=list(tickers)) for k, v in history.bars.items()}
    cleaned = PriceHistory(adjusted, close, bars)
    if (cutoff - cleaned.last_date).days > MAX_STALENESS_DAYS:
        raise DataError(f"Newest complete bar is {cleaned.last_date}, more than "
                        f"{MAX_STALENESS_DAYS} days before {cutoff}: the feed looks stale")
    return cleaned
