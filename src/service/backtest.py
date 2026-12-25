"""
Backtests that use exactly the live trading code.

A backtest creates a throwaway portfolio in an in-memory database and
trades it day by day with `trade_portfolio_day`, the same function the
live service uses, so a backtest and a live portfolio with the same
configuration produce the same ledger. Prices come from the service's
price cache, downloading (and caching) whatever is missing.
"""

from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Callable, List, Optional

import numpy as np
import pandas as pd

from src.service.analytics import RISK_FREE_SERIES, performance, risk_free_daily
from src.service.code_strategy import CodeStrategy, PrecomputedStrategy
from src.service.config import PortfolioConfig
from src.service.daily import CachedMarketData, calendar_days_for, trade_portfolio_day
from src.service.market_data import MarketData, PriceHistory, clean_history
from src.service.store import Store
from src.service.strategies import get_strategy

MAX_YEARS = 15
BENCHMARK = "SPY"
WARMUP_TRADING_DAYS = 300  # price history before the start, for strategy lookbacks


GRADES = {"green": "Good", "yellow": "Fine", "orange": "Danger", "red": "Fail"}
GRADE_MIN_DAYS = 252  # under a year of trading days is too short to judge
DRAWDOWN_TOLERANCE = 0.01  # a drawdown this close to SPY's counts as the same


def grade(summary: dict) -> Optional[dict]:
    """A colour for a backtest, judged against SPY over the same days.

    Green when its Sharpe is at least SPY's, yellow at half of it, orange at
    a quarter, red below that or when it did no better than cash (Sharpe at
    or below zero). A max drawdown more than a point deeper than SPY's drops
    it one colour. None for backtests under a year, or saved before SPY's
    Sharpe was recorded."""
    sharpe, spy = summary.get("sharpe"), summary.get("benchmark_sharpe")
    if sharpe is None or spy is None or summary.get("days", 0) < GRADE_MIN_DAYS:
        return None
    sharpe, spy = round(sharpe, 2), round(spy, 2)  # as shown: SPY held through a backtest pays a fee and still ties
    if sharpe <= 0:
        return {"level": "red", "label": GRADES["red"],
                "reason": f"Sharpe {sharpe:.2f}: no better than holding T-bills"}
    ratio = 1.0 if spy <= 0 else sharpe / spy
    levels = list(GRADES)
    step = 0 if ratio >= 1 else 1 if ratio >= 0.5 else 2 if ratio >= 0.25 else 3
    reason = f"Sharpe {sharpe:.2f} vs SPY {spy:.2f}" + ("" if spy <= 0 else f" ({ratio:.0%} of SPY's)")
    deeper = summary["max_drawdown"] < summary["benchmark_max_drawdown"] - DRAWDOWN_TOLERANCE
    if deeper:
        step = min(step + 1, 3)
        reason += f"; worst drawdown {summary['max_drawdown']:.0%} vs SPY {summary['benchmark_max_drawdown']:.0%}"
    return {"level": levels[step], "label": GRADES[levels[step]], "reason": reason}


class BacktestError(ValueError):
    pass


LONGEST_CLOSURE = pd.Timedelta(days=7)  # NYSE since 1950: 10 to 17 September 2001


def load_history(store: Store, market_data: Optional[MarketData], tickers, start: date, end: date,
                 warmup: int, need_bars: bool = False) -> PriceHistory:
    """Prices from `warmup` trading days before `start` to `end`.

    Served from the price cache when it holds enough history before the
    start, reaches the end and has no hole between (and, if `need_bars`,
    daily bars for every one of those days); otherwise downloaded (and cached).
    """
    padded = start - timedelta(days=calendar_days_for(max(warmup, WARMUP_TRADING_DAYS)))
    adjusted, close = store.load_prices(tickers, padded.isoformat(), end.isoformat())
    adjusted, close = adjusted.dropna(), close.dropna()
    cached_bars = store.load_bars(tickers, padded.isoformat(), end.isoformat())
    dividends = store.load_dividends(tickers, padded.isoformat(), end.isoformat()).reindex(close.index)
    cached = PriceHistory(adjusted, close, cached_bars, dividends)
    # Days cached before dividends were recorded (NULL) are downloaded again.
    enough = (not cached.close.empty and len(cached.close.loc[:pd.Timestamp(start)]) >= warmup
              and (end - cached.last_date).days <= 4 and not dividends.isna().any().any()
              and close.index.to_series().diff().max() <= LONGEST_CLOSURE)  # e.g. early and late years only
    if enough and need_bars:
        enough = all(not frame.reindex(close.index).isna().any().any() for frame in cached_bars.values())
    if not enough:
        if market_data is None:
            missing = "prices and daily bars" if need_bars else "prices"
            raise BacktestError(f"Not enough cached {missing} for {list(tickers)} from {start} to {end}")
        cached = CachedMarketData(store, market_data).history(tickers, padded, end)
    return clean_history(cached, tickers, end)


@dataclass
class Simulation:
    """What one configuration did, day by day, in a throwaway ledger."""

    curve: List[dict]      # per day: date, cash, equity, peak_equity, drawdown
    orders: List[dict]
    events: List[dict]     # risk rules that fired
    positions: List[dict]  # holdings after the last day


