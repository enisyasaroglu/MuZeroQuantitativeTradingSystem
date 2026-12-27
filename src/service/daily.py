"""
The daily trading run: one decision per portfolio per finished session.

For each active portfolio, after the close of day d:

    dividends going ex on d (to holders at d-1's close) and interest on cash -> credited
    orders decided on the previous session -> filled at d's close (next_close)
    prices up to d -> strategy -> target weights
                   -> risk engine -> approved weights (or no trade)
                   -> rebalancing schedule and band -> orders -> pending until d+1's close (next_close)
                                                    or filled at d's close (same_close)
                   -> ledger (one transaction)

Guarantees:
  * No look-ahead: strategy and risk only see rows up to d (PriceHistory.up_to).
  * Idempotent: a day already in the ledger is skipped, so the job can be
    run every hour, rerun after a crash, or run twice by mistake.
  * Isolated: one portfolio failing does not stop the others; the failure
    is logged and reported.
  * Incomplete data is never traded: see market_data.clean_history.

The same function trades live days, backfilled days and backtests, so all
three are computed identically.

Fills are market-on-close. With `execution="next_close"` (the default for
new portfolios) an order decided after day d's close is filled at the next
session's close, as a real order would be; `same_close` fills it at d's own
close, the optimistic simplification of the research code and of
portfolios created before the option existed. See docs/service.md.
"""

import logging
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from typing import Callable, List, Optional, Tuple

import pandas as pd

from src.env.costs import CostModel
from src.execution.broker import SimulatedBroker
from src.execution.orders import Fill, Order, Side
from src.service.alpaca import BUY_FRACTION, FINAL, KEY_ENV, SECRET_ENV, AlpacaPaper, in_order_window
from src.service.config import PortfolioConfig, Settings
from src.service.exchange_calendar import previous_session
from src.service.market_data import (DataError, MarketData, PriceHistory, clean_history, last_finished_session,
                                     session_final_at, suspect_prices)
from src.service.rebalance import plan_orders
from src.service.risk import RiskContext, RiskEvent, RiskState, apply_risk, stop_loss_checks
from src.service.store import DayRecord, Store
from src.service.strategies import StrategyContext, get_strategy
from src.service.universe import ASSET_CLASSES

log = logging.getLogger("trading.daily")
COVARIANCE_WINDOW = 60
# How long after a session's close its prices may still be missing before that is reported as an error.
DATA_GRACE = timedelta(hours=4)


@dataclass(frozen=True)
class DayResult:
    portfolio_id: str
    date: Optional[str]
    status: str  # completed / skipped / failed
    message: str
    notes: Tuple[str, ...] = ()  # what someone should know today (kill switch, reconcile, refused orders)
    equity: Optional[float] = None
    day_return: Optional[float] = None

# Risk rules whose firing is worth an alert, not just a line in the event log.
ALERT_RULES = ("max_drawdown", "max_daily_loss", "reconcile", "order_unfilled")


def risk_context(store: Store, portfolio_id: str, config: PortfolioConfig, history: PriceHistory,
                 positions: dict, equity_now: float) -> RiskContext:
    """What the risk rules need to know about the market and this portfolio."""
    limits = config.risk
    covariance = None
    if limits.target_volatility and len(history.adjusted) > 20:
        covariance = history.adjusted.pct_change().iloc[-COVARIANCE_WINDOW:].cov()

    triggers, cooling = {}, set()
    if limits.stop_loss:
        index = history.adjusted.index
        cutoff = index[max(len(index) - 1 - limits.stop_cooldown_days, 0)].date().isoformat()
        cooling = set(store.stops_since(portfolio_id, cutoff))
        held = {s: store.holding_since(portfolio_id, s) for s, q in positions.items() if q > 0 and s not in cooling}
        triggers = stop_loss_checks(history.adjusted, held, limits.stop_loss)
    prices = history.close.iloc[-1]
    current = {s: q * float(prices[s]) / equity_now for s, q in positions.items()} if equity_now > 0 else {}
    return RiskContext(covariance=covariance, asset_classes=ASSET_CLASSES,
                       stop_triggers=triggers, cooling_down=cooling, current_weights=current)


# A recorded close and the same day's close in today's data differing by more than
# this (either way) can only be a stock split or reverse split: Yahoo rescales every
# earlier close after one. Ordinary data revisions are far smaller; the smallest
# splits in practice are 6-for-5 (1.2) and 5-for-4 (1.25).
SPLIT_THRESHOLD = 1.09


