"""Risk rules, the rebalancing schedule and failures must not cancel each other out."""

import pandas as pd
import pytest
import sqlalchemy as sa

from src.service.config import PortfolioConfig, RiskLimits
from src.service.daily import trade_portfolio_day
from src.service.market_data import PriceHistory
from src.service.risk import RiskContext, RiskState, apply_risk
from src.service.store import Store, orders
from tests.test_service import TICKERS, synthetic_prices

HISTORY = synthetic_prices(140)
DAYS = HISTORY.close.index
MONTH_START = next(i for i in range(70, 140) if DAYS[i].month != DAYS[i - 1].month)


class Fixed:
    name, lookback, params = "fixed", 1, {}

    def __init__(self, **weights):
        self.weights = weights

    def target_weights(self, prices):
        return pd.Series({s: self.weights.get(s, 0.0) for s in prices.columns})


TILTED = Fixed(EFA=0.6, EEM=0.4)  # far from the equal weights the portfolio starts with


def moved(symbols, factor, day):
    """Prices that jump to `factor` of themselves on `day` and stay there."""
    adjusted, close = HISTORY.adjusted.copy(), HISTORY.close.copy()
    for frame in (adjusted, close):
        frame.loc[frame.index[day]:, symbols] *= factor
    return PriceHistory(adjusted, close, HISTORY.bars)


def trade(store, i, history=HISTORY, strategy=None, source="live"):
    return trade_portfolio_day(store, "pf", history.up_to(DAYS[i].date()), source, strategy=strategy)


def invested(until=63, **limits):
    """An equal-weight monthly portfolio that bought on day 62 and is recorded up to day `until`."""
    store = Store("sqlite://")
    risk = RiskLimits(**{"max_drawdown": 1.0, "max_daily_loss": 1.0, "max_weight": 1.0,
                         "rebalance_frequency": "monthly", **limits})
    store.create_portfolio("pf", PortfolioConfig("equal_weight", tickers=TICKERS, risk=risk))
    for i in range(62, until + 1):
        trade(store, i)
    assert set(store.state("pf").positions) == set(TICKERS)
    return store


def ordered(store, i):
    day = DAYS[i].date().isoformat()
    return {o["symbol"]: o["side"] for o in store.recent_orders("pf", limit=1000) if o["date"] == day}


def rules(store, i):
    day = DAYS[i].date().isoformat()
    return {e["rule"] for e in store.recent_risk_events("pf", limit=1000) if e["date"] == day}


def test_a_daily_loss_freeze_postpones_the_monthly_rebalance_by_a_day_not_a_month():
    store = invested(until=MONTH_START - 1, max_daily_loss=0.04)
    crash = moved(list(TICKERS), 0.9, MONTH_START)
    trade(store, MONTH_START, crash, TILTED)
    assert rules(store, MONTH_START) == {"max_daily_loss"} and not ordered(store, MONTH_START)
    trade(store, MONTH_START + 1, crash, TILTED)
    assert ordered(store, MONTH_START + 1)["EFA"] == "buy"
    trade(store, MONTH_START + 2, crash, Fixed(GLD=1.0))
    assert not ordered(store, MONTH_START + 2)  # once a month, not every day after


def test_missing_the_first_session_of_a_month_does_not_skip_the_month():
    store = invested(until=MONTH_START - 1)
    trade(store, MONTH_START + 1, strategy=TILTED)
    assert ordered(store, MONTH_START + 1)["EFA"] == "buy"


def test_a_stop_loss_sale_that_was_not_filled_is_sent_again():
    store = invested(stop_loss=0.1)
    fall = moved(["SPY"], 0.8, 64)
    trade(store, 64, fall)
    assert ordered(store, 64) == {"SPY": "sell"}
    with store.engine.begin() as conn:  # what a broker that refused the order leaves behind
        conn.execute(orders.update().where(orders.c.status == "pending").values(status="cancelled"))
    trade(store, 65, fall)
    assert ordered(store, 65) == {"SPY": "sell"}
    trade(store, 66, fall)
    assert "SPY" not in store.state("pf").positions and not ordered(store, 66)  # sold: not sent a third time


