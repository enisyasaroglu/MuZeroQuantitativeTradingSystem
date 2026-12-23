"""Signals (src/service/signals.py) and the strategies built on them: multi-speed trend, carry,
month-end rebalancing flow and turn of the month."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from src.service import signals
from src.service.market_data import PriceHistory
from src.service.strategies import StrategyContext, get_strategy
from tests.test_service import nyse_sessions


def frame(columns, days=300, start="2025-01-02", drift=None):
    index = nyse_sessions(start, days)
    drift = drift or {c: 0.0 for c in columns}
    return pd.DataFrame({c: 100 * np.exp(drift[c] * np.arange(days)) for c in columns}, index=index)


def test_trend_strength_counts_the_horizons_that_are_up():
    prices = frame(["UP", "DOWN"], drift={"UP": 0.001, "DOWN": -0.001})
    prices.iloc[-21:, 0] = prices.iloc[-22, 0] * np.exp(-0.0005 * np.arange(1, 22))  # UP fell last month
    s = signals.trend_strength(prices)
    assert s["UP"] == pytest.approx(1 / 3) and s["DOWN"] == -1


def test_momentum_reversal_and_month_to_date():
    prices = frame(["A"], drift={"A": 0.001})
    assert signals.momentum_12_1(prices)["A"] == pytest.approx(np.exp(0.001 * 231) - 1)
    assert signals.reversal(prices, 21)["A"] == pytest.approx(-(np.exp(0.021) - 1))
    day = prices.index[-1]
    before = prices.loc[prices.index < day.replace(day=1)].iloc[-1, 0]
    assert signals.month_to_date(prices)["A"] == pytest.approx(prices.iloc[-1, 0] / before - 1)


def test_income_yield_and_carry_use_the_last_year_of_payouts():
    close = frame(["BOND", "GOLD"])
    paid = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    paid.iloc[::21, 0] = 100 * 0.05 / 12  # 5% a year, monthly
    y = signals.income_yield(close, paid)
    assert y["BOND"] == pytest.approx(0.05, abs=0.005) and y["GOLD"] == 0
    c = signals.carry(close, paid, cash_rate=0.03)
    assert c["BOND"] == pytest.approx(y["BOND"] - 0.03) and c["GOLD"] == pytest.approx(-0.03)


def test_the_calendar_around_month_ends():
    assert signals.sessions_left_in_month(date(2026, 12, 31)) == 0
    assert signals.sessions_left_in_month(date(2026, 12, 29)) == 2  # 30th and 31st
    assert signals.session_of_month(date(2026, 12, 1)) == 1
    assert signals.next_sessions(date(2026, 12, 24), 1) == [date(2026, 12, 28)]  # Christmas Friday closed
    assert signals.return_day(date(2026, 12, 29)) == date(2026, 12, 31)
    assert signals.in_turn_of_month(date(2026, 12, 31), before=1, after=3)
    assert signals.in_turn_of_month(date(2027, 1, 6), before=1, after=3)       # 3rd session of January
    assert not signals.in_turn_of_month(date(2027, 1, 7), before=1, after=3)
    assert not signals.in_turn_of_month(date(2026, 12, 30), before=1, after=3)


def test_turn_of_month_is_invested_exactly_for_the_window_given_next_close_fills():
    prices = frame(["SPY", "QQQ"], days=80, start="2026-09-01")
    tom = get_strategy("turn_of_month")
    for i in range(2, len(prices) - 2):
        decided = prices.index[i].date()
        earns = prices.index[i + 2].date()  # filled at the next close, earns the session after
        held = tom.target_weights(prices.iloc[:i + 1]).sum()
        assert held == pytest.approx(1.0 if signals.in_turn_of_month(earns, 1, 3) else 0.0), decided


def test_month_end_flow_leans_against_the_side_that_won_the_month():
    flow = get_strategy("month_end_flow")
    prices = frame(["IEF", "SPY"], days=120, start="2026-06-01", drift={"IEF": 0.0, "SPY": 0.003})
    decisions = {d.date(): flow.target_weights(prices.loc[:d]) for d in prices.index[30:]}
    near_end = [d for d in decisions if signals.sessions_left_in_month(signals.return_day(d)) < 3]
    mid = [d for d in decisions if d not in near_end]
    assert near_end and all(decisions[d]["SPY"] == pytest.approx(0.3) for d in near_end)  # stocks beat bonds
    assert all(decisions[d]["SPY"] == pytest.approx(0.6) for d in mid)
    falling = frame(["IEF", "SPY"], days=120, start="2026-06-01", drift={"IEF": 0.0, "SPY": -0.003})
    assert flow.target_weights(falling.loc[:pd.Timestamp(near_end[-1])])["SPY"] == pytest.approx(0.9)
    with pytest.raises(ValueError, match="shift"):
        get_strategy("month_end_flow", params={"stock_weight": 0.8, "tilt": 0.3})


def test_carry_holds_what_pays_more_than_cash():
    close = frame(["TLT", "SPY", "GLD"])
    paid = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    paid.iloc[::21, 0] = 100 * 0.05 / 12   # TLT ~5%
    paid.iloc[::63, 1] = 100 * 0.015 / 4   # SPY ~1.5%
    carry = get_strategy("carry")

    def run(rate):
        history = PriceHistory(close, close, None, paid, pd.Series(rate, index=close.index))
        return carry.target_weights(close, StrategyContext(history, pd.Series(0.0, index=close.columns)))

    assert run(0.0)[["TLT", "SPY"]].tolist() == [0.5, 0.5] and run(0.0)["GLD"] == 0
    assert run(0.03).tolist() == [1.0, 0.0, 0.0]   # only TLT beats 3% cash
    assert run(0.06).sum() == 0                   # cash beats everything
    with pytest.raises(ValueError, match="dividend"):
        carry.target_weights(close)


def test_multi_trend_scales_by_trend_strength_and_volatility():
    prices = frame(["UP", "DOWN"], drift={"UP": 0.001, "DOWN": -0.001})
    rng = np.random.default_rng(0)
    prices *= np.exp(np.cumsum(rng.normal(0, 0.005, prices.shape), axis=0))
    w = get_strategy("multi_trend").target_weights(prices)
    assert w["DOWN"] == 0 and 0 < w["UP"] <= 0.4


def test_new_strategies_trade_through_the_daily_engine_with_dividends(tmp_path):
    from src.service.config import PortfolioConfig
    from src.service.daily import trade_portfolio_day
    from src.service.store import Store
    from tests.test_service import TICKERS, synthetic_prices

    store = Store(f"sqlite:///{tmp_path / 'trading.db'}")
    raw = synthetic_prices(320)
    paid = pd.DataFrame(0.0, index=raw.close.index, columns=raw.close.columns)
    paid.iloc[::21] = raw.close.iloc[::21] * 0.003
    history = PriceHistory(raw.adjusted, raw.close, raw.bars, paid, pd.Series(0.0, index=raw.close.index))
    store.create_portfolio("carry", PortfolioConfig("carry", tickers=TICKERS))
    store.create_portfolio("tom", PortfolioConfig("turn_of_month", tickers=TICKERS))
    for day in raw.close.index[-30:]:
        for pid in ("carry", "tom"):
            trade_portfolio_day(store, pid, history.up_to(day.date()))
    assert len(store.equity_curve("carry")) == 30 and store.recent_orders("carry")
    assert len(store.equity_curve("tom")) == 30 and store.recent_orders("tom")
