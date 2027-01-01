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

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Dict, Optional, Protocol, Sequence
from zoneinfo import ZoneInfo

import pandas as pd

from src.service.exchange_calendar import close_time, previous_session

MARKET_TZ = ZoneInfo("America/New_York")
# A session's bars are final 15 minutes after its close, once the closing auction has printed.
FINAL_DELAY = timedelta(minutes=15)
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
    # Cash dividend per share on each ex-date, same shape as `close` (0 on other
    # days). Paid to whoever held the asset at the previous close. None: none paid.
    dividends: Optional[pd.DataFrame] = None
    # Interest rate on idle cash, annual fraction, by date (the 3-month T-bill).
    # None: cash earns nothing.
    cash_rate: Optional[pd.Series] = None
    # Stock split ratios on their dates (0 or NaN: none), as downloaded. The source rescales
    # every close before a split, so these say what basis the prices are on. `up_to` keeps
    # later ones for that reason: they are for the ledger and the cache, not for signals.
    splits: Optional[pd.DataFrame] = None

    def up_to(self, day: date) -> "PriceHistory":
        """Only the rows on or before `day`: what was known at that close."""
        stamp = pd.Timestamp(day)
        bars = None if self.bars is None else {k: v.loc[:stamp] for k, v in self.bars.items()}
        return PriceHistory(self.adjusted.loc[:stamp], self.close.loc[:stamp], bars,
                            None if self.dividends is None else self.dividends.loc[:stamp],
                            None if self.cash_rate is None else self.cash_rate.loc[:stamp], self.splits)

    def select(self, tickers: Sequence[str]) -> "PriceHistory":
        """The same history for `tickers` only."""
        tickers = list(tickers)
        if list(self.close.columns) == tickers:
            return self
        bars = None if self.bars is None else {k: v[tickers] for k, v in self.bars.items()}
        dividends = None if self.dividends is None else self.dividends.reindex(columns=tickers)
        splits = None if self.splits is None else self.splits.reindex(columns=tickers)
        return PriceHistory(self.adjusted[tickers], self.close[tickers], bars, dividends, self.cash_rate, splits)

    def with_cash_rate(self, rate: Optional[pd.Series]) -> "PriceHistory":
        return replace(self, cash_rate=rate)

    @property
    def last_date(self) -> date:
        return self.close.index[-1].date()


class MarketData(Protocol):
    def history(self, tickers: Sequence[str], start: date, end: date) -> PriceHistory: ...


def repair(history: PriceHistory) -> PriceHistory:
    """Correct two spin-off days Yahoo gets wrong, each only while its error is there: Danaher's Fortive
    (5 July 2016) is counted as both a split and a dividend, a false +61%, and Ventas's Care Capital
    (18 August 2015) has its split ratio upside down, a false -24%."""
    def there(ticker, day):
        return ticker in history.close and day in history.close.index and history.close.index[0] < day

    adjusted, close, splits = history.adjusted.copy(), history.close.copy(), history.splits
    dividends = None if history.dividends is None else history.dividends.copy()
    bars = None if history.bars is None else {k: v.copy() for k, v in history.bars.items()}
    if splits is None or dividends is None:
        return history
    splits = splits.copy()

    day = pd.Timestamp("2016-07-05")
    if there("DHR", day) and splits.at[day, "DHR"] > 0 and dividends.at[day, "DHR"] > 0.1 * close.at[day, "DHR"]:
        dividends.at[day, "DHR"] = 0.0
        past = adjusted.index < day
        moved = (adjusted["DHR"] / adjusted["DHR"].shift(1) / (close["DHR"] / close["DHR"].shift(1))).at[day]
        adjusted.loc[past, "DHR"] *= moved

    day = pd.Timestamp("2015-08-18")
    if there("VTR", day) and 0 < splits.at[day, "VTR"] < 1:
        ratio, past = splits.at[day, "VTR"], close.index < day
        splits.at[day, "VTR"] = 1 / ratio
        for frame in [adjusted, close, dividends] + [bars[k] for k in ("open", "high", "low") if bars]:
            frame.loc[past, "VTR"] *= ratio ** 2
        if bars:
            bars["volume"] = bars["volume"].astype(float)
            bars["volume"].loc[past, "VTR"] /= ratio ** 2
    return replace(history, adjusted=adjusted, close=close, bars=bars, dividends=dividends, splits=splits)