def split_factors(store: Store, portfolio_id: str, since: Optional[str], history: PriceHistory) -> dict:
    """Per held symbol, the factor that puts its shares on today's price basis.

    The ledger recorded each position's close on day `since`; today's data
    holds the same day's close. If a split happened in between, Yahoo has
    rescaled that close (a 10-for-1 split divides it by 10), so the recorded
    shares are multiplied by recorded / current. A backtest that downloaded
    the whole period at once sees the same close twice, and nothing changes.
    """
    if since is None or pd.Timestamp(since) not in history.close.index:
        return {}
    now = history.close.loc[pd.Timestamp(since)]
    factors = {}
    for row in store.latest_positions(portfolio_id):
        symbol = row["symbol"]
        if symbol in now.index and now[symbol] > 0 and row["quantity"] > 0:
            factor = float(row["price"]) / float(now[symbol])
            if factor > SPLIT_THRESHOLD or factor < 1 / SPLIT_THRESHOLD:
                factors[symbol] = factor
    return factors


def income_for_day(history: PriceHistory, since: Optional[str], positions: dict, cash: float) -> list:
    """Dividends and interest earned since the last recorded day `since`, as
    (kind, symbol, amount). Holdings and cash are those at that day's close:
    an asset held then is paid every dividend going ex after it, up to today,
    and idle cash earns the T-bill rate for each session in between (a paused
    portfolio catches up when it resumes)."""
    if since is None:  # the first day: nothing was held
        return []
    index = history.close.index
    sessions = index[index > pd.Timestamp(since)]
    found = []
    if history.dividends is not None:
        paid = history.dividends.reindex(index=sessions, columns=list(positions)).fillna(0.0).sum()
        found += [("dividend", s, float(q * paid[s])) for s, q in sorted(positions.items())
                  if q > 0 and paid.get(s, 0.0) > 0]
    if history.cash_rate is not None and cash > 0:
        rate = history.cash_rate.reindex(sessions).fillna(0.0)
        interest = float(cash * (rate / 252.0).sum())
        if interest > 0:
            found.append(("interest", None, interest))
    return found


def is_rebalance_day(frequency: str, day: pd.Timestamp, previous: Optional[pd.Timestamp]) -> bool:
    """Daily: every session. Weekly or monthly: the first session of each week or month."""
    if frequency == "daily" or previous is None:
        return True
    if frequency == "weekly":
        return day.isocalendar()[:2] != previous.isocalendar()[:2]
    return (day.year, day.month) != (previous.year, previous.month)


def settle_pending(order: Order, broker: SimulatedBroker, price: float, day: str,
                   previous_session: Optional[str], kill_switch: bool) -> Tuple[str, Optional[Fill]]:
    """Fill an order decided on the previous session at today's close.

    Cancelled if it was decided on an older day (the portfolio was paused,
    so the decision is stale) or if it is a buy and the kill switch is on.
    Sells never exceed the holding; buys are cut to the cash available
    (prices may have risen since the order was sized), giving "partial".
    """
    if order.date != previous_session or (kill_switch and order.side == Side.BUY):
        return "cancelled", None
    if order.side == Side.SELL:
        quantity = min(order.quantity, broker.positions.get(order.symbol, 0.0))
    else:
        unit_cost = price * (1 + broker.cost_model.slippage + broker.cost_model.fee_rate)
        quantity = min(order.quantity, max(broker.cash, 0.0) / unit_cost)
    if quantity <= 1e-9:
        return "cancelled", None
    fill = broker.submit(replace(order, quantity=quantity), price)
    status = "filled" if quantity >= order.quantity * (1 - 1e-9) else "partial"
    return status, replace(fill, date=day)


