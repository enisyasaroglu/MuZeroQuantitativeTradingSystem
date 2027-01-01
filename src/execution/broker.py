"""
Broker interface and a simulated broker.

The Broker protocol is the seam where a real broker (for example a paper
trading API) would plug in: submit an order, get a fill. SimulatedBroker
fills market-on-close orders at the closing price, applying the same cost
model as the environments (src/env/costs.py), and accrues cash interest
and short borrow fees once per day.
"""

from typing import Dict, Protocol

from src.env.costs import TRADING_DAYS_PER_YEAR, CostModel
from src.execution.orders import Fill, Order, Side


class Broker(Protocol):
    def submit(self, order: Order, close_price: float) -> Fill: ...
    def equity(self, prices: Dict[str, float]) -> float: ...


class SimulatedBroker:
    """In-memory account: cash plus share positions.

    Costs, matching the environment:
      * commission = fee_rate * traded notional
      * slippage: buys fill above the close and sells below it, by
        `slippage` (a fraction)
      * each day, idle capital earns the risk-free rate and short notional
        pays the borrow rate (only if the cost model says so)
    """

    def __init__(self, cash: float, cost_model: CostModel, positions: Dict[str, float] = None):
        self.cash = float(cash)
        self.cost_model = cost_model
        self.positions: Dict[str, float] = dict(positions or {})

    def equity(self, prices: Dict[str, float]) -> float:
        return self.cash + sum(q * prices[s] for s, q in self.positions.items())

    def submit(self, order: Order, close_price: float) -> Fill:
        if close_price <= 0:
            raise ValueError(f"Invalid close price {close_price} for {order.symbol}")
        slip = self.cost_model.slippage
        price = close_price * (1 + slip) if order.side == Side.BUY else close_price * (1 - slip)
        signed = order.signed_quantity
        commission = self.cost_model.fee_rate * abs(signed) * close_price
        self.cash -= signed * price + commission
        self.positions[order.symbol] = self.positions.get(order.symbol, 0.0) + signed
        return Fill(order.order_id, order.date, order.symbol, signed, price, commission,
                    slippage_cost=abs(signed) * close_price * slip)

    def accrue_daily(self, prices: Dict[str, float], rf_annual: float) -> float:
        """Add one day of cash interest and subtract one day of borrow fees.

        Interest is paid on idle capital (equity minus long holdings), not
        on short-sale proceeds, which matches the environment's model.
        Returns the net amount added to cash.
        """
        long_value = sum(q * prices[s] for s, q in self.positions.items() if q > 0)
        short_value = -sum(q * prices[s] for s, q in self.positions.items() if q < 0)
        idle = max(0.0, self.equity(prices) - long_value)
        interest = idle * rf_annual / TRADING_DAYS_PER_YEAR if self.cost_model.earn_cash_interest else 0.0
        borrow = short_value * self.cost_model.borrow_rate_annual / TRADING_DAYS_PER_YEAR
        self.cash += interest - borrow
        return interest - borrow
