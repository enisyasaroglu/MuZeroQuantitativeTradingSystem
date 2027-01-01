"""Tests for the daily trading service: data checks, strategies, risk rules,
orders, the daily run (idempotency, isolation, live == backfill == backtest),
analytics, the price cache and the API. All offline: a fake market feed and
temporary SQLite databases."""

import json
from dataclasses import replace
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import pytest

from src.service.config import PortfolioConfig, RiskLimits, Settings
from src.service.daily import backfill, run_daily, trade_portfolio_day
from src.service.exchange_calendar import is_session
from src.service.market_data import DataError, PriceHistory, clean_history, last_finished_session
from src.service.rebalance import plan_orders
from src.service.risk import RiskContext, RiskState, apply_risk, stop_loss_checks
from src.service.store import SchemaMismatch, Store
from src.service.strategies import EqualWeight, Momentum, RiskParity

TICKERS = ("SPY", "EFA", "EEM", "IEF", "TLT", "GLD")
CLASSES = {"SPY": "equity", "EFA": "equity", "EEM": "equity", "IEF": "bond", "TLT": "bond", "GLD": "commodity"}
DEFAULTS = {"muzero", "equal_weight", "risk_parity", "momentum_top3", "momentum_managed"}


def nyse_sessions(start, count):
    """`count` NYSE sessions from `start`: weekdays without exchange holidays, like real data."""
    days = pd.bdate_range(start, periods=count * 2)
    return pd.DatetimeIndex([d for d in days if is_session(d.date())][:count])


def synthetic_prices(days=420, seed=0, crash_at=None):
    rng = np.random.default_rng(seed)
    index = nyse_sessions("2024-01-01", days)
    returns = rng.normal(0.0003, 0.01, size=(days, len(TICKERS)))
    if crash_at is not None:
        returns[crash_at:crash_at + 5] = -0.06  # every asset falls ~27% in a week
    adjusted = pd.DataFrame(100 * np.exp(np.cumsum(returns, axis=0)), index=index, columns=TICKERS)
    close = adjusted * 1.01  # raw close differs from adjusted
    opens = close * np.exp(rng.normal(0, 0.003, size=close.shape))
    spread = np.abs(rng.normal(0, 0.005, size=close.shape))
    bars = {"open": opens, "high": np.maximum(opens, close) * (1 + spread),
            "low": np.minimum(opens, close) * (1 - spread),
            "volume": pd.DataFrame(rng.integers(1_000_000, 5_000_000, size=close.shape).astype(float),
                                   index=index, columns=TICKERS)}
    return PriceHistory(adjusted=adjusted, close=close, bars=bars)


class FakeMarket:
    def __init__(self, history):
        self.full = history
        self.calls = 0

    def history(self, tickers, start, end):
        self.calls += 1
        rows = slice(pd.Timestamp(start), pd.Timestamp(end))
        part = self.full.select(tickers)
        return PriceHistory(part.adjusted.loc[rows], part.close.loc[rows],
                            {k: v.loc[rows] for k, v in part.bars.items()})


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
    empty_column = history.close.copy()
    empty_column["GLD"] = np.nan
    with pytest.raises(DataError, match="No prices"):
        clean_history(PriceHistory(history.adjusted, empty_column), TICKERS, cutoff)
    with pytest.raises(DataError, match="stale"):
        clean_history(history, TICKERS, date(2025, 6, 1))
    negative = history.close.copy()
    negative.iloc[3, 2] = -1.0
    with pytest.raises(DataError, match="Non-positive"):
        clean_history(PriceHistory(history.adjusted, negative), TICKERS, cutoff)


# ---------- strategies ----------

@pytest.mark.parametrize("strategy", [EqualWeight(), RiskParity(), Momentum(k=3)])
def test_strategies_return_valid_long_only_weights(strategy):
    weights = strategy.target_weights(synthetic_prices(200).adjusted)
    assert list(weights.index) == list(TICKERS)
    assert (weights >= 0).all() and weights.sum() <= 1 + 1e-9


def test_momentum_holds_the_best_assets_and_cash_for_losers():
    index = pd.bdate_range("2024-01-01", periods=130)
    trend = np.linspace(0, 1, 130)[:, None]
    prices = pd.DataFrame(100 * np.exp(trend * np.array([[0.3, 0.2, -0.1, -0.2, 0.1, -0.3]])),
                          index=index, columns=TICKERS)
    weights = Momentum(k=3).target_weights(prices)
    assert weights[["SPY", "EFA", "TLT"]].tolist() == pytest.approx([1 / 3] * 3)
    falling = Momentum(k=3).target_weights(prices[["EEM", "IEF", "GLD"]])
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
    assert decision.engage_kill_switch and decision.forced and decision.weights.sum() == 0.0

    bad_day = replace(CALM, equity=95.0, previous_equity=99.5)
    decision = apply_risk(pd.Series({"SPY": 0.4}), bad_day, LIMITS)
    assert decision.weights is None and decision.events[0].rule == "max_daily_loss"

    engaged = replace(CALM, kill_switch=True)
    assert apply_risk(pd.Series({"SPY": 0.4}), engaged, LIMITS).weights.sum() == 0.0


def test_invalid_targets_are_not_traded():
    decision = apply_risk(pd.Series({"SPY": -0.2, "TLT": 0.5}), CALM, LIMITS)
    assert decision.weights is None and decision.events[0].rule == "invalid_targets"


def test_class_limits_scale_a_whole_asset_class():
    limits = replace(LIMITS, class_limits={"equity": 0.5})
    targets = pd.Series({"SPY": 0.3, "EFA": 0.3, "EEM": 0.2, "TLT": 0.2})
    decision = apply_risk(targets, CALM, limits, RiskContext(asset_classes=CLASSES))
    equity = decision.weights[["SPY", "EFA", "EEM"]]
    assert equity.sum() == pytest.approx(0.5)
    assert equity["SPY"] / equity["EEM"] == pytest.approx(1.5)  # proportions kept
    assert decision.weights["TLT"] == pytest.approx(0.2)
    assert any(e.rule == "class_limit" for e in decision.events)


