"""
Trading cost model shared by the single-asset and multi-asset environments.

One step of a daily-rebalanced portfolio with weights w (positive = long,
negative = short; the rest of the capital is cash) earns, in simple
return terms:

    gross   = sum_i w_i * R_i                    asset returns
    + cash  = max(0, 1 - sum of long weights) * rf_daily
    - borrow = sum of |short weights| * borrow_daily

and pays a turnover charge of (fee_rate + slippage) per unit of weight
traded. The turnover charge is subtracted in log space, which is how the
original environment charged its fee, so the default model reproduces the
October results exactly.

Assumptions (stated, not hidden):
* Cash earns the risk-free rate supplied for that day (0 by default).
* Short sale proceeds earn nothing; the borrow fee is charged on the
  short notional.
* Slippage is a flat number of basis points per unit traded, on top of the
  commission-like fee. Nothing depends on trade size or liquidity, which
  is reasonable for small orders in liquid ETFs and nothing else.
"""

from dataclasses import dataclass

import numpy as np

TRADING_DAYS_PER_YEAR = 252


@dataclass(frozen=True)
class CostModel:
    """Per-trade and per-day costs. Rates are fractions (0.001 = 0.1%)."""

    fee_rate: float = 0.001             # per unit of weight traded
    slippage: float = 0.0               # per unit of weight traded
    borrow_rate_annual: float = 0.0     # on short notional
    earn_cash_interest: bool = False    # use the supplied risk-free rate

    def __post_init__(self):
        for name in ("fee_rate", "slippage", "borrow_rate_annual"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} cannot be negative")

    @property
    def trade_cost_rate(self) -> float:
        return self.fee_rate + self.slippage

    def step_log_return(self, weights, asset_simple_returns, previous_weights,
                        rf_annual: float = 0.0) -> tuple:
        """Net log return of one step and its parts.

        Args:
            weights: Target weights held over this step.
            asset_simple_returns: Simple return of each asset over the step.
            previous_weights: Weights held before trading (after drift).
            rf_annual: Annual risk-free rate for this day, as a fraction.

        Returns:
            (net_log_return, details) where details holds gross, cash,
            borrow, turnover and trade_cost, all as fractions.
        """
        w = np.atleast_1d(np.asarray(weights, dtype=np.float64))
        r = np.atleast_1d(np.asarray(asset_simple_returns, dtype=np.float64))
        w_prev = np.atleast_1d(np.asarray(previous_weights, dtype=np.float64))

        gross = float(w @ r)
        long_exposure = float(np.clip(w, 0, None).sum())
        short_exposure = float(-np.clip(w, None, 0).sum())
        cash = max(0.0, 1.0 - long_exposure) * (rf_annual if self.earn_cash_interest else 0.0) / TRADING_DAYS_PER_YEAR
        borrow = short_exposure * self.borrow_rate_annual / TRADING_DAYS_PER_YEAR

        growth = max(1.0 + gross + cash - borrow, 0.01)  # floor: a >99% one-day loss is impossible here
        turnover = float(np.abs(w - w_prev).sum())
        trade_cost = self.trade_cost_rate * turnover
        net = float(np.log(growth)) - trade_cost
        return net, {"gross": gross, "cash": cash, "borrow": borrow,
                     "turnover": turnover, "trade_cost": trade_cost}


def drifted_weights(weights, asset_simple_returns, net_simple_return):
    """Weights after one step of price moves, before any rebalancing.

    A 50/50 portfolio where one asset rises 10% no longer holds 50/50; the
    next trade must be measured from these drifted weights.
    net_simple_return is the portfolio's growth from the same moves (plus
    cash interest), before fees: fees shrink every holding in proportion
    and leave the weights unchanged.
    """
    w = np.atleast_1d(np.asarray(weights, dtype=np.float64))
    r = np.atleast_1d(np.asarray(asset_simple_returns, dtype=np.float64))
    denom = 1.0 + net_simple_return
    if denom <= 0:
        return np.zeros_like(w)
    return w * (1.0 + r) / denom


# Named profiles used by the evaluation scripts.
COST_PROFILES = {
    # The assumptions every reported October result used.
    "baseline": CostModel(),
    # Closer to a retail ETF trader: 2 bp slippage, 0.5%/yr to borrow, and
    # idle cash earns the 3-month Treasury bill rate.
    "realistic": CostModel(fee_rate=0.001, slippage=0.0002,
                           borrow_rate_annual=0.005, earn_cash_interest=True),
    # A stress case: higher trading and borrowing costs.
    "high": CostModel(fee_rate=0.002, slippage=0.0005,
                      borrow_rate_annual=0.02, earn_cash_interest=True),
}