def test_a_stop_loss_between_rebalances_sells_only_that_asset():
    store = invested(stop_loss=0.1)
    fall = moved(["SPY"], 0.8, 64)
    held = store.state("pf").positions
    trade(store, 64, fall, TILTED)
    trade(store, 65, fall, TILTED)
    assert store.state("pf").positions == {s: q for s, q in held.items() if s != "SPY"}


def test_a_stop_loss_on_a_rebalancing_day_still_rebalances_the_rest():
    store = invested(until=MONTH_START - 1, stop_loss=0.1)
    trade(store, MONTH_START, moved(["SPY"], 0.8, MONTH_START), TILTED)
    assert ordered(store, MONTH_START)["SPY"] == "sell" and ordered(store, MONTH_START)["EFA"] == "buy"


def test_releasing_the_kill_switch_after_a_drawdown_lasts():
    store = invested(max_drawdown=0.15)
    crash = moved(list(TICKERS), 0.7, 64)
    trade(store, 64, crash)
    trade(store, 65, crash)
    assert store.portfolio("pf")["kill_switch"] and store.state("pf").positions == {}
    store.set_kill_switch("pf", False, "reviewed")
    trade(store, 66, crash)
    assert not store.portfolio("pf")["kill_switch"] and ordered(store, 66)
    assert rules(store, 66) == {"peak_reset"}  # on the record
    trade(store, 67, crash)
    assert "peak_reset" not in rules(store, 67)

    for frame in (crash.adjusted, crash.close):
        frame.loc[DAYS[68]:] *= 0.7
    trade(store, 68, crash)
    assert store.portfolio("pf")["kill_switch"]  # and the limit still works from the new peak


@pytest.mark.parametrize("bad", [float("nan"), -0.1])
def test_invalid_weights_trade_nothing_but_the_day_and_its_fills_are_recorded(bad):
    store = Store("sqlite://")
    store.create_portfolio("pf", PortfolioConfig("equal_weight", tickers=TICKERS))
    trade(store, 62)
    result = trade(store, 63, strategy=Fixed(SPY=bad, EFA=0.5))
    assert result.status == "completed" and any("invalid targets" in note for note in result.notes)
    assert set(store.state("pf").positions) == set(TICKERS) and not ordered(store, 63)


@pytest.mark.parametrize("bad", [float("nan"), -0.1])
def test_invalid_weights_do_not_switch_off_protection(bad):
    broken = Fixed(SPY=bad, EFA=0.5)
    store = invested(stop_loss=0.1)
    trade(store, 64, moved(["SPY"], 0.8, 64), broken)
    assert ordered(store, 64) == {"SPY": "sell"}

    store = invested()
    store.set_kill_switch("pf", True, "test")
    trade(store, 64, strategy=broken)
    assert ordered(store, 64) == {s: "sell" for s in TICKERS}


def test_the_risk_engine_sells_a_stopped_asset_whatever_the_strategy_asks():
    context = RiskContext(stop_triggers={"SPY": "fell 12%"}, current_weights={"SPY": 0.5, "TLT": 0.4})
    decision = apply_risk(pd.Series({"SPY": float("nan"), "TLT": 0.5}), RiskState(100.0, 100.0, 100.0, False),
                          RiskLimits(), context)
    assert decision.forced and decision.weights.to_dict() == {"SPY": 0.0, "TLT": 0.4}
    assert [e.rule for e in decision.events] == ["invalid_targets", "stop_loss"]


def test_a_backtest_refuses_weights_that_are_not_numbers():
    store = invested()
    with pytest.raises(ValueError, match="not finite"):
        trade(store, 64, strategy=Fixed(SPY=float("nan")), source="backtest")
    with store.engine.connect() as conn:
        assert conn.execute(sa.select(sa.func.max(orders.c.date))).scalar() == DAYS[62].date().isoformat()