def test_volatility_target_scales_down_but_never_up():
    cov = pd.DataFrame(np.diag([0.02 ** 2, 0.005 ** 2]), index=["SPY", "TLT"], columns=["SPY", "TLT"])
    limits = replace(LIMITS, max_weight=1.0, target_volatility=0.10)
    risky = apply_risk(pd.Series({"SPY": 1.0, "TLT": 0.0}), CALM, limits, RiskContext(covariance=cov))
    # SPY alone: 2% a day, ~31.7% a year -> scaled to 10%
    assert risky.weights["SPY"] == pytest.approx(0.10 / (0.02 * np.sqrt(252)))
    calm = apply_risk(pd.Series({"SPY": 0.0, "TLT": 1.0}), CALM, limits, RiskContext(covariance=cov))
    assert calm.weights["TLT"] == pytest.approx(1.0)  # 7.9% expected volatility: untouched


def test_stops_sell_and_keep_assets_out_while_cooling_down():
    context = RiskContext(stop_triggers={"SPY": "fell 12%"}, cooling_down={"SPY", "EFA"})
    decision = apply_risk(pd.Series({"SPY": 0.3, "EFA": 0.3, "TLT": 0.3}), CALM, LIMITS, context)
    assert decision.weights["SPY"] == 0 and decision.weights["EFA"] == 0 and decision.weights["TLT"] == 0.3
    assert decision.forced
    assert [(e.rule, e.symbol) for e in decision.events[:2]] == [("stop_loss", "SPY"), ("stop_cooldown", "EFA")]


def test_a_daily_loss_freeze_still_lets_stops_sell():
    bad_day = replace(CALM, equity=95.0, previous_equity=99.5)
    context = RiskContext(stop_triggers={"SPY": "fell 9%"}, current_weights={"SPY": 0.3, "TLT": 0.5})
    decision = apply_risk(pd.Series({"SPY": 0.4, "TLT": 0.2, "GLD": 0.3}), bad_day, LIMITS, context)
    assert decision.forced
    assert decision.weights.to_dict() == {"SPY": 0.0, "TLT": 0.5, "GLD": 0.0}  # everything else frozen
    assert [e.rule for e in decision.events] == ["max_daily_loss", "stop_loss"]


def test_trailing_stop_measures_the_fall_from_the_high_since_purchase():
    index = pd.bdate_range("2024-01-01", periods=6)
    prices = pd.DataFrame({"SPY": [100, 120, 110, 130, 125, 116], "TLT": [100] * 6}, index=index, dtype=float)
    since = index[1].date().isoformat()
    triggers = stop_loss_checks(prices, {"SPY": since, "TLT": since}, stop_loss=0.10)
    assert list(triggers) == ["SPY"]  # 116 is 10.8% below the 130 high
    assert stop_loss_checks(prices, {"SPY": since}, stop_loss=0.15) == {}


# ---------- orders ----------

def test_orders_sell_first_skip_dust_and_close_fully():
    prices = pd.Series({"SPY": 100.0, "TLT": 50.0, "GLD": 200.0})
    weights = pd.Series({"SPY": 0.5, "TLT": 0.0, "GLD": 0.2})
    positions = {"SPY": 4.999, "TLT": 10.0, "GLD": 0.0}
    orders = plan_orders("p", "2026-01-02", weights, positions, prices, equity=1000.0,
                         cost_rate=0.0, min_trade_value=25.0)
    assert [(o.symbol, o.side.value) for o in orders] == [("TLT", "sell"), ("GLD", "buy")]
    assert orders[0].quantity == pytest.approx(10.0)  # closed fully


# ---------- configuration ----------

def test_portfolio_config_round_trips_and_validates():
    config = PortfolioConfig("momentum_top3", risk=RiskLimits(class_limits={"equity": 0.6}, stop_loss=0.1))
    assert PortfolioConfig.from_dict(json.loads(json.dumps(config.to_dict()))) == config
    with pytest.raises(ValueError):
        PortfolioConfig("no_such_strategy").validate()
    with pytest.raises(ValueError):
        RiskLimits(max_gross_exposure=1.5).validate()  # no leverage
    with pytest.raises(ValueError):
        RiskLimits(stop_loss=1.2).validate()


def test_settings_from_environment():
    s = Settings.from_env({"TRADING_STRATEGIES": "equal_weight, risk_parity",
                           "TRADING_DATABASE_URL": "sqlite:///x.db", "TRADING_API_TOKEN": "t"})
    assert s.strategies == ("equal_weight", "risk_parity")
    assert s.database_url == "sqlite:///x.db" and s.api_token == "t"
    assert set(s.default_portfolios()) == {"equal_weight", "risk_parity"}
    assert Settings.from_env({}).api_token is None


def test_an_old_database_is_refused(tmp_path):
    import sqlalchemy as sa

    url = f"sqlite:///{tmp_path / 'old.db'}"
    with sa.create_engine(url).begin() as conn:
        conn.execute(sa.text("CREATE TABLE portfolios (portfolio_id TEXT)"))
    with pytest.raises(SchemaMismatch):
        Store(url)


# ---------- the daily run ----------

