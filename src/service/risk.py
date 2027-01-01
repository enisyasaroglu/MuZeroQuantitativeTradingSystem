"""
Pre-trade risk engine: decides what a strategy is *allowed* to do.

Runs after the strategy and before any order exists. Rules, in order:

1. Kill switch. If engaged (by hand, or by a drawdown breach), the
   portfolio goes entirely to cash and stays there until released.
2. Maximum drawdown. Equity `max_drawdown` below its peak engages the
   kill switch and moves to cash.
3. Maximum daily loss. A one-day loss of `max_daily_loss` freezes trading
   for the day: positions are kept rather than chasing a volatile market,
   except that stop-losses still sell (a freeze never blocks protection).
4. Invalid targets. Non-finite or negative weights (the service is
   long-only) freeze trading for the day in the same way.
5. Stop-losses. An asset `stop_loss` below its highest close since the
   position was opened is sold, and kept out for `stop_cooldown_days`.
6. Per-asset cap: no weight above `max_weight`.
7. Asset-class caps: each class (equity, bond, commodity) scaled down to
   its limit in `class_limits`.
8. Volatility target: if the portfolio's expected volatility (last 60
   days' covariance) is above `target_volatility`, every weight is scaled
   down to aim at it. Never scaled up: no leverage.
9. Gross exposure: total weight at most `max_gross_exposure`.

Whatever is cut stays in cash. Every rule that fires is returned as an
event, so the record shows why the portfolio differs from what the
strategy asked for. The rebalancing band (skip small rebalances) is
applied afterwards, in the daily run, and never blocks a forced change
(kill switch, drawdown, stop-loss).
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

import numpy as np
import pandas as pd

from src.service.config import RiskLimits

TRADING_DAYS = 252


@dataclass(frozen=True)
class RiskState:
    equity: float           # value of the portfolio at today's close, before trading
    peak_equity: float      # highest end-of-day equity so far, including today
    previous_equity: float  # equity at the previous run's close
    kill_switch: bool       # engaged before today


@dataclass(frozen=True)
class RiskContext:
    """Market information some rules need; computed by the daily run."""

    covariance: Optional[pd.DataFrame] = None   # daily return covariance, recent window
    asset_classes: Dict[str, str] = field(default_factory=dict)
    stop_triggers: Dict[str, str] = field(default_factory=dict)  # symbol -> why, new today
    cooling_down: Set[str] = field(default_factory=set)          # stopped recently, still out
    current_weights: Dict[str, float] = field(default_factory=dict)  # holdings before trading


@dataclass(frozen=True)
class RiskEvent:
    rule: str
    detail: str
    symbol: Optional[str] = None


@dataclass
class RiskDecision:
    weights: Optional[pd.Series]  # None: do not trade today
    events: List[RiskEvent] = field(default_factory=list)
    engage_kill_switch: bool = False
    forced: bool = False          # must trade even inside the rebalancing band


def expected_volatility(weights: pd.Series, covariance: pd.DataFrame) -> float:
    w = weights.reindex(covariance.index).fillna(0.0).to_numpy()
    return float(np.sqrt(max(w @ covariance.to_numpy() @ w, 0.0) * TRADING_DAYS))


def apply_risk(targets: pd.Series, state: RiskState, limits: RiskLimits,
               context: RiskContext = RiskContext()) -> RiskDecision:
    cash_only = pd.Series(0.0, index=targets.index)

    if state.kill_switch:
        return RiskDecision(cash_only, [RiskEvent("kill_switch", "engaged; holding cash")], forced=True)

    drawdown = 1.0 - state.equity / state.peak_equity
    if drawdown >= limits.max_drawdown:
        detail = f"drawdown {drawdown:.2%} >= limit {limits.max_drawdown:.2%}; moving to cash"
        return RiskDecision(cash_only, [RiskEvent("max_drawdown", detail)], engage_kill_switch=True, forced=True)

    daily = state.equity / state.previous_equity - 1.0
    if daily <= -limits.max_daily_loss:
        detail = f"one-day loss {daily:.2%} breaches limit {limits.max_daily_loss:.2%}; no trades today"
        return _frozen(RiskEvent("max_daily_loss", detail), targets.index, context)

    values = targets.to_numpy(dtype=float)
    if not np.all(np.isfinite(values)) or np.any(values < 0):
        detail = f"invalid targets {targets.round(4).to_dict()}; no trades today"
        return _frozen(RiskEvent("invalid_targets", detail), targets.index, context)

    events: List[RiskEvent] = []
    weights = targets.astype(float).copy()
    forced = False

    for symbol, why in context.stop_triggers.items():
        events.append(RiskEvent("stop_loss", why, symbol))
        weights[symbol] = 0.0
        forced = True
    for symbol in sorted(context.cooling_down - set(context.stop_triggers)):
        if weights.get(symbol, 0.0) > 0:
            events.append(RiskEvent("stop_cooldown", f"{symbol} kept out after a recent stop-loss", symbol))
            weights[symbol] = 0.0

    over = weights[weights > limits.max_weight + 1e-12]
    if not over.empty:
        events.append(RiskEvent("max_weight", f"capped {over.round(4).to_dict()} at {limits.max_weight:.0%}"))
        weights = weights.clip(upper=limits.max_weight)

    for asset_class, limit in sorted(limits.class_limits.items()):
        members = [s for s in weights.index if context.asset_classes.get(s) == asset_class]
        total = weights[members].sum() if members else 0.0
        if total > limit + 1e-12:
            weights[members] *= limit / total
            events.append(RiskEvent("class_limit", f"{asset_class} {total:.1%} scaled to {limit:.0%}"))

    if limits.target_volatility and context.covariance is not None and weights.sum() > 0:
        vol = expected_volatility(weights, context.covariance)
        if vol > limits.target_volatility:
            weights *= limits.target_volatility / vol
            events.append(RiskEvent("volatility_target",
                                    f"expected volatility {vol:.1%} scaled to {limits.target_volatility:.0%}"))

    gross = weights.sum()
    if gross > limits.max_gross_exposure + 1e-12:
        events.append(RiskEvent("max_gross_exposure",
                                f"scaled exposure {gross:.2%} down to {limits.max_gross_exposure:.0%}"))
        weights = weights * (limits.max_gross_exposure / gross)
    return RiskDecision(weights, events, forced=forced)


def _frozen(reason: RiskEvent, symbols, context: RiskContext) -> RiskDecision:
    """No trading today, except that stop-losses still sell: every other holding is kept as it is."""
    events = [reason]
    if not context.stop_triggers:
        return RiskDecision(None, events)
    held = pd.Series(context.current_weights, dtype=float).reindex(symbols).fillna(0.0)
    for symbol, why in context.stop_triggers.items():
        events.append(RiskEvent("stop_loss", why, symbol))
        held[symbol] = 0.0
    return RiskDecision(held, events, forced=True)


def stop_loss_checks(adjusted: pd.DataFrame, holding_since: Dict[str, Optional[str]],
                     stop_loss: float) -> Dict[str, str]:
    """Positions now `stop_loss` or more below their highest close since bought.

    Uses adjusted prices, so a dividend payment is not mistaken for a fall.
    """
    triggers = {}
    for symbol, since in holding_since.items():
        if since is None or symbol not in adjusted.columns:
            continue
        history = adjusted[symbol].loc[pd.Timestamp(since):]
        peak, last = float(history.max()), float(history.iloc[-1])
        fall = 1.0 - last / peak
        if fall >= stop_loss:
            triggers[symbol] = f"{symbol} {fall:.1%} below its high of {peak:.2f} since {since} (stop {stop_loss:.0%})"
    return triggers