def alpaca_settlement(client: AlpacaPaper, store: Store, portfolio_id: str, state, tickers, day: str):
    """Read back from the paper account what happened to the orders sent last time, and its
    cash and positions. Returns (broker, settled, fills, events); the account is the truth."""
    settled, fills, events = {}, [], []
    expected = dict(state.positions)
    for order in store.pending_orders(portfolio_id):
        found = client.order(order.order_id)
        if found is not None and found.status not in FINAL:
            client.cancel(order.order_id)  # a stale order must not fill later, unrecorded
        if found is None or found.filled_qty <= 0 or not found.filled_avg_price:
            settled[order.order_id] = "cancelled"
            why = "never reached Alpaca" if found is None else f"was not filled (Alpaca status: {found.status})"
            events.append(RiskEvent("order_unfilled", f"{order.side.value} {order.quantity:g} {order.symbol} {why}",
                                    order.symbol))
            continue
        settled[order.order_id] = "filled" if found.filled_qty >= order.quantity - 1e-9 else "partial"
        if settled[order.order_id] == "partial":
            events.append(RiskEvent("order_unfilled", f"{order.side.value} {order.symbol}: only {found.filled_qty:g} "
                                                      f"of {order.quantity:g} shares filled", order.symbol))
        signed = found.filled_qty if order.side == Side.BUY else -found.filled_qty
        fills.append(Fill(order.order_id, day, order.symbol, signed, found.filled_avg_price, 0.0, 0.0))
        expected[order.symbol] = expected.get(order.symbol, 0.0) + signed
    account = client.account()
    if account["trading_blocked"]:
        raise RuntimeError("the Alpaca paper account is blocked from trading")
    held = client.positions()
    positions = {s: q for s, q in held.items() if s in tickers and q != 0}
    for symbol in sorted(set(expected) | set(positions)):
        want, have = expected.get(symbol, 0.0), positions.get(symbol, 0.0)
        if abs(want - have) > 1e-6:
            events.append(RiskEvent("reconcile", f"{symbol}: the ledger expected {want:g} shares, the paper "
                                                 f"account holds {have:g}; using the account", symbol))
    others = sorted(s for s in held if s not in tickers)
    if others:
        events.append(RiskEvent("reconcile", f"the paper account also holds {others}, which this portfolio "
                                             "does not trade; they are not counted in its value"))
    broker = SimulatedBroker(account["cash"], CostModel(fee_rate=0.0, slippage=0.0), positions)
    return broker, settled, fills, events


def whole_shares(orders: List[Order], positions: dict) -> List[Order]:
    """Orders the opening auction accepts: buys rounded down to whole shares; a sale of the
    whole position sells all of it; other sales rounded down."""
    whole = []
    for order in orders:
        held = positions.get(order.symbol, 0.0)
        if order.side == Side.SELL and order.quantity >= held - 1e-9:
            quantity = float(int(held))
        else:
            quantity = float(int(order.quantity + 1e-9))
        if quantity >= 1:
            whole.append(replace(order, quantity=quantity, order_type="OPG"))
    return whole


