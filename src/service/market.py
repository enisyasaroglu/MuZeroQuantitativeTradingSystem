"""
Market data for the dashboard: quotes, price history with indicators,
market breadth and news headlines.

All of it comes from Yahoo Finance (free, unofficial, delayed by seconds to
15 minutes) through the `LiveSource` protocol, so a real-time provider
(Alpaca, Finnhub, ...) can replace it without touching the API or the UI.

Every request is cached for a short time, and quotes for every browser
come from one shared poller (QuoteHub), so the number of requests to the
provider does not grow with the number of people watching.
"""

import asyncio
import logging
import re
import threading
import time
import urllib.request
from datetime import datetime, time as dtime, timezone
from email.utils import parsedate_to_datetime
from typing import Callable, Dict, List, Optional, Protocol

import defusedxml.ElementTree as ET  # headlines are XML from the internet: no entity expansion
import numpy as np
import pandas as pd

from src.service.exchange_calendar import close_time, is_session
from src.service.market_data import MARKET_TZ
from src.service.universe import CORE_STOCKS, INSTRUMENTS

log = logging.getLogger("trading.market")

INDICES = [("^GSPC", "S&P 500"), ("^IXIC", "Nasdaq Composite"), ("^DJI", "Dow Jones"), ("^RUT", "Russell 2000"),
           ("^VIX", "VIX"), ("^TNX", "US 10-year yield"), ("GC=F", "Gold"), ("CL=F", "Crude oil (WTI)"),
           ("EURUSD=X", "EUR/USD"), ("BTC-USD", "Bitcoin")]
SECTORS = [("XLK", "Technology"), ("XLC", "Communication"), ("XLY", "Consumer discretionary"),
           ("XLP", "Consumer staples"), ("XLE", "Energy"), ("XLF", "Financials"), ("XLV", "Health care"),
           ("XLI", "Industrials"), ("XLB", "Materials"), ("XLRE", "Real estate"), ("XLU", "Utilities")]
VOLATILITY = [("^VIX9D", "9 days"), ("^VIX", "30 days"), ("^VIX3M", "3 months"), ("^VIX6M", "6 months")]
NAMES: Dict[str, str] = {**dict(INDICES), **dict(SECTORS), **{i.ticker: i.name for i in INSTRUMENTS},
                         **{s: f"VIX {h}" for s, h in VOLATILITY if s != "^VIX"}}
STOCKS = list(CORE_STOCKS)  # breadth and live quotes: the core large caps only, to stay within Yahoo's limits
QUOTED = list(dict.fromkeys([s for s, _ in INDICES] + [s for s, _ in SECTORS] + [s for s, _ in VOLATILITY]
                            + [i.ticker for i in INSTRUMENTS if i.kind == "etf"] + STOCKS))
SYMBOL = re.compile(r"^[A-Z0-9.^=\-]{1,12}$")

# range -> (download period, bar interval, what is shown): a number of bars, "ytd" for the bars of the
# current year, or ("sessions", n) for the last n trading days. More is downloaded than shown, so the
# indicators (up to the 200-bar average) are already warmed up on the first bar shown.
RANGES = {"1d": ("5d", "5m", ("sessions", 1)), "5d": ("60d", "30m", ("sessions", 5)),  # Yahoo keeps 60 days of 30m bars
          "1mo": ("1y", "1d", 22), "3mo": ("1y", "1d", 63), "6mo": ("2y", "1d", 126), "1y": ("2y", "1d", 252),
          "5y": ("10y", "1d", 1260), "ytd": ("2y", "1d", "ytd")}


# ---------- caching ----------

