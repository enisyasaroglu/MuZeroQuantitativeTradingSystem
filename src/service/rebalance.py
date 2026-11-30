"""
Turn approved target weights into orders.

Target shares = weight x investable equity / close price. Investable
equity holds back the cost of trading, so fees and slippage never push
cash below zero. Sells are listed before buys, so a broker that settles
in order always has the cash for the buys. Small trades below
`min_trade_value` are skipped (they cost more in fees than they fix),
except that a position whose target is zero is always closed fully.
"""

from typing import Dict, List

import pandas as pd

from src.execution.orders import Order, Side


def plan_orders(portfolio_id: str, day: str, weights: pd.Series, positions: Dict[str, float],
                prices: pd.Series, equity: float, cost_rate: float, min_trade_value: float) -> List[Order]:
    investable = equity * (1.0 - cost_rate)
    orders = []
    for symbol in sorted(set(weights.index) | set(positions)):
        price = float(prices[symbol])
        target = float(weights.get(symbol, 0.0)) * investable / price
        delta = target - positions.get(symbol, 0.0)
        closing = target == 0.0 and delta != 0.0
        if not closing and abs(delta) * price < min_trade_value:
            continue
        side = Side.BUY if delta > 0 else Side.SELL
        orders.append(Order(f"{portfolio_id}:{day}:{symbol}", day, symbol, side, abs(delta)))
    return sorted(orders, key=lambda o: o.side != Side.SELL)