def trade_portfolio_day(store: Store, portfolio_id: str, history: PriceHistory,
                        source: str = "live", strategy=None, alpaca: Optional[AlpacaPaper] = None) -> DayResult:
    """Run one portfolio for the last day in `history`.

    `strategy` overrides the configured one (backtests pass code strategies
    with their weights computed in advance). A portfolio linked to the Alpaca
    paper account trades live sessions only, through `alpaca`."""
    day = history.last_date.isoformat()
    if store.has_day(portfolio_id, day):
        return DayResult(portfolio_id, day, "skipped", "already recorded")

    portfolio = store.portfolio(portfolio_id)
    config = store.portfolio_config(portfolio_id)
    strategy = strategy or get_strategy(config.strategy, store, config.strategy_params)
    state = store.state(portfolio_id)
    if state.date is not None and state.date > day:
        return DayResult(portfolio_id, day, "skipped", f"ledger is already at {state.date}")

    tickers = list(config.tickers)
    history = history.select(tickers)
    prices = history.close.iloc[-1]
    on_alpaca = config.broker == "alpaca_paper"
    if on_alpaca and source != "live":
        return DayResult(portfolio_id, day, "skipped", "an Alpaca paper portfolio trades live sessions only")
    if on_alpaca and alpaca is None:
        raise RuntimeError(f"the Alpaca paper account is not configured: set {KEY_ENV} and {SECRET_ENV}")

    if on_alpaca:
        # The account applies dividends and splits itself and holds the real fills.
        broker, settled, fills, split_events = alpaca_settlement(alpaca, store, portfolio_id, state, tickers, day)
        income = []
    else:
        # Stock splits since the last recorded day: hold the same value in more (or fewer) shares.
        splits = split_factors(store, portfolio_id, state.date, history)
        held = {s: q * splits.get(s, 1.0) for s, q in state.positions.items()}
        split_events = [RiskEvent("split", f"{s}: shares x{f:g} to match a stock split since {state.date}", s)
                        for s, f in sorted(splits.items())]
        broker = SimulatedBroker(state.cash, CostModel(fee_rate=config.fee_rate, slippage=config.slippage), held)

        # Income first: it belongs to what was held at the last recorded close.
        income = income_for_day(history, state.date, held, state.cash)
        broker.cash += sum(amount for _, _, amount in income)

        # Orders decided on the previous session are filled first, at today's close.
        previous_session = history.close.index[-2].date().isoformat() if len(history.close) > 1 else None
        settled, fills = {}, []
        for order in store.pending_orders(portfolio_id):
            if order.symbol in splits:  # sized before the split
                order = replace(order, quantity=order.quantity * splits[order.symbol])
            status, fill = settle_pending(order, broker, float(prices[order.symbol]), day, previous_session,
                                          bool(portfolio["kill_switch"]))
            settled[order.order_id] = status
            if fill is not None:
                fills.append(fill)

    equity_before = broker.equity(prices)
    risk_state = RiskState(equity=equity_before, peak_equity=max(state.peak_equity, equity_before),
                           previous_equity=state.equity, kill_switch=bool(portfolio["kill_switch"]))

    if getattr(strategy, "uses_context", False):
        holdings = pd.Series({s: broker.positions.get(s, 0.0) * float(prices[s]) / equity_before
                              for s in tickers}) if equity_before > 0 else pd.Series(0.0, index=tickers)
        wanted = strategy.target_weights(history.adjusted, StrategyContext(history, holdings))
    else:
        wanted = strategy.target_weights(history.adjusted)
    context = risk_context(store, portfolio_id, config, history, broker.positions, equity_before)
    decision = apply_risk(wanted, risk_state, config.risk, context)
    decision.events.extend(split_events)

    trade = decision.weights is not None
    index = history.close.index
    scheduled = is_rebalance_day(config.risk.rebalance_frequency, index[-1], index[-2] if len(index) > 1 else None)
    invested = any(q > 0 for q in broker.positions.values())
    if trade and not scheduled and not decision.forced and invested:
        trade = False  # between rebalancing days: hold; targets are still recorded
    band = config.risk.rebalance_band
    if trade and band > 0 and not decision.forced and broker.positions:
        current = {s: q * float(prices[s]) / equity_before for s, q in broker.positions.items()}
        drift = max(abs(current.get(s, 0.0) - float(decision.weights.get(s, 0.0)))
                    for s in set(current) | set(decision.weights.index))
        if drift < band:
            trade = False
            decision.events.append(RiskEvent("rebalance_band",
                                             f"largest drift {drift:.1%} is inside the {band:.0%} band; no trades"))

    planned = []
    if trade:
        planned = plan_orders(portfolio_id, day, decision.weights, broker.positions, prices, equity_before,
                              cost_rate=(1 - BUY_FRACTION) if on_alpaca else config.fee_rate + config.slippage,
                              min_trade_value=config.risk.min_trade_value)
        if on_alpaca:
            planned = whole_shares(planned, broker.positions)
    next_close = config.execution == "next_close"
    if not next_close:
        fills += [broker.submit(order, float(prices[order.symbol])) for order in planned]
    equity_after = broker.equity(prices)

    store.record_day(DayRecord(
        portfolio_id=portfolio_id, date=day, source=source, cash=broker.cash, equity=equity_after,
        peak_equity=max(risk_state.peak_equity, equity_after),
        positions=broker.positions, prices={s: float(p) for s, p in prices.items()},
        strategy_weights={s: float(w) for s, w in wanted.items()},
        approved_weights=None if decision.weights is None else {s: float(w) for s, w in decision.weights.items()},
        risk_events=decision.events, orders=planned, fills=fills,
        engage_kill_switch=decision.events[0].detail if decision.engage_kill_switch else None,
        order_status="pending" if next_close else "filled", settled=settled, income=income,
    ))
    placed = f"{len(planned)} orders for the next close" if next_close else f"{len(planned)} orders"
    notes = [f"{e.rule.replace('_', ' ')}: {e.detail}" for e in decision.events if e.rule in ALERT_RULES]
    if decision.engage_kill_switch:
        notes.insert(0, "kill switch engaged; the portfolio moves to cash")
    if on_alpaca:
        # Sent after the day is recorded: an order that fails to send is found missing at the
        # next settlement and recorded as cancelled, so the ledger never holds an unknown order.
        refused = []
        for order in planned:
            try:
                alpaca.submit(order.order_id, order.symbol, order.side.value, int(order.quantity))
            except Exception as exc:
                log.warning("%s: Alpaca refused %s: %s", portfolio_id, order.order_id, exc)
                refused.append(f"{order.symbol} ({exc})")
        placed = f"{len(planned) - len(refused)} orders sent to Alpaca for the next open"
        if refused:
            placed += f", {len(refused)} refused: {'; '.join(refused)}"
            notes.append(f"Alpaca refused {len(refused)} orders: {'; '.join(refused)}")
    return DayResult(portfolio_id, day, "completed", f"{len(fills)} fills, {placed}, equity {equity_after:,.2f}",
                     notes=tuple(notes), equity=equity_after,
                     day_return=equity_after / state.equity - 1 if state.equity else None)