def test_daily_run_trades_once_and_is_idempotent(settings):
    market = FakeMarket(synthetic_prices())
    store = Store(settings.database_url)
    day = market.full.close.index[-1].date()

    first = run_daily(store, settings, market, now=after_close(day))
    assert {r.portfolio_id for r in first} == DEFAULTS
    assert {r.status for r in first} == {"completed"}
    again = run_daily(store, settings, market, now=after_close(day))
    assert {r.status for r in again} == {"skipped"}
    assert market.calls == 1  # nothing to do, so no download either

    for name in DEFAULTS:
        state = store.state(name)
        assert state.date == day.isoformat()
        assert state.cash >= 0
        assert state.equity == pytest.approx(settings.initial_cash, rel=0.01)  # only costs paid
    adjusted, _ = store.load_prices(TICKERS, "2000-01-01", day.isoformat())
    assert adjusted.index[-1].date() == day and not adjusted.isna().any().any()  # prices cached


def test_backfill_equals_running_live_every_day(settings, tmp_path):
    market = FakeMarket(synthetic_prices(300))
    days = market.full.close.index[-15:]

    backfilled = Store(settings.database_url)
    backfill(backfilled, settings, market, days[0].date(), now=after_close(days[-1].date()))

    live = Store(f"sqlite:///{tmp_path / 'live.db'}")
    for stamp in days:
        run_daily(live, settings, market, now=after_close(stamp.date()))

    for name in DEFAULTS:
        a = pd.DataFrame(backfilled.equity_curve(name)).drop(columns="source")
        b = pd.DataFrame(live.equity_curve(name)).drop(columns="source")
        assert len(a) == 15
        pd.testing.assert_frame_equal(a, b)
        assert set(pd.DataFrame(backfilled.equity_curve(name))["source"]) == {"backfill"}


def test_a_backtest_reproduces_the_ledger_of_a_backfill(settings):
    from src.service.backtest import run_backtest

    market = FakeMarket(synthetic_prices(330))
    store = Store(settings.database_url)
    days = market.full.close.index[-30:]
    backfill(store, settings, market, days[0].date(), now=after_close(days[-1].date()))

    config = store.portfolio_config("momentum_managed")
    result = run_backtest(config, days[0].date(), days[-1].date(), store, market_data=None)  # cache only
    live = [row["equity"] for row in store.equity_curve("momentum_managed")]
    assert [row["equity"] for row in result["curve"]] == pytest.approx(live, rel=1e-12)
    assert result["summary"]["days"] == 30 and "sharpe" in result["summary"]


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
    managed = {e["rule"] for e in store.recent_risk_events("momentum_managed", limit=1000)}
    assert "stop_loss" in managed  # the stop fired before the drawdown limit


def test_rebalance_band_skips_small_rebalances(settings):
    market = FakeMarket(synthetic_prices(300))
    store = Store(settings.database_url)
    store.create_portfolio("banded", PortfolioConfig("equal_weight", tickers=TICKERS,
                                                     risk=RiskLimits(rebalance_band=0.05)))
    days = market.full.close.index[-10:]
    backfill(store, settings, market, days[0].date(), now=after_close(days[-1].date()))
    order_days = {o["date"] for o in store.recent_orders("banded", 1000)}
    assert order_days == {days[0].date().isoformat()}  # only the first allocation
    assert any(e["rule"] == "rebalance_band" for e in store.recent_risk_events("banded"))
    assert len({o["date"] for o in store.recent_orders("equal_weight", 1000)}) > 1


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


def test_environment_never_overwrites_a_stored_portfolio(settings):
    market = FakeMarket(synthetic_prices())
    store = Store(settings.database_url)
    run_daily(store, settings, market, now=after_close(market.full.close.index[-2].date()))
    run_daily(store, replace(settings, fee_rate=0.0), market, now=after_close(market.full.close.index[-1].date()))
    assert store.portfolio_config("equal_weight").fee_rate == 0.001


def test_paused_portfolios_are_not_traded(settings):
    market = FakeMarket(synthetic_prices())
    store = Store(settings.database_url)
    store.ensure_defaults(settings.default_portfolios())
    store.set_active("risk_parity", False, "testing")
    results = run_daily(store, settings, market, now=after_close(market.full.close.index[-1].date()))
    assert "risk_parity" not in {r.portfolio_id for r in results}
    assert store.state("risk_parity").date is None


# ---------- analytics ----------

def test_risk_analytics_on_known_numbers():
    from src.service.analytics import expected_risk, realised_risk

    rng = np.random.default_rng(1)
    days = pd.bdate_range("2025-01-01", periods=120)
    bench = pd.Series(100 * np.cumprod(1 + rng.normal(0, 0.01, 120)), index=days)
    portfolio = 1000 * (1 + 2 * bench.pct_change().fillna(0)).cumprod()  # twice the benchmark's moves
    curve = [{"date": d.date().isoformat(), "equity": float(v), "drawdown": 0.0} for d, v in portfolio.items()]
    realised = realised_risk(curve, bench)
    assert realised["beta"] == pytest.approx(2.0, rel=1e-6)
    assert realised["cvar_95"] >= realised["var_95"] > 0
    assert "alpha" not in realised_risk(curve, bench, pd.Series(0.0, index=days))  # under a year of days

    prices = pd.DataFrame({"SPY": bench, "TLT": 100 * np.cumprod(1 + rng.normal(0, 0.005, 120))}, index=days)
    expected = expected_risk({"SPY": 0.6, "TLT": 0.3}, prices, CLASSES, equity=1000.0)
    assert sum(expected["risk_contribution"].values()) == pytest.approx(1.0)
    assert expected["exposure_by_class"] == pytest.approx({"equity": 0.6, "bond": 0.3})
    assert expected["cash_weight"] == pytest.approx(0.1)


