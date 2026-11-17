"""
Pre-trade risk engine: decides what a strategy is *allowed* to do.

Runs after the strategy and before any order exists. Its rules, in order:

1. Kill switch. If it is engaged (by hand through the API, or by a
   drawdown breach), the portfolio is moved entirely to cash and stays
   there until someone releases the switch. Nothing else is checked.
2. Maximum drawdown. If equity has fallen `max_drawdown` below its peak,
   the kill switch is engaged and the portfolio goes to cash.
3. Maximum daily loss. If equity fell `max_daily_loss` since the last
   close, no trades are made today: positions are frozen rather than
   chasing a volatile market.
4. Weight checks. Targets must be finite and non-negative (the service
   is long-only); each weight is capped at `max_weight` and the total
   scaled down to `max_gross_exposure`. Excess stays in cash.

Every rule that fires is returned as an event, so the ledger shows why
the portfolio differs from what the strategy asked for.
"""

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
import pandas as pd

from src.service.config import RiskLimits


@dataclass(frozen=True)
class RiskState:
    equity: float           # value of the portfolio at today's close, before trading
    peak_equity: float      # highest end-of-day equity so far, including today
    previous_equity: float  # equity at the previous run's close
    kill_switch: bool       # engaged before today


@dataclass(frozen=True)
class RiskEvent:
    rule: str
    detail: str


@dataclass
class RiskDecision:
    weights: Optional[pd.Series]  # None: do not trade today
    events: List[RiskEvent] = field(default_factory=list)
    engage_kill_switch: bool = False


def apply_risk(targets: pd.Series, state: RiskState, limits: RiskLimits) -> RiskDecision:
    cash_only = pd.Series(0.0, index=targets.index)

    if state.kill_switch:
        return RiskDecision(cash_only, [RiskEvent("kill_switch", "engaged; holding cash")])

    drawdown = 1.0 - state.equity / state.peak_equity
    if drawdown >= limits.max_drawdown:
        detail = f"drawdown {drawdown:.2%} >= limit {limits.max_drawdown:.2%}; moving to cash"
        return RiskDecision(cash_only, [RiskEvent("max_drawdown", detail)], engage_kill_switch=True)

    daily = state.equity / state.previous_equity - 1.0
    if daily <= -limits.max_daily_loss:
        detail = f"one-day loss {daily:.2%} breaches limit {limits.max_daily_loss:.2%}; no trades today"
        return RiskDecision(None, [RiskEvent("max_daily_loss", detail)])

    values = targets.to_numpy(dtype=float)
    if not np.all(np.isfinite(values)) or np.any(values < 0):
        detail = f"invalid targets {targets.round(4).to_dict()}; no trades today"
        return RiskDecision(None, [RiskEvent("invalid_targets", detail)])

    events = []
    weights = targets.astype(float)
    over = weights[weights > limits.max_weight + 1e-12]
    if not over.empty:
        events.append(RiskEvent("max_weight", f"capped {over.round(4).to_dict()} at {limits.max_weight:.0%}"))
        weights = weights.clip(upper=limits.max_weight)
    gross = weights.sum()
    if gross > limits.max_gross_exposure + 1e-12:
        events.append(RiskEvent("max_gross_exposure",
                                f"scaled exposure {gross:.2%} down to {limits.max_gross_exposure:.0%}"))
        weights = weights * (limits.max_gross_exposure / gross)
    return RiskDecision(weights, events)