def _safe_trade(store, portfolio_id, history, source, alpaca=None) -> DayResult:
    try:
        result = trade_portfolio_day(store, portfolio_id, history, source, alpaca=alpaca)
    except Exception as exc:  # one portfolio must not stop the others
        log.exception("portfolio %s failed on %s", portfolio_id, history.last_date)
        store.log_run(portfolio_id, history.last_date.isoformat(), "failed", f"{type(exc).__name__}: {exc}")
        return DayResult(portfolio_id, history.last_date.isoformat(), "failed", str(exc))
    if result.status != "skipped":
        log.info("%s %s %s: %s", portfolio_id, result.date, result.status, result.message)
    return result


class CachedMarketData:
    """Wraps a price source and saves every complete day it returns."""

    def __init__(self, store: Store, source: MarketData):
        self.store, self.source = store, source

    def history(self, tickers, start, end):
        raw = self.source.history(tickers, start, end)
        complete = raw.adjusted.notna().all(axis=1) & raw.close.notna().all(axis=1)
        stale = self._split_since_cached(raw, complete)
        self.store.save_prices(raw.adjusted[complete], raw.close[complete], raw.bars, raw.dividends)
        if stale:
            # Cached closes before this download are on the pre-split basis: drop them so
            # the next backtest downloads the whole period again, consistently.
            self.store.forget_prices(stale, before=raw.adjusted.index[complete][0].date().isoformat())
        return raw

    def _split_since_cached(self, raw: PriceHistory, complete: pd.Series) -> list:
        """Symbols that split inside this download and whose cached close on its first day
        is on another basis. Once the cache has been refreshed, later downloads that
        contain the same split find the cache on the new basis and leave it alone."""
        if raw.splits is None or not complete.any():
            return []
        split = raw.splits.fillna(0.0).ne(0.0).any()
        symbols = [s for s in split.index if split[s]]
        if not symbols:
            return []
        first = raw.close.index[complete][0]
        _, cached = self.store.load_prices(symbols, first.date().isoformat(), first.date().isoformat())
        stale = []
        for symbol in symbols:
            known = cached[symbol].dropna() if symbol in cached else pd.Series(dtype=float)
            if known.empty or abs(float(known.iloc[0]) / float(raw.close.at[first, symbol]) - 1) > 0.01:
                stale.append(symbol)
        return stale


def calendar_days_for(trading_days: int) -> int:
    return int(trading_days * 1.5) + 10


def _active(store: Store, settings: Settings) -> List[str]:
    store.ensure_defaults(settings.default_portfolios())
    return [p["portfolio_id"] for p in store.list_portfolios(active_only=True)]


def _universe(store: Store, portfolio_ids) -> List[str]:
    tickers = []
    for pid in portfolio_ids:
        tickers += [t for t in store.portfolio_config(pid).tickers if t not in tickers]
    return tickers


def _history_days(store: Store, settings: Settings, portfolio_ids) -> int:
    """Trading days of prices to load: the settings' default, or more if a strategy looks further back."""
    days = settings.history_days
    for pid in portfolio_ids:
        config = store.portfolio_config(pid)
        try:
            days = max(days, get_strategy(config.strategy, store, config.strategy_params).lookback + 5)
        except ValueError:
            pass  # an unknown strategy fails on its own day, with its own error
    return days