class YahooMarketData:
    """Yahoo Finance daily bars (free; fine for paper trading, not for money)."""

    def history(self, tickers, start, end):
        import yfinance as yf

        raw = yf.download(list(tickers), start=start.isoformat(),
                          end=(end + timedelta(days=1)).isoformat(),  # Yahoo's end is exclusive
                          auto_adjust=False, actions=True, progress=False, threads=False)
        if raw is None or raw.empty:
            raise DataError(f"Yahoo returned no data for {list(tickers)} {start}..{end}")
        bars = {name: raw[name.capitalize()][list(tickers)] for name in BAR_FIELDS}
        # Dividends per share on their ex-dates, consistent with the (split-adjusted) closes.
        dividends = (raw["Dividends"].reindex(columns=list(tickers)).fillna(0.0) if "Dividends" in raw
                     else pd.DataFrame(0.0, index=raw.index, columns=list(tickers)))
        splits = raw["Stock Splits"].reindex(columns=list(tickers)) if "Stock Splits" in raw else None
        return repair(PriceHistory(adjusted=raw["Adj Close"][list(tickers)], close=raw["Close"][list(tickers)],
                                   bars=bars, dividends=dividends, splits=splits))


def session_final_at(day: date) -> datetime:
    """When the session's bars are final: its close (1pm on early-close days) plus FINAL_DELAY."""
    return datetime.combine(day, close_time(day), MARKET_TZ) + FINAL_DELAY


def last_finished_session(now: datetime) -> date:
    """The latest NYSE session that has finished at `now` (any timezone);
    weekends, holidays and early closes come from exchange_calendar."""
    day = previous_session(now.astimezone(MARKET_TZ).date())
    if now < session_final_at(day):
        day = previous_session(day - timedelta(days=1))
    return day


# A close at or below this fraction of the previous one (or up by the inverse, +67%) is more often a
# bad print or a split the source has not applied yet than a real move.
SUSPECT_FALL = 0.6


def suspect_prices(close: pd.DataFrame, since: Optional[str] = None) -> Dict[str, str]:
    """Symbols with a jump that later prices don't confirm, on the days after `since` (None: the last
    day only), and what happened. A jump is confirmed when the next session trades near the new
    price; one that is the newest price, or that jumps again the next day, is not."""
    ratio = close / close.shift(1)
    jump = (ratio <= SUSPECT_FALL) | (ratio >= 1 / SUSPECT_FALL)
    unconfirmed = jump & jump.shift(-1, fill_value=True)
    days = close.index[-1:] if since is None else close.index[close.index > pd.Timestamp(since)]
    found = {}
    for symbol in close.columns:
        hits = [d for d in days if unconfirmed.at[d, symbol]]
        if hits:
            found[symbol] = f"{symbol} moved {ratio.at[hits[0], symbol] - 1:+.0%} on {hits[0].date()}"
    return found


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
    dividends = pd.DataFrame(0.0, index=adjusted.index, columns=list(tickers))  # a source without them: none
    if history.dividends is not None:
        # A dividend going ex on a dropped (incomplete) day is paid on the next kept day.
        paid = history.dividends.reindex(columns=list(tickers)).fillna(0.0).sort_index()
        paid = paid.loc[adjusted.index[0]:adjusted.index[-1]]
        paid = paid.groupby(adjusted.index[adjusted.index.searchsorted(paid.index)]).sum()
        dividends = paid.reindex(adjusted.index).fillna(0.0)
    # Splits keep their own dates: one on a dropped day still rescaled the earlier closes.
    splits = None if history.splits is None else history.splits.reindex(columns=list(tickers))
    cleaned = PriceHistory(adjusted, close, bars, dividends, history.cash_rate, splits)
    if (cutoff - cleaned.last_date).days > MAX_STALENESS_DAYS:
        raise DataError(f"Newest complete bar is {cleaned.last_date}, more than "
                        f"{MAX_STALENESS_DAYS} days before {cutoff}: the feed looks stale")
    return cleaned
