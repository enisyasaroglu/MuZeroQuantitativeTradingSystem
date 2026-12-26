"""Dashboard market data and alternative data: calculations, caching, the
shared quote poller and the API, against a fake provider (offline)."""

import json
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import pytest

from src.service.alternative import MACRO, macro_snapshot
from src.service.market import (QuoteHub, TTLCache, breadth, headline_tone, market_status, quote_from,
                                with_indicators)


def ohlcv(closes, start="2025-01-01"):
    index = pd.bdate_range(start, periods=len(closes))
    closes = np.asarray(closes, dtype=float)
    return pd.DataFrame({"open": closes, "high": closes * 1.01, "low": closes * 0.99, "close": closes,
                         "volume": 1e6}, index=index)


class FakeLive:
    def __init__(self):
        self.calls = {"daily": 0, "bars": 0, "intraday": 0, "headlines": 0}

    def daily(self, symbols, period):
        self.calls["daily"] += 1
        rng = np.random.default_rng(len(symbols))
        days = 260 if period == "1y" else 5
        return {s: ohlcv(100 * np.cumprod(1 + rng.normal(0, 0.01, days))) for s in symbols}

    def bars(self, symbol, period, interval):
        self.calls["bars"] += 1
        if symbol == "NOPE":
            return pd.DataFrame()
        if interval == "1d":
            return ohlcv(np.linspace(100, 130, 300))
        frame = ohlcv(np.linspace(100, 130, 600))  # bars around the clock, ending in a New York afternoon
        frame.index = pd.date_range(end="2026-11-17 20:55", periods=600, freq="5min", tz="UTC")
        return frame

    def intraday(self, symbols):
        self.calls["intraday"] += 1
        index = pd.date_range("2026-11-16 14:30", periods=3, freq="5min", tz="UTC")
        return {s: pd.Series([1.0, 2.0, 3.0], index=index) for s in symbols}

    def headlines(self, symbol):
        self.calls["headlines"] += 1
        return [{"title": "Apple beats estimates as iPhone sales surge", "link": "https://x", "published": None,
                 "source": "Yahoo Finance"},
                {"title": "Regulators open probe; shares fall", "link": "https://y", "published": None,
                 "source": "Yahoo Finance"}]


# ---------- calculations ----------

def test_quote_uses_the_last_complete_close():
    frame = ohlcv([100, 102, 105])
    frame.loc[frame.index[-1], "close"] = np.nan  # today's bar not complete yet
    quote = quote_from("SPY", frame)
    assert quote["price"] == 102 and quote["previous_close"] == 100
    assert quote["change_pct"] == pytest.approx(0.02)


def test_indicators_match_their_definitions():
    rng = np.random.default_rng(3)
    table = with_indicators(ohlcv(100 * np.cumprod(1 + rng.normal(0, 0.01, 300))))
    close = table["close"]
    assert table["sma20"].iloc[-1] == pytest.approx(close.iloc[-20:].mean())
    assert table["bb_upper"].iloc[-1] == pytest.approx(close.iloc[-20:].mean() + 2 * close.iloc[-20:].std())
    assert table["rsi"].dropna().between(0, 100).all()
    assert (table["macd_hist"] - (table["macd"] - table["macd_signal"])).abs().max() < 1e-12
    rising = with_indicators(ohlcv(np.linspace(100, 200, 100)))
    assert rising["rsi"].iloc[-1] > 99  # only gains


def wavy(days=300, seed=5):
    rng = np.random.default_rng(seed)
    bars = ohlcv(100 * np.cumprod(1 + rng.normal(0, 0.01, days)))
    bars["high"] = bars["close"] * (1 + rng.uniform(0, 0.02, days))
    bars["low"] = bars["close"] * (1 - rng.uniform(0, 0.02, days))
    bars["volume"] = rng.uniform(1e6, 2e6, days)
    return bars


def test_advanced_indicators_match_their_definitions():
    bars = wavy()
    last, high, low, close = with_indicators(bars).iloc[-1], bars["high"], bars["low"], bars["close"]
    assert last["dc_upper"] == high.iloc[-21:-1].max() and last["dc_lower"] == low.iloc[-21:-1].min()
    assert last["ichi_fast"] == (high.iloc[-9:].max() + low.iloc[-9:].min()) / 2
    assert last["ichi_b"] == (high.iloc[-78:-26].max() + low.iloc[-78:-26].min()) / 2
    typical, volume = (high + low + close).iloc[-20:] / 3, bars["volume"].iloc[-20:]
    assert last["vwap"] == pytest.approx((typical * volume).sum() / volume.sum())
    raw = [100 * (close.iloc[i] - low.iloc[i - 13:i + 1].min())
           / (high.iloc[i - 13:i + 1].max() - low.iloc[i - 13:i + 1].min()) for i in (297, 298, 299)]
    assert last["stoch_k"] == pytest.approx(np.mean(raw))
    assert last["obv"] == pytest.approx((np.sign(close.diff().fillna(0)) * bars["volume"]).sum())
    table = with_indicators(bars)
    for column in ("adx", "di_plus", "di_minus", "mfi", "stoch_k"):
        assert table[column].dropna().between(0, 100).all()


