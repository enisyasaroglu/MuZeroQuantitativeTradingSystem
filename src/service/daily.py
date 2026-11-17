"""
The daily trading run: one decision per portfolio per finished session.

For each portfolio, after the close of day d:

    prices up to d -> strategy -> target weights
                   -> risk engine -> approved weights (or no trade)
                   -> orders -> broker fills at d's close
                   -> ledger (one transaction)

Guarantees:
  * No look-ahead: the strategy only sees rows up to d (PriceHistory.up_to).
  * Idempotent: a day already in the ledger is skipped, so the job can be
    run every hour, rerun after a crash, or run twice by mistake.
  * Isolated: one portfolio failing does not stop the others; the failure
    is logged and the run reports it.
  * Incomplete data is never traded: see market_data.clean_history.

The fill model is market-on-close: decided at the close and filled at that
close, the same simplification as the research code. A real broker order
has to be sent before the close; see docs/service.md.
"""

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from src.env.costs import CostModel
from src.execution.broker import SimulatedBroker
from src.service.config import Settings
from src.service.market_data import MarketData, PriceHistory, clean_history, last_finished_session
from src.service.rebalance import plan_orders
from src.service.risk import RiskState, apply_risk
from src.service.store import DayRecord, Store
from src.service.strategies import get_strategy

log = logging.getLogger("trading.daily")


@dataclass(frozen=True)
class DayResult:
    portfolio_id: str
    date: Optional[str]
    status: str  # completed / skipped / failed
    message: str


def portfolio_settings(settings: Settings, strategy: str) -> dict:
    """What defines a portfolio; changing any of it needs a new portfolio id."""
    return {"strategy": strategy, "tickers": list(settings.tickers), "initial_cash": settings.initial_cash,
            "fee_rate": settings.fee_rate, "slippage": settings.slippage,
            "risk": settings.risk.__dict__}


def ensure_portfolios(store: Store, settings: Settings):
    for name in settings.strategies:
        get_strategy(name)  # fail fast on a typo in TRADING_STRATEGIES
        store.ensure_portfolio(name, name, settings.initial_cash, portfolio_settings(settings, name))


def trade_portfolio_day(store: Store, settings: Settings, portfolio_id: str, history: PriceHistory,
                        source: str = "live") -> DayResult:
    """Run one portfolio for the last day in `history`."""
    day = history.last_date.isoformat()
    if store.has_day(portfolio_id, day):
        return DayResult(portfolio_id, day, "skipped", "already recorded")

    portfolio = store.portfolio(portfolio_id)
    strategy = get_strategy(portfolio["strategy"])
    state = store.state(portfolio_id)
    if state.date is not None and state.date > day:
        return DayResult(portfolio_id, day, "skipped", f"ledger is already at {state.date}")

    prices = history.close.iloc[-1]
    costs = CostModel(fee_rate=settings.fee_rate, slippage=settings.slippage)
    broker = SimulatedBroker(state.cash, costs, state.positions)
    equity_before = broker.equity(prices)
    risk_state = RiskState(equity=equity_before, peak_equity=max(state.peak_equity, equity_before),
                           previous_equity=state.equity, kill_switch=bool(portfolio["kill_switch"]))

    wanted = strategy.target_weights(history.adjusted)
    decision = apply_risk(wanted, risk_state, settings.risk)

    planned = []
    if decision.weights is not None:
        planned = plan_orders(portfolio_id, day, decision.weights, broker.positions, prices, equity_before,
                              cost_rate=settings.fee_rate + settings.slippage,
                              min_trade_value=settings.risk.min_trade_value)
    fills = [broker.submit(order, float(prices[order.symbol])) for order in planned]
    equity_after = broker.equity(prices)

    store.record_day(DayRecord(
        portfolio_id=portfolio_id, date=day, source=source, cash=broker.cash, equity=equity_after,
        peak_equity=max(risk_state.peak_equity, equity_after),
        positions=broker.positions, prices={s: float(p) for s, p in prices.items()},
        strategy_weights={s: float(w) for s, w in wanted.items()},
        approved_weights=None if decision.weights is None else {s: float(w) for s, w in decision.weights.items()},
        risk_events=decision.events, orders=planned, fills=fills,
        engage_kill_switch=decision.events[0].detail if decision.engage_kill_switch else None,
    ))
    return DayResult(portfolio_id, day, "completed", f"{len(planned)} orders, equity {equity_after:,.2f}")


def _safe_trade(store, settings, portfolio_id, history, source) -> DayResult:
    try:
        result = trade_portfolio_day(store, settings, portfolio_id, history, source)
    except Exception as exc:  # one portfolio must not stop the others
        log.exception("portfolio %s failed on %s", portfolio_id, history.last_date)
        store.log_run(portfolio_id, history.last_date.isoformat(), "failed", f"{type(exc).__name__}: {exc}")
        return DayResult(portfolio_id, history.last_date.isoformat(), "failed", str(exc))
    if result.status == "skipped":
        log.debug("%s %s skipped: %s", portfolio_id, result.date, result.message)
    else:
        log.info("%s %s %s: %s", portfolio_id, result.date, result.status, result.message)
    return result


def _download(settings: Settings, market_data: MarketData, start: date, cutoff: date) -> PriceHistory:
    raw = market_data.history(settings.tickers, start, cutoff)
    return clean_history(raw, settings.tickers, cutoff)


def calendar_days_for(trading_days: int) -> int:
    return int(trading_days * 1.5) + 10


def run_daily(store: Store, settings: Settings, market_data: MarketData,
              now: Optional[datetime] = None) -> List[DayResult]:
    """Trade every portfolio on the latest finished session, if not done yet."""
    ensure_portfolios(store, settings)
    cutoff = last_finished_session(now or datetime.now(timezone.utc))
    if all(store.has_day(name, cutoff.isoformat()) for name in settings.strategies):
        return [DayResult(name, cutoff.isoformat(), "skipped", "already recorded") for name in settings.strategies]
    start = cutoff - timedelta(days=calendar_days_for(settings.history_days))
    history = _download(settings, market_data, start, cutoff)
    return [_safe_trade(store, settings, name, history, "live") for name in settings.strategies]


def backfill(store: Store, settings: Settings, market_data: MarketData, start: date,
             now: Optional[datetime] = None) -> List[DayResult]:
    """Replay every past session from `start` as if the service had been running.

    Each day only sees prices up to that day, so this is an honest
    simulation, but it is a simulation: those days are stored with
    source "backfill" and the dashboard shows where live trading began.
    """
    ensure_portfolios(store, settings)
    cutoff = last_finished_session(now or datetime.now(timezone.utc))
    history = _download(settings, market_data, start - timedelta(days=calendar_days_for(settings.history_days)),
                        cutoff)
    results = []
    for stamp in history.close.index[history.close.index >= str(start)]:
        window = history.up_to(stamp.date())
        for name in settings.strategies:
            if not store.has_day(name, stamp.date().isoformat()):
                results.append(_safe_trade(store, settings, name, window, "backfill"))
    return results