def test_alpha_is_the_return_above_cash_that_beta_does_not_explain():
    from src.service.analytics import realised_risk

    rng = np.random.default_rng(1)
    days = pd.bdate_range("2020-01-01", periods=1501)
    cash = pd.Series(0.03 / 252, index=days)
    market = rng.normal(0.0004, 0.01, 1501)
    bench = pd.Series(100 * np.cumprod(1 + market), index=days)

    def measure(alpha, noise):
        own = cash + 0.5 * (market - cash) + alpha / 252 + noise
        curve = [{"date": d.date().isoformat(), "equity": float(v), "drawdown": 0.0}
                 for d, v in (1000 * (1 + own).cumprod()).items()]
        return realised_risk(curve, bench, cash)

    exact = measure(0.05, 0.0)
    assert exact["alpha"] == pytest.approx(0.05) and exact["beta"] == pytest.approx(0.5)
    noise = rng.normal(0, 0.005, 1501)
    noise -= noise[1:].mean()
    clear, none = measure(0.30, noise), measure(0.0, noise)
    # Independent noise: the t-score is close to alpha over noise / sqrt(days)
    assert clear["alpha_t"] == pytest.approx(0.30 / 252 / (0.005 / np.sqrt(1500)), rel=0.15)
    assert abs(none["alpha_t"]) < 0.5
    same = realised_risk([{"date": d.date().isoformat(), "equity": float(v), "drawdown": 0.0}
                          for d, v in bench.items()], bench, cash)
    assert same["alpha"] == pytest.approx(0.0, abs=1e-9) and same["alpha_t"] is None


# ---------- API ----------

@pytest.fixture
def api(settings, tmp_path):
    from fastapi.testclient import TestClient

    from src.service.api import create_app

    market = FakeMarket(synthetic_prices())
    store = Store(settings.database_url)
    backfill(store, settings, market, market.full.close.index[-20].date(),
             now=after_close(market.full.close.index[-1].date()))
    open_app = TestClient(create_app(store, settings, market, research_root=str(tmp_path), ui_dir=str(tmp_path)))
    secured = TestClient(create_app(store, replace(settings, api_token="secret"), market,
                                    research_root=str(tmp_path), ui_dir=str(tmp_path)))
    return open_app, secured, store, market


AUTH = {"Authorization": "Bearer secret"}


def test_api_reads(api):
    client, _, _, _ = api
    body = client.get("/api/portfolios").json()
    assert {p["portfolio_id"] for p in body} == DEFAULTS
    assert all(p["days"] == 20 and "sharpe" in p and "config" in p for p in body)
    assert len(client.get("/api/portfolios/equal_weight/equity").json()) == 20
    assert len(client.get("/api/portfolios/equal_weight/positions").json()) == len(TICKERS)
    assert client.get("/api/portfolios/nope/equity").status_code == 404
    risk = client.get("/api/portfolios/equal_weight/risk").json()
    assert risk["expected"]["exposure_by_class"]["equity"] == pytest.approx(0.5, abs=0.01)
    assert "var_95" in risk["realised"] or risk["realised"]["days"] < 21
    strategies = {s["name"]: s for s in client.get("/api/strategies").json()}
    assert set(strategies["momentum"]["portfolios"]) == {"momentum_top3", "momentum_managed"}
    universe = {i["ticker"]: i for i in client.get("/api/universe").json()}
    assert len(universe) > 100 and set(TICKERS) <= set(universe)
    assert universe["AAPL"]["sector"] == "Information Technology" and universe["TLT"]["asset_class"] == "bond"
    health = client.get("/health").json()
    assert health["database"] is True and health["writes_enabled"] is False
    assert "not built" in client.get("/").text  # no front-end build in the test folder


def test_api_writes_need_a_token(api):
    client, secured, store, _ = api
    request = {"engaged": True, "reason": "manual review"}
    url = "/api/portfolios/equal_weight/kill-switch"
    assert client.post(url, json=request).status_code == 403            # writes disabled
    assert secured.post(url, json=request).status_code == 401            # no token
    assert secured.post(url, json=request, headers={"Authorization": "Bearer x"}).status_code == 401
    response = secured.post(url, json=request, headers=AUTH)
    assert response.status_code == 200 and response.json()["kill_switch"] is True


def test_api_creates_and_manages_portfolios(api):
    _, secured, store, _ = api
    body = {"portfolio_id": "careful", "strategy": "risk_parity", "initial_cash": 50000,
            "risk": {"max_drawdown": 0.10, "stop_loss": 0.07, "class_limits": {"equity": 0.6}}}
    created = secured.post("/api/portfolios", json=body, headers=AUTH)
    assert created.status_code == 201 and created.json()["config"]["risk"]["stop_loss"] == 0.07
    assert secured.post("/api/portfolios", json=body, headers=AUTH).status_code == 422  # exists
    bad = {**body, "portfolio_id": "Bad Name!"}
    assert secured.post("/api/portfolios", json=bad, headers=AUTH).status_code == 422
    bad = {**body, "portfolio_id": "lev", "risk": {"max_gross_exposure": 2.0}}
    assert secured.post("/api/portfolios", json=bad, headers=AUTH).status_code == 422

    update = {"risk": {**body["risk"], "max_drawdown": 0.12}, "reason": "loosen after review"}
    assert secured.put("/api/portfolios/careful/risk", json=update, headers=AUTH).status_code == 200
    assert store.portfolio_config("careful").risk.max_drawdown == 0.12
    changes = secured.get("/api/portfolios/careful/changes").json()
    assert changes[0]["field"] == "risk.max_drawdown" and changes[0]["reason"] == "loosen after review"

    paused = secured.post("/api/portfolios/careful/active", json={"active": False, "reason": "pause"}, headers=AUTH)
    assert paused.json()["active"] is False


