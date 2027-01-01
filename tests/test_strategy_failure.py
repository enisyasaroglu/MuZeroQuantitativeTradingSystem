"""A strategy that crashes must not switch off the rules that protect the portfolio."""

import pandas as pd
import pytest

from src.service import daily
from src.service.config import PortfolioConfig, RiskLimits, Settings
from src.service.daily import run_daily, trade_portfolio_day
from src.service.market_data import PriceHistory
from src.service.store import Store
from tests.test_service import TICKERS, FakeMarket, after_close, synthetic_prices


class Broken:
    name, lookback, params = "broken", 1, {}

    def target_weights(self, prices):
        raise RuntimeError("model file is corrupt")


def invested(tmp_path, history, **limits):
    """A portfolio that bought on day 62 and has held since day 63 (no month starts on days 62-65)."""
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    risk = RiskLimits(**{"max_drawdown": 1.0, "max_daily_loss": 1.0, "rebalance_frequency": "monthly", **limits})
    store.create_portfolio("pf", PortfolioConfig("equal_weight", tickers=TICKERS, risk=risk))
    trade(store, history, 62)
    trade(store, history, 63)
    assert set(store.state("pf").positions) == set(TICKERS)
    return store


def trade(store, history, i, strategy=None, source="live"):
    return trade_portfolio_day(store, "pf", history.up_to(history.close.index[i].date()), source, strategy=strategy)


def falling(symbols, factor):
    """Prices that drop to `factor` of themselves on day 64 and stay there."""
    history = synthetic_prices(80)
    adjusted, close = history.adjusted.copy(), history.close.copy()
    for frame in (adjusted, close):
        frame.loc[frame.index[64]:, symbols] *= factor
    return PriceHistory(adjusted, close, history.bars)


def rules(store):
    return {e["rule"] for e in store.recent_risk_events("pf")}


def test_the_kill_switch_sells_everything_when_the_strategy_crashes(tmp_path):
    history = synthetic_prices(80)
    store = invested(tmp_path, history)
    store.set_kill_switch("pf", True, "test")
    result = trade(store, history, 64, Broken())
    assert result.status == "completed" and any("model file is corrupt" in note for note in result.notes)
    trade(store, history, 65, Broken())
    assert store.state("pf").positions == {}
    assert {"kill_switch", "strategy_failed"} <= rules(store)


def test_a_strategy_that_cannot_be_loaded_does_not_block_the_kill_switch(tmp_path, monkeypatch):
    history = synthetic_prices(80)
    store = invested(tmp_path, history)
    store.set_kill_switch("pf", True, "test")

    def unloadable(*args, **kwargs):
        raise RuntimeError("cannot load the model")

    monkeypatch.setattr(daily, "get_strategy", unloadable)
    trade(store, history, 64)
    trade(store, history, 65)
    assert store.state("pf").positions == {}


def test_the_drawdown_limit_engages_when_the_strategy_crashes(tmp_path):
    history = falling(TICKERS, 0.7)
    store = invested(tmp_path, history, max_drawdown=0.15)
    trade(store, history, 64, Broken())
    portfolio = store.portfolio("pf")
    assert portfolio["kill_switch"] and "drawdown" in portfolio["kill_reason"]
    trade(store, history, 65, Broken())
    assert store.state("pf").positions == {}


def test_a_stop_loss_sells_only_its_asset_when_the_strategy_crashes(tmp_path):
    history = falling(["SPY"], 0.8)
    store = invested(tmp_path, history, stop_loss=0.1)
    before = store.state("pf").positions
    trade(store, history, 64, Broken())
    # The sale fills a day later, although no rule fires that day and the strategy is still broken.
    assert trade(store, history, 65, Broken()).status == "completed"
    after = store.state("pf").positions
    assert set(after) == set(TICKERS) - {"SPY"}
    assert after == pytest.approx({s: q for s, q in before.items() if s != "SPY"})


def test_with_no_protective_rule_the_day_still_fails_and_can_be_retried(tmp_path):
    history = synthetic_prices(80)
    store = invested(tmp_path, history)
    before = store.state("pf")
    with pytest.raises(RuntimeError, match="corrupt"):
        trade(store, history, 64, Broken())
    assert store.state("pf") == before
    assert trade(store, history, 64).status == "completed"  # the strategy works again


def test_a_sale_decided_before_the_crash_is_still_filled(tmp_path):
    history = synthetic_prices(80)
    store = invested(tmp_path, history, rebalance_frequency="daily")

    class SellsSpy(Broken):
        def target_weights(self, prices):
            return pd.Series({s: 0.0 if s == "SPY" else 1 / len(TICKERS) for s in TICKERS})

    trade(store, history, 64, SellsSpy())
    result = trade(store, history, 65, Broken())
    assert result.status == "completed" and "SPY" not in store.state("pf").positions
    assert store.pending_orders("pf") == []  # nothing new is traded on a crashed strategy's behalf


def test_a_backtest_never_hides_a_strategy_crash(tmp_path):
    history = synthetic_prices(80)
    store = invested(tmp_path, history)
    store.set_kill_switch("pf", True, "test")
    with pytest.raises(RuntimeError, match="corrupt"):
        trade(store, history, 64, Broken(), source="backtest")


def test_targets_of_the_wrong_type_count_as_a_crash(tmp_path):
    class ReturnsNothing(Broken):
        def target_weights(self, prices):
            return None

    history = synthetic_prices(80)
    store = invested(tmp_path, history)
    store.set_kill_switch("pf", True, "test")
    trade(store, history, 64, ReturnsNothing())
    trade(store, history, 65, ReturnsNothing())
    assert store.state("pf").positions == {}


def test_one_unloadable_strategy_does_not_stop_the_daily_run(tmp_path, monkeypatch):
    market = FakeMarket(synthetic_prices(330))
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", strategies=("equal_weight", "momentum"))
    store, days = Store(settings.database_url), market.full.close.index
    for i in (-4, -3):
        run_daily(store, settings, market, now=after_close(days[i].date()))
    store.set_kill_switch("momentum", True, "test")
    original = daily.get_strategy

    def one_unloadable(name, *args, **kwargs):
        if name.startswith("momentum"):
            raise RuntimeError("cannot load the model")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(daily, "get_strategy", one_unloadable)
    for i in (-2, -1):
        results = {r.portfolio_id: r for r in run_daily(store, settings, market, now=after_close(days[i].date()))}
        assert results["equal_weight"].status == "completed"
    assert store.state("momentum").positions == {}
    assert store.state("equal_weight").positions