def simulate(config: PortfolioConfig, history: PriceHistory, days, store: Optional[Store] = None,
             strategy=None) -> Simulation:
    """Trade `config` on each of `days` with `trade_portfolio_day`, the live code.

    `history` must hold the warm-up before the first day; each day only sees
    prices up to itself. The config is assumed validated. Evaluations call
    this many times on one loaded history, so every run sees the same data.
    """
    strategy = strategy or get_strategy(config.strategy, store, config.strategy_params)
    history = history.select(config.tickers)  # once, not on every day
    if isinstance(strategy, CodeStrategy):
        # One sandbox run for every day; each day still sees prices up to itself only.
        strategy = PrecomputedStrategy(strategy, strategy.targets_for(history.adjusted, days))

    sim = Store("sqlite://")
    # The throwaway store holds no code strategies, so it gets a placeholder
    # name; the strategy actually traded is passed in explicitly below.
    sim.create_portfolio("backtest", replace(config, strategy="equal_weight", strategy_params={}), reason="backtest")
    for stamp in days:
        result = trade_portfolio_day(sim, "backtest", history.up_to(stamp.date()), source="backtest",
                                     strategy=strategy)
        if result.status == "failed":
            raise BacktestError(result.message)
    return Simulation(curve=sim.equity_curve("backtest"), orders=sim.recent_orders("backtest", limit=1_000_000),
                      events=sim.recent_risk_events("backtest", limit=1_000_000),
                      positions=sim.latest_positions("backtest"))


def run_backtest(config: PortfolioConfig, start: date, end: date, store: Store,
                 market_data: Optional[MarketData] = None, risk_free: Optional[Callable] = None) -> dict:
    """Trade `config` from `start` to `end`; return curve, metrics, trades and risk activity.

    `risk_free` fetches a FRED series; Sharpe and Sortino are then measured over the T-bill rate."""
    config = config.validate(store).pinned(store)
    if end <= start:
        raise BacktestError("end must be after start")
    if (end - start).days > 366 * MAX_YEARS:
        raise BacktestError(f"backtests are limited to {MAX_YEARS} years")
    tickers = list(config.tickers)
    strategy = get_strategy(config.strategy, store, config.strategy_params)
    warmup = max(strategy.lookback, 70)
    # SPY is always loaded as the benchmark, even when it is not traded; the
    # strategy itself only ever sees the portfolio's own tickers.
    loaded = tickers + ([BENCHMARK] if BENCHMARK not in tickers else [])
    history = load_history(store, market_data, loaded, start, end, warmup,
                           need_bars=getattr(strategy, "needs_bars", getattr(strategy, "uses_context", False)))
    days = history.close.index[(history.close.index >= pd.Timestamp(start))]
    if len(history.close.loc[:pd.Timestamp(start)]) < warmup:
        raise BacktestError(f"not enough price history before {start} for {config.strategy}")
    if len(days) < 2:
        raise BacktestError("fewer than two trading days in the period")

    rf, rf_note = risk_free_daily(risk_free, days)  # Sharpe is measured over it; idle cash earns it
    sim = simulate(config, history.with_cash_rate(rf * 252), days, store, strategy)
    curve, orders, events = sim.curve, sim.orders, sim.events
    values = [config.initial_cash] + [row["equity"] for row in curve]
    bench = history.adjusted[BENCHMARK].loc[days]
    bench_values = config.initial_cash * bench / bench.iloc[0]
    equal_returns = history.adjusted[tickers].loc[days].pct_change().fillna(0.0).mean(axis=1)
    equal = (equal_returns + 1).cumprod() * config.initial_cash

    traded = sum(abs(o["quantity"]) * (o["price"] or 0) for o in orders)
    rules = pd.Series([e["rule"] for e in events], dtype=object).value_counts().to_dict() if events else {}
    summary = {
        **performance(values, rf.to_numpy() * 252),
        "risk_free": rf_note or f"FRED {RISK_FREE_SERIES} (3-month T-bill)",
        "final_equity": values[-1],
        "orders": len(orders),
        "commission": float(sum(o["commission"] or 0 for o in orders)),
        "turnover_per_year": float(traded / np.mean(values) / (len(days) / 252)) if len(days) else 0.0,
        "risk_events": {k: int(v) for k, v in rules.items()},
        "execution": config.execution,
        "benchmark": BENCHMARK,
        "benchmark_return": float(bench_values.iloc[-1] / config.initial_cash - 1),
        "days": len(days),
    }
    bench_perf = performance([config.initial_cash, *bench_values], rf.to_numpy() * 252)
    summary["benchmark_sharpe"] = bench_perf.get("sharpe")
    summary["benchmark_max_drawdown"] = bench_perf.get("max_drawdown")
    return {
        "summary": summary,
        "curve": [{"date": row["date"], "equity": row["equity"], "drawdown": row["drawdown"],
                   "benchmark": float(b), "equal_weight": float(e)}
                  for row, b, e in zip(curve, bench_values, equal)],
        "orders": orders[:500],
        "risk_events": events[:500],
        "final_positions": sim.positions,
    }