def missed_sessions(store: Store, portfolio_id: str, history: PriceHistory) -> list:
    """Sessions between the last recorded day and the newest one that were never traded because the
    service was not running. None for a new portfolio, for one on the Alpaca account (its orders
    cannot be sent in the past), or if its rules or switches changed meanwhile: it may have been
    paused on purpose, and past days must not be traded with settings chosen later."""
    last = store.state(portfolio_id).date
    if (last is None or store.portfolio_config(portfolio_id).broker == "alpaca_paper"
            or store.changed_since(portfolio_id, last)):
        return []
    index = history.close.index
    return list(index[(index > pd.Timestamp(last)) & (index < index[-1])])


def trading_record(store: Store, now: datetime, sessions: int = 20) -> List[dict]:
    """For each of the latest finished sessions, how many active portfolios traded it on the day
    ("live"), had it filled in later, are still missing it, or skipped it for good (later sessions
    are already recorded, as after a pause). Each portfolio counts from its first live day, so the
    simulated history before that is not reported as missed."""
    days = [last_finished_session(now)]
    while len(days) < sessions:
        days.append(previous_session(days[-1] - timedelta(days=1)))
    record = [{"date": d.isoformat(), "live": 0, "filled": 0, "missing": 0, "skipped": 0} for d in reversed(days)]
    for portfolio in store.list_portfolios(active_only=True):
        source = {row["date"]: row["source"] for row in store.equity_curve(portfolio["portfolio_id"])}
        first = min((d for d, s in source.items() if s == "live"), default=None)
        for day in record:
            if first is not None and day["date"] >= first:
                if day["date"] in source:
                    day["live" if source[day["date"]] == "live" else "filled"] += 1
                else:
                    day["missing" if day["date"] > max(source) else "skipped"] += 1
    return record


def run_daily(store: Store, settings: Settings, market_data: MarketData,
              now: Optional[datetime] = None, rates: Optional[Callable] = None,
              alpaca: Optional[AlpacaPaper] = None, alerts=None) -> List[DayResult]:
    """Trade every active portfolio on the latest finished session, if not done yet, after
    replaying any sessions missed while the service was off (recorded as "backfill").
    `rates` fetches a FRED series (alternative.fred_fetcher) for interest on cash;
    `alpaca` is the paper account for portfolios linked to it, which wait for
    Alpaca's order window (see alpaca.py); `alerts` (alerts.Alerts) reports
    failures, risk events that need attention, and a summary."""
    now = now or datetime.now(timezone.utc)
    try:
        results = _run_daily(store, settings, market_data, now, rates, alpaca)
    except Exception as exc:
        if alerts is not None:
            alerts.run_failed(last_finished_session(now).isoformat(), exc)
        raise
    if alerts is not None:
        alerts.after_run(results)
    if settings.backup_dir and any(r.status != "skipped" for r in results):
        _daily_backup(settings, last_finished_session(now).isoformat(), alerts)
    return results


def _daily_backup(settings, session: str, alerts) -> None:
    """Back up after a run that changed something; a failed backup is reported but never fails the run."""
    from src.service.backup import daily

    try:
        daily(settings.database_url, settings.backup_dir, session)
    except Exception as exc:
        log.exception("daily backup failed")
        if alerts is not None:
            alerts.send("urgent", "Daily backup failed", f"{type(exc).__name__}: {exc}", key=f"backup-failed:{session}")