def test_indicators_never_use_later_bars():
    bars = wavy()
    pd.testing.assert_frame_equal(with_indicators(bars.iloc[:250]), with_indicators(bars).iloc[:250])


def test_trend_indicators_follow_a_trend_and_supertrend_switches_when_it_turns():
    table = with_indicators(ohlcv(np.r_[np.linspace(100, 200, 100), np.linspace(200, 120, 60)]))
    assert table["supertrend_up"].iloc[99] < table["close"].iloc[99] and np.isnan(table["supertrend_down"].iloc[99])
    assert table["supertrend_down"].iloc[-1] > table["close"].iloc[-1] and np.isnan(table["supertrend_up"].iloc[-1])
    assert table["di_plus"].iloc[99] > table["di_minus"].iloc[99] and table["adx"].iloc[99] > 25
    assert table["di_minus"].iloc[-1] > table["di_plus"].iloc[-1]


def test_intraday_vwap_starts_again_each_session():
    bars = pd.concat([wavy(10).set_axis(pd.date_range(f"2026-12-{day} 14:30", periods=10, freq="30min", tz="UTC"))
                      for day in (22, 23)])
    first = bars.iloc[10]
    assert with_indicators(bars)["vwap"].iloc[10] == pytest.approx((first["high"] + first["low"] + first["close"]) / 3)


def test_breadth_counts_the_market():
    history = {"UP": ohlcv(np.linspace(100, 200, 260)), "DOWN": ohlcv(np.linspace(200, 100, 260)),
               "FLAT": ohlcv([100.0] * 260)}
    result = breadth(history)
    assert (result["advancers"], result["decliners"], result["unchanged"]) == (1, 1, 1)
    assert result["pct_above_50d"] == pytest.approx(1 / 3)
    assert result["new_highs"] == 2 and result["new_lows"] == 2  # flat counts as both
    assert result["top_gainers"][0]["symbol"] == "UP" and result["top_losers"][0]["symbol"] == "DOWN"


def test_headline_tone_reads_the_wording():
    assert headline_tone("Nvidia beats estimates, shares surge to record")["label"] == "positive"
    assert headline_tone("Boeing shares plunge after recall and probe")["label"] == "negative"
    assert headline_tone("Fed meeting scheduled for Wednesday")["label"] == "neutral"


def test_market_hours():
    assert market_status(datetime(2026, 11, 16, 15, 0, tzinfo=timezone.utc))["open"]       # Monday 10:00 ET
    assert not market_status(datetime(2026, 11, 16, 22, 0, tzinfo=timezone.utc))["open"]   # after the close
    assert not market_status(datetime(2026, 11, 15, 15, 0, tzinfo=timezone.utc))["open"]   # Sunday
    assert not market_status(datetime(2026, 12, 25, 15, 47, tzinfo=timezone.utc))["open"]  # Christmas Day, a Friday
    assert market_status(datetime(2026, 12, 24, 17, 0, tzinfo=timezone.utc))["open"]       # Christmas Eve, noon ET
    assert not market_status(datetime(2026, 12, 24, 18, 30, tzinfo=timezone.utc))["open"]  # it closes at 13:00 ET


def test_cache_fetches_once_within_its_lifetime():
    cache, calls = TTLCache(), []
    fetch = lambda: calls.append(1) or len(calls)  # noqa: E731
    assert cache.get("k", 60, fetch) == 1 and cache.get("k", 60, fetch) == 1
    assert cache.get("k", 0, fetch) == 2


def test_hub_builds_snapshots_and_keeps_only_the_newest_for_slow_listeners():
    import asyncio

    hub = QuoteHub(FakeLive(), symbols=["SPY", "^VIX"])
    snapshot = hub.refresh()
    assert set(snapshot["quotes"]) == {"SPY", "^VIX"} and "market" in snapshot

    async def overflow():
        queue = hub.subscribe()
        for i in range(8):  # what the poller does for each new snapshot
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(i)
        return [queue.get_nowait() for _ in range(queue.qsize())]

    assert asyncio.run(overflow()) == [3, 4, 5, 6, 7]


def test_macro_snapshot_transforms_and_isolates_failures():
    def fetch(series_id, start, end):
        if series_id == "UMCSENT":
            raise ConnectionError("FRED unreachable")
        index = pd.date_range("2023-01-01", periods=36, freq="MS")
        base = 300.0 if series_id == "CPIAUCSL" else 4.0
        return pd.Series(base * 1.003 ** np.arange(36), index=index)

    rows = {r["id"]: r for r in macro_snapshot(fetch, date(2025, 12, 31))}
    assert len(rows) == len(MACRO)
    assert rows["CPIAUCSL"]["value"] == pytest.approx((1.003 ** 12 - 1) * 100)  # year-on-year
    assert rows["ICSA"]["value"] == pytest.approx(4.0 * 1.003 ** 35 / 1000)     # in thousands
    assert "error" in rows["UMCSENT"] and "value" in rows["DGS10"]
    assert rows["DGS10"]["history"] and rows["DGS10"]["change"] > 0