def test_api_runs_and_stores_backtests(api):
    _, secured, _, market = api
    days = market.full.close.index
    body = {"name": "managed momentum", "strategy": "momentum_top3", "start": str(days[-60].date()),
            "end": str(days[-1].date()), "risk": {"target_volatility": 0.08, "stop_loss": 0.1}}
    response = secured.post("/api/backtests", json=body, headers=AUTH)
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["summary"]["days"] == 60 and len(result["result"]["curve"]) == 60
    assert {"benchmark", "equal_weight"} <= set(result["result"]["curve"][0])
    listed = secured.get("/api/backtests").json()[0]
    assert listed["name"] == "managed momentum"
    assert listed["summary"]["grade"] is None  # 60 days: too short to grade
    assert secured.get(f"/api/backtests/{result['id']}").status_code == 200
    too_early = {**body, "start": "2024-01-10"}
    assert secured.post("/api/backtests", json=too_early, headers=AUTH).status_code == 422


def test_api_research_results(api, tmp_path):
    client, _, _, _ = api
    assert client.get("/api/research").json() == []
    results = tmp_path / "docs" / "results"
    results.mkdir(parents=True)
    (results / "multi_asset_baseline_val.json").write_text(json.dumps({"agents": {}, "baselines": {}}))
    seed = tmp_path / "logs" / "evaluation" / "final" / "multi_asset" / "baseline" / "val" / "seed1"
    seed.mkdir(parents=True)
    (seed / "val_equal_weight_run.json").write_text(json.dumps({"agent": "Equal weight"}))
    pd.DataFrame({"date": ["2024-01-02", "2024-01-03"], "portfolio_value": [100.0, 110.0]}).to_csv(
        seed / "val_equal_weight_equity.csv", index=False)
    run = tmp_path / "runs" / "final" / "multi_asset_sac_seed1"
    run.mkdir(parents=True)
    pd.DataFrame({"cycle": [1, 2], "pnl_pct": [1.0, 3.0], "policy_loss": [0.1, 0.2],
                  "value_loss": [1.0, 0.5]}).to_csv(run / "training_history.csv", index=False)

    assert client.get("/api/research").json() == [{"dataset": "multi_asset", "cost_profile": "baseline",
                                                   "split": "val"}]
    detail = client.get("/api/research/multi_asset/baseline/val").json()
    assert detail["curves"]["Equal weight"][-1]["value"] == pytest.approx(1.1)
    assert client.get("/api/research/multi_asset/baseline/test").status_code == 404
    training = client.get("/api/research/training").json()
    assert training[0]["agent"] == "sac" and training[0]["episodes"] == 2


def test_backtests_always_benchmark_spy_without_trading_it(settings):
    from src.service.backtest import run_backtest

    market = FakeMarket(synthetic_prices(330))
    store = Store(settings.database_url)
    days = market.full.close.index
    config = PortfolioConfig("equal_weight", tickers=("EFA", "TLT"))
    result = run_backtest(config, days[-30].date(), days[-1].date(), store, market)
    assert result["summary"]["benchmark"] == "SPY"
    expected = market.full.adjusted["SPY"].iloc[-1] / market.full.adjusted["SPY"].iloc[-30] - 1
    assert result["summary"]["benchmark_return"] == pytest.approx(expected)
    assert {o["symbol"] for o in result["orders"]} == {"EFA", "TLT"}
    spy = market.full.adjusted["SPY"].iloc[-30:]
    drawdown = (spy / spy.cummax() - 1).min()
    assert result["summary"]["benchmark_max_drawdown"] == pytest.approx(drawdown)
    assert result["summary"]["benchmark_sharpe"] is not None


@pytest.mark.parametrize("sharpe, drawdown, level", [
    (0.9, -0.20, "green"),    # at least SPY's Sharpe
    (0.798, -0.30, "green"),  # equal to two decimals: SPY itself, after its purchase fee
    (0.4, -0.20, "yellow"),   # at least half
    (0.2, -0.20, "orange"),   # at least a quarter
    (0.1, -0.20, "red"),      # below a quarter
    (0.9, -0.40, "yellow"),   # SPY's Sharpe but a deeper drawdown: one colour down
    (0.4, -0.305, "yellow"),  # within a point of SPY's drawdown counts as the same
    (0.1, -0.40, "red"),      # red cannot drop further
    (-0.1, -0.05, "red"),     # no better than cash
])
def test_backtests_are_graded_against_spy(sharpe, drawdown, level):
    from src.service.backtest import grade

    summary = {"sharpe": sharpe, "max_drawdown": drawdown, "benchmark_sharpe": 0.8,
               "benchmark_max_drawdown": -0.30, "days": 300}
    assert grade(summary)["level"] == level


def test_short_or_old_backtests_are_not_graded():
    from src.service.backtest import grade

    summary = {"sharpe": 1.0, "max_drawdown": -0.1, "benchmark_sharpe": 0.5, "benchmark_max_drawdown": -0.2}
    assert grade({**summary, "days": 251}) is None
    assert grade({"sharpe": 1.0, "max_drawdown": -0.1, "days": 500}) is None  # saved before SPY's Sharpe
    assert grade({**summary, "days": 252, "benchmark_sharpe": -0.3})["level"] == "green"  # beat a losing SPY


def test_profit_sharpe_and_worst_fall_are_measured_within_each_period():
    from src.service.analytics import performance
    from src.service.api import period_stats_of

    equity = [100.0, 200.0, 100.0] + [100.0 + i + (i % 3) for i in range(1, 31)]  # an early fall by half, then a climb
    days = pd.bdate_range("2026-01-01", periods=len(equity))
    curve = [{"date": d.date().isoformat(), "equity": e} for d, e in zip(days, equity)]
    stats = period_stats_of(curve, 100.0)
    assert stats["1d"] == {"pnl": pytest.approx(equity[-1] - equity[-2]), "sharpe": None,
                           "max_drawdown": pytest.approx(equity[-1] / equity[-2] - 1)}
    assert stats["1m"]["pnl"] == pytest.approx(equity[-1] - equity[-22])
    assert stats["1m"]["sharpe"] == pytest.approx(performance(equity[-22:])["sharpe"])
    assert stats["1m"]["max_drawdown"] > -0.05 and stats["ytd"]["max_drawdown"] == pytest.approx(-0.5)
    assert stats["3m"] is None  # younger than the period