def _run_daily(store, settings, market_data, now, rates, alpaca) -> List[DayResult]:
    cutoff = last_finished_session(now).isoformat()
    waiting, ids = [], []
    for pid in _active(store, settings):
        if store.has_day(pid, cutoff):
            continue
        if store.portfolio_config(pid).broker == "alpaca_paper" and not in_order_window(now):
            waiting.append(DayResult(pid, cutoff, "skipped", "waiting for Alpaca's order window (7pm to 9:28am ET)"))
        else:
            ids.append(pid)
    if not ids:
        return waiting or [DayResult(pid, cutoff, "skipped", "already recorded") for pid in _active(store, settings)]
    tickers = _universe(store, ids)
    session = last_finished_session(now)
    # Enough history for the oldest day still to be traded, not only for the newest.
    recorded = [store.state(pid).date for pid in ids]
    oldest = min([date.fromisoformat(d) for d in recorded if d] + [session])
    start = oldest - timedelta(days=calendar_days_for(_history_days(store, settings, ids)))
    raw = CachedMarketData(store, market_data).history(tickers, start, session)
    # Each portfolio is checked on its own assets only, so one stock's missing price (a halt, a
    # delisting) stops the portfolios that hold it, not every portfolio.
    ready, late, results = {}, {}, list(waiting)
    for pid in ids:
        try:
            history = clean_history(raw, list(store.portfolio_config(pid).tickers), session)
        except DataError as exc:
            results.append(DayResult(pid, cutoff, "failed", f"DataError: {exc}"))
            continue
        if history.last_date < session:
            late[pid] = history.last_date  # the session traded but its prices are not complete yet
            continue
        missed = missed_sessions(store, pid, history)
        since = store.state(pid).date if missed else None
        suspect = suspect_prices(history.close, since)
        if suspect:
            results.append(DayResult(pid, cutoff, "failed", f"DataError: suspicious prices, not traded: "
                                     f"{'; '.join(suspect.values())}. If the move is real, the next session "
                                     "confirms it and this day is then filled in"))
            continue
        ready[pid] = (history, missed)
    if late and len(late) == len(ids) and now >= session_final_at(session) + DATA_GRACE:
        raise DataError(f"prices for {cutoff} are still incomplete {DATA_GRACE.seconds // 3600} hours after the "
                        f"close (newest complete day {min(late.values())}); nothing was traded")
    for pid, newest in late.items():  # never trade an older day in the session's place
        if now < session_final_at(session) + DATA_GRACE:
            results.append(DayResult(pid, cutoff, "skipped", f"waiting for {cutoff}'s prices"))
        else:
            results.append(DayResult(pid, cutoff, "failed", f"DataError: prices for {cutoff} are still incomplete "
                                     f"for its assets (newest complete day {newest})"))
    rate = _cash_rate(rates, raw.close.index)
    caught_up = []
    for pid, (history, missed) in ready.items():
        if rate is not None:
            history = history.with_cash_rate(rate.reindex(history.close.index))
        for stamp in missed:
            caught_up.append(_safe_trade(store, pid, history.up_to(stamp.date()), "backfill"))
        results.append(_safe_trade(store, pid, history, "live", alpaca))
    return results + caught_up


def _cash_rate(rates: Optional[Callable], index) -> Optional[pd.Series]:
    """The T-bill rate for interest on cash, fetched once for every portfolio (None without a source)."""
    from src.service.analytics import TRADING_DAYS, risk_free_daily

    if rates is None:
        return None
    daily, note = risk_free_daily(rates, index)
    if note:
        log.warning("no interest on cash today: %s", note)
        return None
    return daily * TRADING_DAYS


def backfill(store: Store, settings: Settings, market_data: MarketData, start: date,
             now: Optional[datetime] = None, rates: Optional[Callable] = None) -> List[DayResult]:
    """Replay every past session from `start` as if the service had been running.

    Each day only sees prices up to that day, so this is an honest
    simulation, but it is a simulation: those days are stored with
    source "backfill" and the dashboard shows where live trading began.
    """
    ids = _active(store, settings)
    cutoff = last_finished_session(now or datetime.now(timezone.utc))
    raw = CachedMarketData(store, market_data).history(
        _universe(store, ids), start - timedelta(days=calendar_days_for(_history_days(store, settings, ids))), cutoff)
    rate = _cash_rate(rates, raw.close.index)
    # Each portfolio is cut to the days its own assets share, as in the daily run, so a recently
    # listed stock in one portfolio doesn't shorten every other portfolio's history.
    histories, results = {}, []
    for pid in ids:
        try:
            history = clean_history(raw, list(store.portfolio_config(pid).tickers), cutoff)
        except DataError as exc:
            results.append(DayResult(pid, cutoff.isoformat(), "failed", f"DataError: {exc}"))
            continue
        histories[pid] = history if rate is None else history.with_cash_rate(rate.reindex(history.close.index))
    for stamp in raw.close.index[raw.close.index >= str(start)]:
        for pid, history in histories.items():
            if stamp in history.close.index and not store.has_day(pid, stamp.date().isoformat()):
                results.append(_safe_trade(store, pid, history.up_to(stamp.date()), "backfill"))
    return results