# ---------- API ----------

@pytest.fixture
def client(tmp_path):
    from fastapi.testclient import TestClient

    from src.service.api import create_app
    from src.service.config import Settings
    from src.service.store import Store

    live = FakeLive()
    fred = lambda series_id, start, end: pd.Series([1.0, 2.0], index=pd.to_datetime(["2025-01-01", "2025-02-01"]))  # noqa
    store = Store(f"sqlite:///{tmp_path / 'm.db'}")
    app = create_app(store, Settings(database_url="unused"), research_root=str(tmp_path), ui_dir=str(tmp_path),
                     live=live, fred=fred)
    offline = create_app(store, Settings(database_url="unused"), research_root=str(tmp_path), ui_dir=str(tmp_path))
    return TestClient(app), TestClient(offline), live


def test_market_endpoints(client):
    http, offline, live = client
    snapshot = http.get("/api/market/snapshot").json()
    assert "^GSPC" in snapshot["quotes"] and "AAPL" in snapshot["quotes"]
    assert snapshot["groups"]["sectors"][0] == "XLK" and snapshot["error"] is None

    daily = http.get("/api/market/history/aapl?range=1y").json()
    assert daily["symbol"] == "AAPL" and len(daily["bars"]) == 252
    assert isinstance(daily["bars"][-1]["time"], str) and daily["bars"][-1]["sma200"] is not None
    intraday = http.get("/api/market/history/SPY?range=1d").json()
    assert isinstance(intraday["bars"][0]["time"], int)
    # One New York session is shown, with every average already warmed up on its first bar.
    days = {pd.Timestamp(b["time"], unit="s", tz="UTC").tz_convert("America/New_York").date() for b in intraday["bars"]}
    assert len(days) == 1 and intraday["bars"][0]["sma200"] is not None
    http.get("/api/market/history/aapl?range=1y")
    assert live.calls["bars"] == 2  # the second 1y request came from the cache
    assert http.get("/api/market/history/SPY?range=7y").status_code == 422
    ytd = http.get("/api/market/history/aapl?range=ytd").json()["bars"]
    assert ytd and {b["time"][:4] for b in ytd} == {daily["bars"][-1]["time"][:4]}  # only the latest year
    assert ytd[0]["sma200"] is not None  # indicators come from the longer history
    assert len(http.get("/api/market/history/aapl?range=3mo").json()["bars"]) == 63
    assert http.get("/api/market/history/NOPE").status_code == 404
    assert http.get("/api/market/history/bad$sym").status_code == 422

    assert http.get("/api/market/breadth").json()["count"] > 90
    assert len(http.get("/api/market/intraday").json()["^GSPC"]) == 3
    news = http.get("/api/alt/news?symbol=AAPL").json()
    assert [n["tone"]["label"] for n in news] == ["positive", "negative"]
    macro = http.get("/api/alt/macro").json()
    assert {m["id"] for m in macro} == {s.id for s in MACRO}

    assert offline.get("/api/market/snapshot").status_code == 503
    assert offline.get("/api/alt/macro").status_code == 503


def test_market_stream_pushes_snapshots(client):
    http, _, _ = client
    http.get("/api/market/snapshot")  # warm the hub so the stream starts with data
    with http.stream("GET", "/api/market/stream") as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        for line in response.iter_lines():
            if line.startswith("data: "):
                event = json.loads(line[len("data: "):])
                break
    assert "^VIX" in event["quotes"] and event["groups"]["indices"][0] == "^GSPC"


def test_period_returns_use_adjusted_closes_and_the_calendar_year():
    from src.service.market import performance

    index = pd.bdate_range("2025-06-02", "2026-03-31")
    close = pd.Series(np.linspace(100, 150, len(index)), index=index)
    frame = pd.DataFrame({"close": close, "adj close": close * 1.02})
    row = performance({"SPY": frame})["SPY"]
    last_2025 = close[close.index.year == 2025].iloc[-1]
    assert row["ytd"] == pytest.approx(150 / last_2025 - 1)          # same ratio for adjusted closes
    assert row["1m"] == pytest.approx(close.iloc[-1] / close.iloc[-22] - 1)
    assert row["1d"] == pytest.approx(close.iloc[-1] / close.iloc[-2] - 1)
    assert row["5d"] == pytest.approx(close.iloc[-1] / close.iloc[-6] - 1)
    assert row["1y"] is None and row["5y"] is None                   # less history than that
    assert row["from_52w_high"] == pytest.approx(0.0) and row["above_200d"] is True
    assert performance({"X": frame.iloc[:1]}) == {}


def test_api_period_returns(client):
    client, offline, _ = client
    assert offline.get("/api/market/performance").status_code == 503
    body = client.get("/api/market/performance", params={"symbols": "spy, qqq"}).json()
    assert set(body) == {"SPY", "QQQ"} and "ytd" in body["SPY"]
    assert client.get("/api/market/performance", params={"symbols": "bad symbol!"}).status_code == 422
    assert "^GSPC" in client.get("/api/market/performance").json()