def test_portfolio_summaries_include_returns_for_every_period():
    from src.service.api import since, summarise

    curve = [{"date": "2025-12-30", "equity": 100.0, "cash": 0.0, "drawdown": 0.0, "source": "backfill"},
             {"date": "2025-12-31", "equity": 110.0, "cash": 0.0, "drawdown": 0.0, "source": "backfill"},
             {"date": "2026-01-30", "equity": 121.0, "cash": 0.0, "drawdown": 0.0, "source": "live"},
             {"date": "2026-02-02", "equity": 133.1, "cash": 0.0, "drawdown": 0.0, "source": "live"}]
    portfolio = {"portfolio_id": "p1", "strategy": "equal_weight", "active": True, "kill_switch": False,
                 "kill_reason": None, "initial_cash": 100.0, "config": "{}"}
    periods = summarise(portfolio, curve)["returns"]
    assert periods["ytd"] == pytest.approx(133.1 / 110 - 1)  # from the last close of the previous year
    assert periods["1d"] == pytest.approx(0.1)
    assert periods["5d"] is None and periods["5y"] is None  # younger than the period
    assert since(curve, 100.0, "2025-01-01") == pytest.approx(0.331)  # from the starting cash
    assert summarise(portfolio, [])["returns"]["ytd"] is None
    assert summarise(portfolio, [])["period_stats"]["ytd"] is None


def test_weekly_and_monthly_portfolios_trade_only_on_the_first_session_of_the_period(settings):
    from src.service.daily import is_rebalance_day

    monday, tuesday = pd.Timestamp("2025-03-03"), pd.Timestamp("2025-03-04")
    assert is_rebalance_day("daily", tuesday, monday)
    assert not is_rebalance_day("weekly", tuesday, monday)
    assert is_rebalance_day("weekly", monday, pd.Timestamp("2025-02-28"))
    assert is_rebalance_day("monthly", monday, pd.Timestamp("2025-02-28"))
    assert not is_rebalance_day("monthly", pd.Timestamp("2025-03-10"), pd.Timestamp("2025-03-07"))
    assert is_rebalance_day("monthly", monday, None)  # the first day always trades

    store = Store(settings.database_url)
    prices = synthetic_prices(320)
    for pid, frequency in (("daily_pf", "daily"), ("monthly_pf", "monthly")):
        store.create_portfolio(pid, PortfolioConfig(strategy="momentum", tickers=TICKERS,
                                                    risk=RiskLimits(rebalance_frequency=frequency)))
    days = prices.close.index[-120:]
    for day in days:
        window = prices.up_to(day.date())
        for pid in ("daily_pf", "monthly_pf"):
            trade_portfolio_day(store, pid, window, "backfill")

    def order_days(pid):
        return {o["date"] for o in store.recent_orders(pid, limit=10_000)}

    monthly = order_days("monthly_pf")
    firsts = {d.date().isoformat() for d, prev in zip(days[1:], days[:-1]) if d.month != prev.month}
    assert monthly and monthly <= firsts | {days[0].date().isoformat()}
    assert len(order_days("daily_pf")) > len(monthly)


def test_profit_by_asset_adds_up_to_the_portfolio_profit(settings):
    from src.service.analytics import trading_activity

    store = Store(settings.database_url)
    prices = synthetic_prices(320)
    paid = pd.DataFrame(0.0, index=prices.close.index, columns=TICKERS)
    paid.iloc[-40::20] = 0.5  # every asset pays $0.50 twice
    prices = replace(prices, dividends=paid, cash_rate=pd.Series(0.04, index=prices.close.index))
    config = PortfolioConfig(strategy="momentum", tickers=TICKERS, risk=RiskLimits(max_weight=0.3))
    store.create_portfolio("attributed", config)
    for day in prices.close.index[-80:]:
        trade_portfolio_day(store, "attributed", prices.up_to(day.date()), "backfill")
    activity = trading_activity(store.equity_curve("attributed"), store.fill_totals("attributed"),
                                store.latest_positions("attributed"), config.initial_cash,
                                store.income_totals("attributed"))
    assert activity["dividends"] > 0 and activity["interest"] > 0
    assert (sum(r["profit"] for r in activity["by_asset"]) + activity["interest"] - activity["commission"]
            == pytest.approx(activity["profit"], abs=1e-6))
    assert activity["turnover_per_year"] > 0 and activity["cost_drag_per_year"] > 0


def test_dividends_go_to_holders_at_the_previous_close_and_cash_earns_interest():
    from src.service.daily import income_for_day

    index = pd.bdate_range("2025-03-03", periods=5)
    close = pd.DataFrame(100.0, index=index, columns=["SPY", "TLT"])
    paid = pd.DataFrame(0.0, index=index, columns=["SPY", "TLT"])
    paid.loc[index[3], "TLT"] = 0.3
    history = PriceHistory(close, close, dividends=paid, cash_rate=pd.Series(0.0504, index=index))
    today = history.up_to(index[3].date())
    found = income_for_day(today, index[2].date().isoformat(), {"TLT": 10.0, "SPY": 5.0}, 1000.0)
    assert ("dividend", "TLT", pytest.approx(3.0)) in found
    assert not any(k == "dividend" and s == "SPY" for k, s, _ in found)
    assert ("interest", None, pytest.approx(1000 * 0.0504 / 252)) in found
    assert income_for_day(today, None, {"TLT": 10.0}, 1000.0) == []  # first day: nothing held before
    # A portfolio paused since index[0] is paid everything it missed when it resumes.
    caught_up = dict(((k, s), a) for k, s, a in income_for_day(today, index[0].date().isoformat(),
                                                                {"TLT": 10.0}, 1000.0))
    assert caught_up[("dividend", "TLT")] == pytest.approx(3.0)
    assert caught_up[("interest", None)] == pytest.approx(3 * 1000 * 0.0504 / 252)


