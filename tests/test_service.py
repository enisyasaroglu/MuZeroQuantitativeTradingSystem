"""Tests for the daily trading service: data checks, strategies, risk,
orders, the daily run (idempotency, isolation, live == backfill) and the API.
All offline: a fake market feed and a temporary SQLite database."""

from dataclasses import replace
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import pytest

from src.service.config import RiskLimits, Settings
from src.service.daily import backfill, run_daily
from src.service.market_data import DataError, PriceHistory, clean_history, last_finished_session
from src.service.rebalance import plan_orders
from src.service.risk import RiskState, apply_risk
from src.service.store import Store
from src.service.strategies import EqualWeight, MomentumTopK, RiskParity

TICKERS = ("SPY", "EFA", "EEM", "IEF", "TLT", "GLD")


def synthetic_prices(days=420, seed=0, crash_at=None):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2024-01-01", periods=days)
    returns = rng.normal(0.0003, 0.01, size=(days, len(TICKERS)))
    if crash_at is not None:
        returns[crash_at:crash_at + 5] = -0.06  # every asset falls ~27% in a week
    adjusted = pd.DataFrame(100 * np.exp(np.cumsum(returns, axis=0)), index=index, columns=TICKERS)
    return PriceHistory(adjusted=adjusted, close=adjusted * 1.01)  # raw close differs from adjusted


class FakeMarket:
    def __init__(self, history):
        self.full = history
        self.calls = 0

    def history(self, tickers, start, end):
        self.calls += 1
        rows = slice(pd.Timestamp(start), pd.Timestamp(end))
        return PriceHistory(self.full.adjusted.loc[rows, list(tickers)], self.full.close.loc[rows, list(tickers)])


def after_close(day):
    """22:00 UTC on `day`: after the 16:15 New York cutoff, in winter and summer."""
    return datetime(day.year, day.month, day.day, 22, 0, tzinfo=timezone.utc)


@pytest.fixture
def settings(tmp_path):
    return Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS)


# ---------- market data ----------

def test_session_cutoff_respects_the_close_and_weekends():
    friday = date(2026, 11, 13)
    assert last_finished_session(datetime(2026, 11, 13, 20, 0, tzinfo=timezone.utc)) == date(2026, 11, 12)
    assert last_finished_session(datetime(2026, 11, 13, 21, 30, tzinfo=timezone.utc)) == friday
    assert last_finished_session(datetime(2026, 11, 15, 12, 0, tzinfo=timezone.utc)) == friday  # Sunday


def test_incomplete_and_future_bars_are_never_used():
    history = synthetic_prices(30)
    close = history.close.copy()
    close.iloc[-1, 0] = np.nan  # last bar exists but one close is missing
    cutoff = history.close.index[-1].date()
    cleaned = clean_history(PriceHistory(history.adjusted, close), TICKERS, cutoff)
    assert cleaned.last_date == history.close.index[-2].date()

    earlier = history.close.index[-5].date()
    assert clean_history(history, TICKERS, earlier).last_date == earlier


def test_bad_data_is_refused():
    history = synthetic_prices(30)
    cutoff = history.close.index[-1].date()
    with pytest.raises(DataError, match="No prices"):
        clean_history(PriceHistory(history.adjusted.drop(columns="GLD"), history.close), TICKERS, cutoff)
    with pytest.raises(DataError, match="stale"):
        clean_history(history, TICKERS, date(2025, 6, 1))
    negative = history.close.copy()
    negative.iloc[3, 2] = -1.0
    with pytest.raises(DataError, match="Non-positive"):
        clean_history(PriceHistory(history.adjusted, negative), TICKERS, cutoff)


# ---------- strategies ----------

@pytest.mark.parametrize("strategy", [EqualWeight(), RiskParity(), MomentumTopK(k=3)])
def test_strategies_return_valid_long_only_weights(strategy):
    weights = strategy.target_weights(synthetic_prices(200).adjusted)
    assert list(weights.index) == list(TICKERS)
    assert (weights >= 0).all() and weights.sum() <= 1 + 1e-9


def test_momentum_holds_the_best_assets_and_cash_for_losers():
    index = pd.bdate_range("2024-01-01", periods=130)
    trend = np.linspace(0, 1, 130)[:, None]
    prices = pd.DataFrame(100 * np.exp(trend * np.array([[0.3, 0.2, -0.1, -0.2, 0.1, -0.3]])),
                          index=index, columns=TICKERS)
    weights = MomentumTopK(k=3).target_weights(prices)
    assert weights[["SPY", "EFA", "TLT"]].tolist() == pytest.approx([1 / 3] * 3)
    falling = MomentumTopK(k=3).target_weights(prices[["EEM", "IEF", "GLD"]])
    assert falling.sum() == 0.0  # everything is falling: all cash