class TTLCache:
    """Remembers results for `ttl` seconds; one fetch at a time per key."""

    def __init__(self):
        self._data: Dict[str, tuple] = {}
        self._lock = threading.Lock()
        self._key_locks: Dict[str, threading.Lock] = {}

    def get(self, key: str, ttl: float, fetch: Callable):
        hit = self._data.get(key)
        if hit and time.monotonic() - hit[0] < ttl:
            return hit[1]
        with self._lock:
            key_lock = self._key_locks.setdefault(key, threading.Lock())
        with key_lock:
            hit = self._data.get(key)
            if hit and time.monotonic() - hit[0] < ttl:
                return hit[1]
            value = fetch()
            self._data[key] = (time.monotonic(), value)
            return value


# ---------- sources ----------

class LiveSource(Protocol):
    def daily(self, symbols: List[str], period: str) -> Dict[str, pd.DataFrame]: ...
    def bars(self, symbol: str, period: str, interval: str) -> pd.DataFrame: ...
    def intraday(self, symbols: List[str]) -> Dict[str, pd.Series]: ...
    def headlines(self, symbol: str) -> List[dict]: ...


def _split(raw: pd.DataFrame, symbols: List[str]) -> Dict[str, pd.DataFrame]:
    """yfinance multi-ticker frame -> {symbol: OHLCV frame with lower-case columns}."""
    out = {}
    if raw is None or raw.empty:
        return out
    for symbol in symbols:
        try:
            frame = raw.xs(symbol, axis=1, level=1) if isinstance(raw.columns, pd.MultiIndex) else raw
        except KeyError:
            continue
        frame = frame.rename(columns=str.lower).dropna(subset=["close"])
        if not frame.empty:
            out[symbol] = frame
    return out


class YahooLive:
    def daily(self, symbols, period="5d"):
        import yfinance as yf

        raw = yf.download(list(symbols), period=period, interval="1d", auto_adjust=False, progress=False,
                          threads=True, group_by="column")
        return _split(raw, list(symbols))

    def bars(self, symbol, period, interval):
        import yfinance as yf

        raw = yf.download([symbol], period=period, interval=interval, auto_adjust=True, progress=False)
        return _split(raw, [symbol]).get(symbol, pd.DataFrame())

    def intraday(self, symbols):
        import yfinance as yf

        raw = yf.download(list(symbols), period="1d", interval="5m", auto_adjust=False, progress=False,
                          threads=True, group_by="column")
        return {s: f["close"] for s, f in _split(raw, list(symbols)).items()}

    def headlines(self, symbol):
        url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={symbol}&region=US&lang=en-US"
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (paper-trading dashboard)"})
        with urllib.request.urlopen(request, timeout=15) as response:
            root = ET.fromstring(response.read())
        items = []
        for item in root.findall("./channel/item"):
            published = item.findtext("pubDate")
            items.append({"title": (item.findtext("title") or "").strip(), "link": item.findtext("link"),
                          "published": parsedate_to_datetime(published).isoformat() if published else None,
                          "source": "Yahoo Finance"})
        return items


# ---------- calculations ----------

def market_status(now: Optional[datetime] = None) -> dict:
    """US regular session: from 9:30 New York time to the close, on days the exchange is open."""
    local = (now or datetime.now(timezone.utc)).astimezone(MARKET_TZ)
    open_ = is_session(local.date()) and dtime(9, 30) <= local.time() < close_time(local.date())
    return {"open": open_, "label": "US market open" if open_ else "US market closed",
            "local_time": local.strftime("%H:%M %Z")}


def quote_from(symbol: str, frame: pd.DataFrame) -> Optional[dict]:
    closes = frame["close"].dropna()
    if closes.empty:
        return None
    last = frame.loc[closes.index[-1]]
    previous = float(closes.iloc[-2]) if len(closes) > 1 else None
    price = float(last["close"])
    change = None if previous is None else price - previous
    return {"symbol": symbol, "name": NAMES.get(symbol, symbol), "price": price, "previous_close": previous,
            "change": change, "change_pct": None if previous in (None, 0) else change / previous,
            "high": _num(last.get("high")), "low": _num(last.get("low")), "volume": _num(last.get("volume")),
            "as_of": closes.index[-1].date().isoformat()}