def test_a_dividend_on_a_dropped_day_is_paid_on_the_next_kept_day():
    index = pd.bdate_range("2025-03-03", periods=4)
    close = pd.DataFrame({"SPY": [100.0, 101.0, 102.0, 103.0]}, index=index)
    incomplete = close.copy()
    incomplete.iloc[1] = np.nan  # day 2 never got a close
    paid = pd.DataFrame({"SPY": [0.0, 1.5, 0.0, 2.0]}, index=index)
    cleaned = clean_history(PriceHistory(incomplete, incomplete, dividends=paid), ["SPY"], index[2].date())
    assert list(cleaned.dividends["SPY"]) == [0.0, 1.5]  # moved to day 3; day 4 is after the cutoff


def test_a_version_6_database_gains_the_dividend_column_and_cached_days_are_downloaded_again(tmp_path):
    import sqlite3

    from src.service.backtest import load_history

    from src.service import schema
    from tests.test_migrations import make_pre_alembic

    path = tmp_path / "old.db"
    Store(f"sqlite:///{path}")  # current schema, then made to look like version 6
    make_pre_alembic(f"sqlite:///{path}", 6, drop=("income", "alerts", "app_settings"))
    with sqlite3.connect(path) as db:
        db.execute("ALTER TABLE prices DROP COLUMN dividend")
        days = pd.bdate_range("2024-01-01", periods=120)
        db.executemany("INSERT INTO prices (symbol, date, adj_close, close) VALUES (?, ?, ?, ?)",
                       [(t, d.date().isoformat(), 100.0, 100.0) for t in ("SPY", "TLT") for d in days])
    schema.upgrade(f"sqlite:///{path}")
    store = Store(f"sqlite:///{path}")
    assert store.load_dividends(["SPY"], "2024-01-01", "2024-12-31")["SPY"].isna().all()
    with pytest.raises(Exception, match="Not enough cached"):  # unknown dividends: not used without a download
        load_history(store, None, ["SPY", "TLT"], days[80].date(), days[-1].date(), 20)


def test_cached_prices_with_a_hole_in_the_middle_are_not_used(settings):
    from src.service.backtest import load_history

    store = Store(settings.database_url)
    prices = synthetic_prices(260)
    days = prices.close.index
    ask = (store, None, TICKERS, days[60].date(), days[-1].date(), 20)
    cut = days.isin(days[100:200])
    store.save_prices(prices.adjusted[~cut], prices.close[~cut])
    with pytest.raises(Exception, match="Not enough cached"):
        load_history(*ask)
    store.save_prices(prices.adjusted, prices.close)
    assert len(load_history(*ask).close) == len(days)


def test_a_stock_split_keeps_the_value_held_and_rescales_pending_orders(settings):
    store = Store(settings.database_url)
    prices = synthetic_prices(260)
    store.create_portfolio("splitter", PortfolioConfig(strategy="equal_weight", tickers=TICKERS,
                                                       risk=RiskLimits(max_weight=1.0)))
    days = prices.close.index
    trade_portfolio_day(store, "splitter", prices.up_to(days[-3].date()), "live")   # buys, pending
    trade_portfolio_day(store, "splitter", prices.up_to(days[-2].date()), "live")   # fills
    before = store.state("splitter")
    value_before = before.positions["SPY"] * prices.close["SPY"].iloc[-2]

    # A 10-for-1 split of SPY goes ex on the last day: the source rescales every earlier close.
    split_close, split_adjusted = prices.close.copy(), prices.adjusted.copy()
    split_close["SPY"] /= 10
    split_adjusted["SPY"] /= 10
    splits = pd.DataFrame(0.0, index=days, columns=TICKERS)
    splits.at[days[-1], "SPY"] = 10.0
    after_split = replace(prices, close=split_close, adjusted=split_adjusted, splits=splits)
    trade_portfolio_day(store, "splitter", after_split, "live")
    after = store.state("splitter")
    assert after.positions["SPY"] == pytest.approx(before.positions["SPY"] * 10, rel=0.05)
    assert after.equity == pytest.approx(before.equity * prices.close.iloc[-1].mean() / prices.close.iloc[-2].mean(),
                                         rel=0.05)  # no fake 90% loss
    assert value_before > 0
    assert any(e["rule"] == "split" and e["symbol"] == "SPY" for e in store.recent_risk_events("splitter"))


def test_a_backtest_on_one_consistent_download_sees_no_split(settings):
    from src.service.daily import price_changes

    store = Store(settings.database_url)
    prices = synthetic_prices(260)
    store.create_portfolio("plain", PortfolioConfig(strategy="equal_weight", tickers=TICKERS))
    for day in prices.close.index[-5:]:
        trade_portfolio_day(store, "plain", prices.up_to(day.date()), "backfill")
    assert price_changes(store, "plain", store.state("plain").date, prices) == ({}, {})