def test_risk_parity_gives_calmer_assets_more_weight():
    prices = synthetic_prices(200).adjusted.copy()
    noisy = prices["EEM"].pct_change().fillna(0) * 4
    prices["EEM"] = 100 * (1 + noisy).cumprod()
    weights = RiskParity().target_weights(prices)
    assert weights["EEM"] == weights.min()


# ---------- risk ----------

LIMITS = RiskLimits(max_weight=0.4, max_gross_exposure=1.0, max_drawdown=0.15, max_daily_loss=0.04)
CALM = RiskState(equity=100.0, peak_equity=100.0, previous_equity=100.0, kill_switch=False)


def test_risk_caps_weights_and_exposure():
    decision = apply_risk(pd.Series({"SPY": 0.9, "TLT": 0.3}), CALM, LIMITS)
    assert decision.weights["SPY"] == pytest.approx(0.4)
    assert decision.weights.sum() <= 1.0
    assert [e.rule for e in decision.events] == ["max_weight"]
    decision = apply_risk(pd.Series(0.4, index=list("ABC")), CALM, LIMITS)
    assert decision.weights.sum() == pytest.approx(1.0)
    assert decision.events[-1].rule == "max_gross_exposure"


def test_drawdown_engages_kill_switch_and_daily_loss_freezes():
    crashed = replace(CALM, equity=84.0, previous_equity=90.0)
    decision = apply_risk(pd.Series({"SPY": 0.4}), crashed, LIMITS)
    assert decision.engage_kill_switch and decision.weights.sum() == 0.0

    bad_day = replace(CALM, equity=95.0, previous_equity=99.5)
    decision = apply_risk(pd.Series({"SPY": 0.4}), bad_day, LIMITS)
    assert decision.weights is None and decision.events[0].rule == "max_daily_loss"

    engaged = replace(CALM, kill_switch=True)
    assert apply_risk(pd.Series({"SPY": 0.4}), engaged, LIMITS).weights.sum() == 0.0


def test_invalid_targets_are_not_traded():
    decision = apply_risk(pd.Series({"SPY": -0.2, "TLT": 0.5}), CALM, LIMITS)
    assert decision.weights is None and decision.events[0].rule == "invalid_targets"


# ---------- orders ----------

def test_orders_sell_first_skip_dust_and_close_fully():
    prices = pd.Series({"SPY": 100.0, "TLT": 50.0, "GLD": 200.0})
    weights = pd.Series({"SPY": 0.5, "TLT": 0.0, "GLD": 0.2})
    positions = {"SPY": 4.999, "TLT": 10.0, "GLD": 0.0}
    orders = plan_orders("p", "2026-01-02", weights, positions, prices, equity=1000.0,
                         cost_rate=0.0, min_trade_value=25.0)
    assert [(o.symbol, o.side.value) for o in orders] == [("TLT", "sell"), ("GLD", "buy")]
    assert orders[0].quantity == pytest.approx(10.0)  # closed fully
    # SPY's 0.1-cent difference is below the minimum trade and is skipped


# ---------- the daily run ----------

def test_daily_run_trades_once_and_is_idempotent(settings):
    market = FakeMarket(synthetic_prices())
    store = Store(settings.database_url)
    day = market.full.close.index[-1].date()

    first = run_daily(store, settings, market, now=after_close(day))
    assert {r.status for r in first} == {"completed"} and len(first) == 3
    again = run_daily(store, settings, market, now=after_close(day))
    assert {r.status for r in again} == {"skipped"}
    assert market.calls == 1  # nothing to do, so no download either

    for name in settings.strategies:
        state = store.state(name)
        assert state.date == day.isoformat()
        assert state.cash >= 0
        assert state.equity == pytest.approx(settings.initial_cash, rel=0.01)  # only costs paid
        assert len(store.equity_curve(name)) == 1


def test_backfill_equals_running_live_every_day(settings, tmp_path):
    market = FakeMarket(synthetic_prices(300))
    days = market.full.close.index[-15:]

    backfilled = Store(settings.database_url)
    backfill(backfilled, settings, market, days[0].date(), now=after_close(days[-1].date()))

    live_settings = replace(settings, database_url=f"sqlite:///{tmp_path / 'live.db'}")
    live = Store(live_settings.database_url)
    for stamp in days:
        run_daily(live, live_settings, market, now=after_close(stamp.date()))

    for name in settings.strategies:
        a = pd.DataFrame(backfilled.equity_curve(name)).drop(columns="source")
        b = pd.DataFrame(live.equity_curve(name)).drop(columns="source")
        assert len(a) == 15
        pd.testing.assert_frame_equal(a, b)
        assert set(pd.DataFrame(backfilled.equity_curve(name))["source"]) == {"backfill"}