def _num(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if np.isfinite(value) else None


def _wilder(x: pd.Series, n: int = 14) -> pd.Series:
    """Wilder's moving average, as his RSI, ATR and ADX use."""
    return x.ewm(alpha=1 / n, adjust=False).mean()


def with_indicators(bars: pd.DataFrame) -> pd.DataFrame:
    """The bars and every indicator the chart can draw, each from that bar and earlier ones only."""
    close, high, low = bars["close"], bars["high"], bars["low"]
    volume = bars["volume"].fillna(0.0) if "volume" in bars else pd.Series(0.0, index=bars.index)
    out = bars.copy()
    for days in (20, 50, 200):
        out[f"sma{days}"] = close.rolling(days).mean()
    std = close.rolling(20).std()
    out["bb_upper"], out["bb_lower"] = out["sma20"] + 2 * std, out["sma20"] - 2 * std
    change = close.diff()
    gain = _wilder(change.clip(lower=0))
    loss = _wilder(-change.clip(upper=0))
    rsi = 100 - 100 / (1 + gain / loss.replace(0, np.nan))
    rsi[(loss == 0) & (gain > 0)] = 100.0   # only gains
    rsi[(loss == 0) & (gain == 0)] = 50.0   # no movement at all
    out["rsi"] = rsi.where(close.notna())
    macd = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    out["macd"], out["macd_signal"] = macd, macd.ewm(span=9, adjust=False).mean()
    out["macd_hist"] = out["macd"] - out["macd_signal"]

    out["ema20"] = close.ewm(span=20, adjust=False).mean()
    true_range = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
    atr = _wilder(true_range)
    out["atr_pct"] = 100 * atr / close
    channel = 2 * _wilder(true_range, 10)
    out["kc_upper"], out["kc_lower"] = out["ema20"] + channel, out["ema20"] - channel
    # Donchian: the 20 bars before this one, so a close outside the channel is a breakout.
    out["dc_upper"], out["dc_lower"] = high.rolling(20).max().shift(), low.rolling(20).min().shift()
    middle = lambda n: (high.rolling(n).max() + low.rolling(n).min()) / 2  # noqa: E731
    out["ichi_fast"], out["ichi_slow"] = middle(9), middle(26)
    out["ichi_a"] = ((out["ichi_fast"] + out["ichi_slow"]) / 2).shift(26)  # drawn 26 bars later, as is usual
    out["ichi_b"] = middle(52).shift(26)
    out["supertrend_up"], out["supertrend_down"] = supertrend(bars, true_range)
    typical = (high + low + close) / 3
    # VWAP: since the open on intraday bars, over the last 20 bars on daily ones.
    intraday = len(bars) > 1 and (bars.index[1:] - bars.index[:-1]).min() < pd.Timedelta(hours=12)
    if intraday:
        session = (bars.index.tz_convert(MARKET_TZ) if bars.index.tz else bars.index).date
        paid, shares = (typical * volume).groupby(session).cumsum(), volume.groupby(session).cumsum()
    else:
        paid, shares = (typical * volume).rolling(20).sum(), volume.rolling(20).sum()
    out["vwap"] = paid / shares.where(shares > 0)

    lowest, highest = low.rolling(14).min(), high.rolling(14).max()
    out["stoch_k"] = (100 * (close - lowest) / (highest - lowest).replace(0, np.nan)).rolling(3).mean()
    out["stoch_d"] = out["stoch_k"].rolling(3).mean()
    up, down = high.diff(), -low.diff()
    plus = 100 * _wilder(up.where((up > down) & (up > 0), 0.0)) / atr.replace(0, np.nan)
    minus = 100 * _wilder(down.where((down > up) & (down > 0), 0.0)) / atr.replace(0, np.nan)
    out["di_plus"], out["di_minus"] = plus, minus
    out["adx"] = _wilder((100 * (plus - minus).abs() / (plus + minus).replace(0, np.nan)).fillna(0.0))
    flow = typical * volume
    inflow = flow.where(typical.diff() > 0, 0.0).rolling(14).sum()
    outflow = flow.where(typical.diff() < 0, 0.0).rolling(14).sum()
    out["mfi"] = 100 * inflow / (inflow + outflow).replace(0, np.nan)
    out["obv"] = (np.sign(change).fillna(0.0) * volume).cumsum()
    return out


def supertrend(bars: pd.DataFrame, true_range: pd.Series, n: int = 10, width: float = 3.0):
    """(line while the trend is up, line while it is down): a trailing stop `width` average ranges away
    that only moves in the trend's direction, and switches side when a close crosses it."""
    close = bars["close"].to_numpy(dtype=float)
    middle = ((bars["high"] + bars["low"]) / 2).to_numpy(dtype=float)
    room = width * _wilder(true_range, n).to_numpy(dtype=float)
    rising, falling = np.full(len(close), np.nan), np.full(len(close), np.nan)
    up, floor, ceiling = True, -np.inf, np.inf
    for i in range(len(close)):
        if i:
            floor = max(middle[i] - room[i], floor) if close[i - 1] >= floor else middle[i] - room[i]
            ceiling = min(middle[i] + room[i], ceiling) if close[i - 1] <= ceiling else middle[i] + room[i]
            up = close[i] >= floor if up else close[i] > ceiling
        else:
            floor, ceiling = middle[i] - room[i], middle[i] + room[i]
        (rising if up else falling)[i] = floor if up else ceiling
    return rising, falling


def breadth(history: Dict[str, pd.DataFrame]) -> dict:
    """Market internals across the large-cap universe from a year of daily closes."""
    rows = []
    for symbol, frame in history.items():
        close = frame["close"].dropna()
        if len(close) < 2:
            continue
        last = close.iloc[-1]
        rows.append({"symbol": symbol, "name": NAMES.get(symbol, symbol), "price": float(last),
                     "change_pct": float(last / close.iloc[-2] - 1),
                     "above_50": bool(len(close) >= 50 and last > close.iloc[-50:].mean()),
                     "above_200": bool(len(close) >= 200 and last > close.iloc[-200:].mean()),
                     "high_52w": bool(last >= close.iloc[-252:].max()),
                     "low_52w": bool(last <= close.iloc[-252:].min())})
    if not rows:
        return {"count": 0}
    table = pd.DataFrame(rows)
    movers = table.sort_values("change_pct")
    as_records = lambda frame: frame[["symbol", "name", "price", "change_pct"]].to_dict("records")  # noqa: E731
    return {"count": len(table), "advancers": int((table.change_pct > 0).sum()),
            "decliners": int((table.change_pct < 0).sum()), "unchanged": int((table.change_pct == 0).sum()),
            "pct_above_50d": float(table.above_50.mean()), "pct_above_200d": float(table.above_200.mean()),
            "new_highs": int(table.high_52w.sum()), "new_lows": int(table.low_52w.sum()),
            "top_gainers": as_records(movers.tail(5).iloc[::-1]), "top_losers": as_records(movers.head(5))}


# The dashboard's periods, in trading days (YTD is measured from the calendar year).
PERIODS = {"1d": 1, "5d": 5, "1m": 21, "3m": 63, "6m": 126, "1y": 252, "5y": 1260}


def performance(history: Dict[str, pd.DataFrame]) -> Dict[str, dict]:
    """Returns over standard periods from daily closes, per symbol.

    Uses adjusted closes when present, so returns include dividends. YTD is
    measured from the last close of the previous calendar year.
    """
    out = {}
    for symbol, frame in history.items():
        column = "adj close" if "adj close" in frame.columns else "close"
        close = frame[column].dropna()
        if len(close) < 2:
            continue
        last = float(close.iloc[-1])
        row = {"symbol": symbol, "name": NAMES.get(symbol, symbol), "last": last,
               "as_of": close.index[-1].date().isoformat()}
        for key, days in PERIODS.items():
            row[key] = last / float(close.iloc[-1 - days]) - 1 if len(close) > days else None
        before_year = close[close.index.year < close.index[-1].year]
        row["ytd"] = last / float(before_year.iloc[-1]) - 1 if len(before_year) else None
        year = close.iloc[-252:]
        row["from_52w_high"] = last / float(year.max()) - 1
        row["volatility_30d"] = float(close.pct_change().iloc[-21:].std() * np.sqrt(252)) if len(close) > 21 else None
        row["above_200d"] = bool(last > close.iloc[-200:].mean()) if len(close) >= 200 else None
        out[symbol] = {k: (float(v) if isinstance(v, (float, np.floating)) else v) for k, v in row.items()}
    return out


# A short finance word list (inspired by the Loughran-McDonald dictionary).
# It scores headline wording, not market impact, and is labelled as such.
POSITIVE = {"beat", "beats", "surge", "surges", "soar", "soars", "jump", "jumps", "rally", "rallies", "gain",
            "gains", "record", "upgrade", "upgraded", "raise", "raises", "strong", "growth", "profit", "boost",
            "outperform", "bullish", "rebound", "rise", "rises", "tops", "wins", "approval", "expands"}
NEGATIVE = {"miss", "misses", "fall", "falls", "drop", "drops", "plunge", "plunges", "slump", "slumps", "cut",
            "cuts", "downgrade", "downgraded", "loss", "losses", "weak", "lawsuit", "probe", "recall", "warns",
            "warning", "bearish", "decline", "declines", "layoffs", "sinks", "tumbles", "fears", "risk", "crash"}


def headline_tone(title: str) -> dict:
    words = re.findall(r"[a-z]+", title.lower())
    pos, neg = sum(w in POSITIVE for w in words), sum(w in NEGATIVE for w in words)
    score = 0.0 if pos + neg == 0 else (pos - neg) / (pos + neg)
    return {"score": score, "label": "positive" if score > 0 else "negative" if score < 0 else "neutral"}


# ---------- the shared quote poller ----------

class QuoteHub:
    """Polls quotes for every dashboard symbol and pushes them to subscribers.

    One poller for the whole server: every 30 seconds while the US market
    is open, every 5 minutes otherwise (crypto and futures still move).
    """

    def __init__(self, source: LiveSource, symbols: List[str] = None, open_every: int = 30,
                 closed_every: int = 300):
        self.source, self.symbols = source, symbols or QUOTED
        self.open_every, self.closed_every = open_every, closed_every
        self.snapshot: Optional[dict] = None
        self.error: Optional[str] = None
        self._subscribers: List[asyncio.Queue] = []
        self._task: Optional[asyncio.Task] = None

    def refresh(self) -> dict:
        frames = self.source.daily(self.symbols, "5d")
        quotes = {s: q for s, q in ((s, quote_from(s, f)) for s, f in frames.items()) if q}
        self.snapshot = {"updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         "market": market_status(), "quotes": quotes, "source": "Yahoo Finance (delayed)"}
        self.error = None
        return self.snapshot

    async def _loop(self):
        while True:
            try:
                snapshot = await asyncio.to_thread(self.refresh)
                for queue in list(self._subscribers):
                    if queue.full():  # a slow browser only ever needs the newest snapshot
                        queue.get_nowait()
                    queue.put_nowait(snapshot)
            except Exception as exc:  # keep polling; the dashboard shows the error
                self.error = f"{type(exc).__name__}: {exc}"
                log.warning("quote refresh failed: %s", self.error)
            await asyncio.sleep(self.open_every if market_status()["open"] else self.closed_every)

    def ensure_running(self):
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._loop())

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=5)
        self._subscribers.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue):
        if queue in self._subscribers:
            self._subscribers.remove(queue)
