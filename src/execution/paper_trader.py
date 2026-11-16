"""
Daily paper-trading runner for one asset.

One call to run_day(date) is what a scheduled job would do after the
market closes on `date`:

  1. Skip if this run already has a decision for `date` (idempotent).
  2. Accrue one day of cash interest / borrow fees on yesterday's holdings.
  3. Mark the account to today's close.
  4. Ask the policy for tomorrow's position, using data up to today.
  5. Turn the target position into a share order and fill it at today's
     close through the broker.
  6. Write the decision, order, fill and end-of-day snapshot to the ledger
     in one transaction.

Run over a past period, the same loop is a replay: tests check that its
equity curve matches the environment's for long-or-cash strategies. The
one known difference is shorts: the paper trader rebalances a short back
to exactly -100% of equity every day (paying for that trade), while the
environment treats a held short as needing no trade.
"""

import uuid

import numpy as np
import pandas as pd

from src.execution.broker import SimulatedBroker
from src.execution.orders import Order, Side

MIN_TRADE_FRACTION = 1e-9  # ignore trades smaller than this share of equity


class PaperTrader:
    def __init__(self, run_id, strategy_name, action_fn, env, prices: pd.Series, symbol: str,
                 broker: SimulatedBroker, ledger, settings: dict, risk_free_annual=None):
        """
        Args:
            run_id: Name of this run in the ledger.
            strategy_name: Display name of the policy.
            action_fn: Policy, action_fn(observation) -> 0, 1 or 2. Policies
                that read env.current_step (rule-based baselines) see the
                step being decided.
            env: StockTradingEnv over the processed data; used to build
                observations exactly as in training and evaluation.
            prices: Adjusted close prices indexed by date string.
            symbol: Ticker traded.
            broker: Where orders are filled.
            ledger: src.execution.ledger.Ledger.
            settings: Stored with the run; a run id cannot be reused with
                different settings.
            risk_free_annual: Optional array, one lagged rate per row of env.df.
        """
        self.run_id = run_id
        self.action_fn = action_fn
        self.env = env
        self.prices = prices
        self.symbol = symbol
        self.broker = broker
        self.ledger = ledger
        self.dates = [str(d) for d in env.df["date"]]
        self.row_of = {d: i for i, d in enumerate(self.dates)}
        self.risk_free = np.zeros(len(self.dates)) if risk_free_annual is None else np.asarray(risk_free_annual)
        ledger.ensure_run(run_id, strategy_name, settings)
        self._restore()

    def _restore(self):
        """Resume from the ledger's latest snapshot, if this run has one."""
        snapshot = self.ledger.last_snapshot(self.run_id)
        if snapshot is not None:
            _, cash, shares, _, _ = snapshot
            self.broker.cash = cash
            self.broker.positions = {self.symbol: shares} if shares else {}
        decision = self.ledger.last_decision(self.run_id)
        self.last_date = decision[0] if decision else None
        self.position = (decision[1] - 1) if decision else 0

    def run_day(self, date: str) -> dict:
        date = str(date)
        if date not in self.row_of:
            raise KeyError(f"{date} is not a trading day in the data")
        if self.ledger.has_decision(self.run_id, date):
            return {"date": date, "status": "skipped"}
        if self.last_date is not None and self.row_of[date] <= self.row_of[self.last_date]:
            raise ValueError(f"{date} is not after the last processed day {self.last_date}")
        row = self.row_of[date]
        if row + 1 < self.env.lookback:
            raise ValueError(f"{date} is inside the first {self.env.lookback} lookback rows")

        price = float(self.prices.loc[date])
        if self.last_date is not None:
            previous_price = float(self.prices.loc[self.last_date])
            self.broker.accrue_daily({self.symbol: previous_price}, float(self.risk_free[row]))
        equity = self.broker.equity({self.symbol: price})

        # Decide tomorrow's position from data up to and including today.
        step = row + 1
        self.env.current_step = step
        action = int(self.action_fn(self.env.observation_at(step, self.position)))
        target_weight = float(action - 1)

        current_shares = self.broker.positions.get(self.symbol, 0.0)
        target_shares = target_weight * equity / price
        delta = target_shares - current_shares
        orders, fills = [], []
        if abs(delta) * price > MIN_TRADE_FRACTION * max(equity, 1.0):
            order = Order(order_id=str(uuid.uuid4()), date=date, symbol=self.symbol,
                          side=Side.BUY if delta > 0 else Side.SELL, quantity=abs(delta))
            orders.append(order)
            fills.append(self.broker.submit(order, price))

        shares = self.broker.positions.get(self.symbol, 0.0)
        snapshot = (self.broker.cash, shares, price, equity)
        with self.ledger.transaction() as conn:
            self.ledger.record_day(conn, self.run_id, date, action, target_weight, snapshot, orders, fills)

        self.last_date = date
        self.position = action - 1
        return {"date": date, "status": "done", "action": action, "equity": equity,
                "orders": len(orders)}

    def run_period(self, start=None, end=None):
        """run_day for every trading day in [start, end] that can be decided."""
        first = self.env.lookback - 1
        days = self.dates[first:]
        if start:
            days = [d for d in days if d >= start]
        if end:
            days = [d for d in days if d <= end]
        return [self.run_day(d) for d in days]