def test_a_crash_engages_the_kill_switch_and_it_stays_engaged(settings):
    market = FakeMarket(synthetic_prices(330, crash_at=310))
    store = Store(settings.database_url)
    backfill(store, settings, market, market.full.close.index[300].date(),
             now=after_close(market.full.close.index[-1].date()))

    portfolio = store.portfolio("equal_weight")
    assert portfolio["kill_switch"] and "drawdown" in portfolio["kill_reason"]
    assert store.latest_positions("equal_weight") == []  # all cash, even after the market recovers
    assert any(e["rule"] == "max_drawdown" for e in store.recent_risk_events("equal_weight"))
    curve = pd.DataFrame(store.equity_curve("equal_weight"))
    assert curve["drawdown"].max() < 0.30  # the switch stopped the bleeding part-way through the crash


def test_one_failing_portfolio_does_not_stop_the_others(settings):
    # 100 days of prices: enough for equal weight and risk parity, too few for momentum (127).
    market = FakeMarket(synthetic_prices(100))
    store = Store(settings.database_url)
    short = replace(settings, history_days=60)
    results = {r.portfolio_id: r for r in
               run_daily(store, short, market, now=after_close(market.full.close.index[-1].date()))}
    assert results["equal_weight"].status == "completed"
    assert results["risk_parity"].status == "completed"
    assert results["momentum_top3"].status == "failed"
    assert any(r["status"] == "failed" and r["portfolio_id"] == "momentum_top3" for r in store.recent_runs())


def test_changing_a_portfolios_settings_is_refused(settings):
    market = FakeMarket(synthetic_prices())
    store = Store(settings.database_url)
    run_daily(store, settings, market, now=after_close(market.full.close.index[-1].date()))
    with pytest.raises(ValueError, match="different settings"):
        run_daily(store, replace(settings, fee_rate=0.0), market,
                  now=after_close(market.full.close.index[-1].date()))


def test_settings_from_environment():
    s = Settings.from_env({"TRADING_STRATEGIES": "equal_weight, risk_parity", "TRADING_MAX_DRAWDOWN": "0.1",
                           "TRADING_DATABASE_URL": "sqlite:///x.db", "TRADING_API_TOKEN": "t"})
    assert s.strategies == ("equal_weight", "risk_parity")
    assert s.risk.max_drawdown == 0.1 and s.database_url == "sqlite:///x.db" and s.api_token == "t"
    assert Settings.from_env({}).api_token is None


# ---------- API ----------

def test_api_reports_portfolios_and_protects_the_kill_switch(settings):
    from fastapi.testclient import TestClient

    from src.service.api import create_app

    market = FakeMarket(synthetic_prices())
    store = Store(settings.database_url)
    backfill(store, settings, market, market.full.close.index[-20].date(),
             now=after_close(market.full.close.index[-1].date()))

    closed = TestClient(create_app(store, settings))
    body = closed.get("/api/portfolios").json()
    assert {p["portfolio_id"] for p in body} == set(settings.strategies)
    assert all(p["days"] == 20 and "sharpe" in p for p in body)
    assert len(closed.get("/api/portfolios/equal_weight/equity").json()) == 20
    assert len(closed.get("/api/portfolios/equal_weight/positions").json()) == len(TICKERS)
    assert closed.get("/api/portfolios/nope/equity").status_code == 404
    assert closed.get("/health").json()["database"] is True
    assert "Trading Desk" in closed.get("/").text
    request = {"engaged": True, "reason": "manual review"}
    assert closed.post("/api/portfolios/equal_weight/kill-switch", json=request).status_code == 403

    client = TestClient(create_app(store, replace(settings, api_token="secret")))
    url = "/api/portfolios/equal_weight/kill-switch"
    assert client.post(url, json=request).status_code == 401
    assert client.post(url, json=request, headers={"Authorization": "Bearer wrong"}).status_code == 401
    response = client.post(url, json=request, headers={"Authorization": "Bearer secret"})
    assert response.status_code == 200 and response.json()["kill_switch"] is True
    assert store.portfolio("equal_weight")["kill_reason"] == "manual review"
