"""Fill timing: with next_close an order decided after day d's close fills at
day d+1's close; same_close (older portfolios) fills at d's own close."""

from dataclasses import replace

import pandas as pd
import pytest

from src.service.config import PortfolioConfig
from src.service.daily import trade_portfolio_day
from src.service.market_data import PriceHistory
from src.service.store import Store
from tests.test_service import TICKERS, synthetic_prices

FEE, SLIP = 0.001, 0.0002


def setup(tmp_path, execution="next_close", days=80):
    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    config = PortfolioConfig(strategy="equal_weight", tickers=TICKERS, fee_rate=FEE, slippage=SLIP,
                             execution=execution)
    store.create_portfolio("pf", config)
    return store, synthetic_prices(days)


def trade(store, history, i):
    return trade_portfolio_day(store, "pf", history.up_to(history.close.index[i].date()))


def order_statuses(store):
    return {o["order_id"]: o["status"] for o in store.recent_orders("pf", limit=1000)}


def test_next_close_fills_at_the_following_close(tmp_path):
    store, history = setup(tmp_path)
    trade(store, history, 60)
    first = store.state("pf")
    assert first.positions == {} and first.equity == pytest.approx(100_000)
    assert set(order_statuses(store).values()) == {"pending"}

    trade(store, history, 61)
    day2 = history.close.index[61]
    day1 = history.close.index[60].date().isoformat()
    orders = [o for o in store.recent_orders("pf", limit=1000) if o["date"] == day1]
    assert len(orders) == len(TICKERS) and {o["status"] for o in orders} == {"filled"}
    for o in orders:  # decided on day 1, executed at day 2's close plus slippage
        assert o["price"] == pytest.approx(history.close.at[day2, o["symbol"]] * (1 + SLIP))
    # Day 2's own rebalancing orders wait for day 3.
    assert {o["status"] for o in store.recent_orders("pf", limit=1000) if o["date"] != day1} <= {"pending"}
    assert set(store.state("pf").positions) == set(TICKERS)


def test_same_close_fills_on_the_decision_day(tmp_path):
    store, history = setup(tmp_path, execution="same_close")
    trade(store, history, 60)
    assert set(store.state("pf").positions) == set(TICKERS)
    assert set(order_statuses(store).values()) == {"filled"}


def test_portfolios_saved_before_the_option_keep_same_close():
    record = PortfolioConfig(strategy="equal_weight", tickers=TICKERS).to_dict()
    del record["execution"]
    assert PortfolioConfig.from_dict(record).execution == "same_close"
    assert PortfolioConfig(strategy="equal_weight").execution == "next_close"
    with pytest.raises(ValueError, match="execution"):
        PortfolioConfig(strategy="equal_weight", tickers=TICKERS, execution="next_open").validate()


def test_stale_orders_are_cancelled_after_a_gap(tmp_path):
    store, history = setup(tmp_path)
    trade(store, history, 60)
    trade(store, history, 62)  # day 61 was missed (e.g. the portfolio was paused)
    statuses = order_statuses(store)
    day1 = history.close.index[60].date().isoformat()
    assert {s for oid, s in statuses.items() if f":{day1}:" in oid} == {"cancelled"}
    assert store.state("pf").positions == {}


def test_the_kill_switch_cancels_pending_buys(tmp_path):
    store, history = setup(tmp_path)
    trade(store, history, 60)
    store.set_kill_switch("pf", True, "test")
    trade(store, history, 61)
    day1 = history.close.index[60].date().isoformat()
    assert {s for oid, s in order_statuses(store).items() if f":{day1}:" in oid} == {"cancelled"}
    assert store.state("pf").positions == {}


def test_buys_are_cut_to_the_cash_available_when_prices_rise(tmp_path):
    store, history = setup(tmp_path)
    jumped = history.close.copy()
    jumped.iloc[61] *= 1.10  # every asset 10% higher at the fill
    history = PriceHistory(history.adjusted, jumped, history.bars)
    trade(store, history, 60)
    trade(store, history, 61)
    assert "partial" in set(order_statuses(store).values())
    assert store.state("pf").cash >= -1e-6


def test_cash_never_goes_negative_over_many_days(tmp_path):
    store, history = setup(tmp_path, days=160)
    for i in range(60, 160):
        trade(store, history, i)
    curve = pd.DataFrame(store.equity_curve("pf"))
    assert len(curve) == 100 and (curve["cash"] >= -1e-6).all()


def test_next_close_backtests_are_less_optimistic_by_construction(tmp_path):
    """Same strategy and prices, only the fill timing differs: the ledgers differ."""
    from src.service.backtest import run_backtest

    store, history = setup(tmp_path, days=330)

    class Market:
        def history(self, tickers, start, end):
            rows = slice(pd.Timestamp(start), pd.Timestamp(end))
            part = history.select(tickers)
            return PriceHistory(part.adjusted.loc[rows], part.close.loc[rows],
                                {k: v.loc[rows] for k, v in part.bars.items()})

    config = store.portfolio_config("pf")
    start, end = history.close.index[300].date(), history.close.index[-1].date()
    late = run_backtest(config, start, end, store, Market())
    early = run_backtest(replace(config, execution="same_close"), start, end, store, Market())
    assert late["summary"]["execution"] == "next_close" and early["summary"]["execution"] == "same_close"
    assert late["curve"][0]["equity"] == pytest.approx(config.initial_cash)  # nothing filled on day 1
    assert late["curve"][-1]["equity"] != pytest.approx(early["curve"][-1]["equity"])
