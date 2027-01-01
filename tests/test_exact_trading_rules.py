"""Exact results of small trading rules. Each test fails for a bug that was planted
in a copy of the code and that no other test noticed."""

import numpy as np
import pandas as pd
import pytest

from src.env.costs import CostModel
from src.execution.broker import SimulatedBroker
from src.execution.orders import Order, Side
from src.service.config import PortfolioConfig, RiskLimits
from src.service.daily import is_rebalance_day, risk_context, settle_pending
from src.service.market_data import PriceHistory
from src.service.rebalance import plan_orders
from src.service.store import Store
from tests.test_risk_rule_interactions import DAYS, HISTORY, invested, moved, trade
from tests.test_service import TICKERS


def test_a_sale_fills_below_the_close_and_pays_commission():
    broker = SimulatedBroker(1_000, CostModel(fee_rate=0.001, slippage=0.0005), {"SPY": 10.0})
    fill = broker.submit(Order("1", "2026-01-02", "SPY", Side.SELL, 10), close_price=100.0)
    assert fill.price == pytest.approx(99.95)
    assert broker.cash == pytest.approx(1_000 + 999.5 - 1.0)
    assert broker.positions["SPY"] == 0.0


def test_a_pending_sale_never_sells_more_than_is_held():
    order = Order("1", "2026-01-02", "SPY", Side.SELL, 8)
    broker = SimulatedBroker(0.0, CostModel(fee_rate=0.0, slippage=0.0), {"SPY": 5.0})
    status, fill = settle_pending(order, broker, 100.0, "2026-01-05", "2026-01-02", kill_switch=False)
    assert (status, fill.signed_quantity) == ("partial", -5.0)
    assert broker.positions["SPY"] == 0.0 and broker.cash == pytest.approx(500.0)
    # Now nothing is held, so the same sale is cancelled instead of opening a short position.
    assert settle_pending(order, broker, 100.0, "2026-01-05", "2026-01-02", kill_switch=False) == ("cancelled", None)


def test_a_position_is_closed_even_when_it_is_below_the_minimum_trade():
    orders = plan_orders("p", "2026-01-02", pd.Series({"TLT": 0.0}), {"TLT": 0.1}, pd.Series({"TLT": 50.0}),
                         equity=1_000.0, cost_rate=0.0, min_trade_value=25.0)  # worth 5, minimum 25
    assert [(o.symbol, o.side, o.quantity) for o in orders] == [("TLT", Side.SELL, 0.1)]


def test_the_stop_loss_cooldown_lasts_exactly_its_number_of_sessions():
    store = invested(stop_loss=0.2, stop_cooldown_days=3)
    history = moved(["SPY"], 0.7, day=64)
    trade(store, 64, history)
    config = store.portfolio_config("pf")

    def cooling(i):
        return risk_context(store, "pf", config, history.up_to(DAYS[i].date()), {}, 100_000.0).cooling_down

    assert [cooling(64 + n) for n in range(5)] == [{"SPY"}, {"SPY"}, {"SPY"}, {"SPY"}, set()]


def test_the_volatility_target_uses_only_the_last_60_returns():
    adjusted = HISTORY.adjusted.copy()
    adjusted.iloc[:-61:2] *= 1.5  # wild prices before the window
    history = PriceHistory(adjusted, HISTORY.close, HISTORY.bars)
    config = PortfolioConfig("equal_weight", tickers=TICKERS, risk=RiskLimits(target_volatility=0.1))
    covariance = risk_context(Store("sqlite://"), "pf", config, history, {}, 100_000.0).covariance
    prices = HISTORY.adjusted.to_numpy()[-61:]
    np.testing.assert_allclose(covariance.to_numpy(), np.cov(prices[1:] / prices[:-1] - 1, rowvar=False))


@pytest.mark.parametrize("frequency, day, a_year_earlier", [
    ("weekly", "2026-03-02", "2025-03-03"),  # both in ISO week 10
    ("monthly", "2026-03-02", "2025-03-03"),
])
def test_the_same_week_or_month_of_another_year_is_a_new_period(frequency, day, a_year_earlier):
    assert is_rebalance_day(frequency, pd.Timestamp(day), pd.Timestamp(a_year_earlier))