def test_a_download_with_a_split_drops_older_cached_closes(settings):
    from src.service.daily import CachedMarketData

    store = Store(settings.database_url)
    prices = synthetic_prices(260)
    store.save_prices(prices.adjusted, prices.close)
    recent = prices.up_to(prices.close.index[-1].date())
    close, adjusted = recent.close.iloc[-20:].copy(), recent.adjusted.iloc[-20:].copy()
    close["GLD"] /= 4  # a 4-for-1 split inside the window: the source rescales GLD's earlier closes
    adjusted["GLD"] /= 4
    window = replace(recent, adjusted=adjusted, close=close, bars=None, dividends=None,
                     splits=pd.DataFrame(0.0, index=close.index, columns=TICKERS))
    window.splits.iloc[-5, list(TICKERS).index("GLD")] = 4.0

    class OneDownload:
        def history(self, tickers, start, end):
            return window

    first = window.adjusted.index[0].date().isoformat()
    CachedMarketData(store, OneDownload()).history(list(TICKERS), None, None)
    adjusted, _ = store.load_prices(["GLD", "SPY"], "2000-01-01", "2100-01-01")
    assert adjusted["GLD"].dropna().index[0].date().isoformat() == first       # older GLD rows dropped
    assert adjusted["SPY"].dropna().index[0] < window.adjusted.index[0]       # other assets kept
    # The cache is now on the new basis: the same split in a later download drops nothing more.
    store.save_prices(prices.adjusted.iloc[:-20].assign(GLD=prices.adjusted["GLD"].iloc[:-20] / 4),
                      prices.close.iloc[:-20].assign(GLD=prices.close["GLD"].iloc[:-20] / 4))
    CachedMarketData(store, OneDownload()).history(list(TICKERS), None, None)
    again, _ = store.load_prices(["GLD"], "2000-01-01", "2100-01-01")
    assert again["GLD"].dropna().index[0] < window.adjusted.index[0]


def test_portfolio_sharpe_is_measured_over_the_t_bill_rate():
    from src.service.api import summarise

    days = pd.bdate_range("2025-01-02", periods=60)
    curve = [{"date": d.date().isoformat(), "equity": 100_000 * (1.0004 ** i) * (1 + 0.002 * (-1) ** i),
              "cash": 0.0, "drawdown": 0.0, "source": "live"} for i, d in enumerate(days)]
    portfolio = {"portfolio_id": "p1", "strategy": "equal_weight", "active": True, "kill_switch": False,
                 "kill_reason": None, "initial_cash": 100_000.0, "config": "{}"}

    def five_percent(series_id, start, end):
        return pd.Series(5.0, index=pd.bdate_range(start, end))
    assert summarise(portfolio, curve, five_percent)["sharpe"] < summarise(portfolio, curve)["sharpe"]


def test_a_five_for_four_split_is_detected(settings):
    from src.service.daily import price_changes

    store = Store(settings.database_url)
    prices = synthetic_prices(260)
    store.create_portfolio("small_split", PortfolioConfig(strategy="equal_weight", tickers=TICKERS,
                                                          execution="same_close"))
    trade_portfolio_day(store, "small_split", prices.up_to(prices.close.index[-2].date()), "live")
    rescaled = prices.close.copy()
    rescaled["EFA"] /= 1.25
    splits = pd.DataFrame(0.0, index=prices.close.index, columns=TICKERS)
    splits.at[prices.close.index[-1], "EFA"] = 1.25
    found = price_changes(store, "small_split", store.state("small_split").date,
                          replace(prices, close=rescaled, splits=splits))
    assert found == ({"EFA": 1.25}, {})


def test_an_unreachable_fred_is_not_retried_on_every_page(tmp_path):
    from fastapi.testclient import TestClient

    from src.service.api import create_app

    calls = []

    def down(*_):
        calls.append(1)
        raise RuntimeError("FRED unreachable")
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS,
                        strategies=("equal_weight", "risk_parity"))
    store = Store(settings.database_url)
    backfill(store, settings, FakeMarket(synthetic_prices(260)), synthetic_prices(260).close.index[-10].date(),
             now=after_close(synthetic_prices(260).close.index[-1]))
    api = TestClient(create_app(store, settings, FakeMarket(synthetic_prices(260)), research_root=str(tmp_path),
                                ui_dir=str(tmp_path), fred=down))
    for _ in range(3):
        assert all("sharpe" in p for p in api.get("/api/portfolios").json())
    assert len(calls) == 1  # remembered for 10 minutes


def test_two_wrong_spin_offs_are_corrected_and_nothing_else():
    from src.service.market_data import repair
    days = pd.DatetimeIndex(["2015-08-17", "2015-08-18", "2015-08-19", "2016-07-01", "2016-07-05", "2016-07-06"])
    close = pd.DataFrame({"DHR": [60.0, 60, 60, 68.77, 71.28, 71.47], "VTR": [70.0, 53.5, 54, 60, 60, 60],
                          "SPY": 100.0}, days)
    adjusted, zero = close.copy(), close * 0.0
    adjusted.loc[days[:4], "DHR"] *= 0.643
    dividends, splits = zero.copy(), zero.copy()
    dividends.at[days[4], "DHR"], splits.at[days[4], "DHR"], splits.at[days[1], "VTR"] = 24.5, 1.319, 0.8757
    bars = {k: close.copy() for k in ("open", "high", "low", "volume")}
    wrong = PriceHistory(adjusted, close, bars, dividends, splits=splits)
    fixed = repair(wrong)
    moves = fixed.adjusted.pct_change()
    assert moves.at[days[4], "DHR"] == pytest.approx(71.28 / 68.77 - 1) and fixed.dividends.at[days[4], "DHR"] == 0
    assert moves.at[days[1], "VTR"] == pytest.approx(53.5 / 70 / 0.8757 ** 2 - 1)
    # The price traded at the time (rescaled by the later split) is unchanged.
    assert fixed.close.at[days[0], "VTR"] * fixed.splits.at[days[1], "VTR"] == pytest.approx(70 * 0.8757)
    others = moves.drop(index=[days[1], days[4]])
    pd.testing.assert_frame_equal(others, wrong.adjusted.pct_change().drop(index=[days[1], days[4]]))
    pd.testing.assert_frame_equal(repair(fixed).adjusted, fixed.adjusted)
    assert wrong.close.at[days[0], "VTR"] == 70
