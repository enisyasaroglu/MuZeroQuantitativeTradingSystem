"""
Strategy evaluation: several strategies compared under identical conditions.

Every strategy in an evaluation is traded by `simulate` (the live trading
code) on ONE loaded price history, over the same days, with the same
assets, money, costs, risk rules and fill timing. What differs is only the
strategy, so differences in the results come from the strategies.

Analyses, all computed from those runs:

  summary       return, CAGR, volatility, Sharpe, Sortino, Calmar, max
                drawdown, VaR/CVaR, win rate, beta/alpha/tracking error/
                information ratio against SPY, costs paid, turnover, exposure;
                95% block-bootstrap intervals for Sharpe and for the Sharpe
                difference against SPY and against the first strategy
  rolling       consecutive out-of-sample windows (e.g. 12 months): how
                consistent each strategy is, not just its overall number
  walk_forward  for strategies with settings: in each window, pick the
                settings with the best Sharpe over the preceding training
                period, trade them over the window, and join the windows;
                compared with simply keeping the default settings
  regimes       results in up- and downtrends (SPY against its 200-day
                average) and in calm and volatile markets (SPY's 20-day
                volatility against its one-year median); each day's regime
                is known at the previous close
  stress        named historical crises inside the period, and each
                strategy's worst 20 trading days
  monte_carlo   thousands of possible futures built from random blocks of the
                period's real daily returns (the same days for every series):
                the spread of 1, 3 and 5-year results, the worst falls, and
                the chances of losing money, of a 20% fall and of trailing SPY
  kelly         how much money the Kelly criterion would put in each strategy,
                how uncertain that is, what betting it all would have done, and
                a cautious size: half of the interval's low end, never borrowing
  costs         the same runs with costs multiplied (0x = before costs)
  sensitivity   each setting varied one at a time around its value

Sharpe, Sortino and alpha are measured over the 3-month Treasury bill
rate (FRED DTB3), the return of holding cash. Each strategy's Sharpe also
gets a deflated Sharpe ratio: the probability that it is above zero after
allowing for every strategy configuration tried in this database so far
(Bailey and Lopez de Prado, 2014). The prices and rates an evaluation used
are saved as a snapshot, so it can be rerun on exactly the same data.

Nothing here says a strategy will make money: past results, many of them
in-sample, with intervals that are usually wide. The report says so.
"""

import hashlib
import json
import os
import subprocess
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, timezone
from statistics import NormalDist
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.service.analytics import RISK_FREE_SERIES, performance, risk_free_daily
from src.service.backtest import BENCHMARK, BacktestError, MAX_YEARS, Simulation, load_history, simulate
from src.service.config import PortfolioConfig, RiskLimits
from src.service.market_data import MarketData, PriceHistory
from src.service.store import Store
from src.service.strategies import ALIASES, BUILT_IN, canonical_name, get_strategy
from src.service.universe import BY_TICKER

TRADING_DAYS = 252
SNAPSHOT_DIR = os.environ.get("TRADING_SNAPSHOT_DIR", os.path.join("data", "service", "snapshots"))
EULER_GAMMA = 0.5772156649015329
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAX_STRATEGIES = 8
MIN_WINDOW_DAYS = 20
SENSITIVITY_FACTORS = (0.5, 0.75, 1.25, 1.5)
# The default for evaluations: the strategy alone, without the portfolio
# safety rules. With the portfolio defaults, a 15% drawdown engages the
# kill switch and a strategy then sits in cash for the rest of the period,
# so the comparison mostly shows which strategy hit -15% first. Any rules
# can still be applied; they then apply to every strategy alike.
STRATEGY_ONLY = RiskLimits(max_weight=1.0, max_drawdown=1.0, max_daily_loss=1.0)

# Market crises, for the stress section. Dates are the usual peak-to-trough
# (or shock) windows of US equities; only those inside the period are shown.
STRESS_EVENTS = (
    ("Global financial crisis", "2008-09-15", "2009-03-09", "Lehman's failure to the market bottom"),
    ("US downgrade and euro crisis", "2011-07-22", "2011-10-03", "S&P cut the US rating; European debt fears"),
    ("China devaluation", "2015-08-17", "2015-08-25", "Yuan devaluation and a global sell-off"),
    ("Volatility shock", "2018-01-26", "2018-02-08", "Short-volatility products collapsed"),
    ("Q4 2018 sell-off", "2018-10-01", "2018-12-24", "Rate hikes and trade-war fears"),
    ("COVID-19 crash", "2020-02-19", "2020-03-23", "Pandemic: the fastest bear market on record"),
    ("2022 rate shock", "2022-01-03", "2022-10-12", "Inflation and rate hikes hit stocks and bonds together"),
    ("2025 tariff shock", "2025-04-02", "2025-04-08", "US tariff announcement and sell-off"),
)


# ---------- the request ----------

@dataclass(frozen=True)
class StrategySpec:
    strategy: str
    params: Dict[str, float] = field(default_factory=dict)
    label: str = ""


@dataclass(frozen=True)
class EvaluationSpec:
    """Everything that determines an evaluation's result (with the data and code)."""

    strategies: Tuple[StrategySpec, ...]
    start: date
    end: date
    tickers: Tuple[str, ...]
    initial_cash: float = 100_000.0
    fee_rate: float = 0.001
    slippage: float = 0.0002
    execution: str = "next_close"
    risk: RiskLimits = STRATEGY_ONLY
    window_months: int = 12        # rolling and walk-forward windows
    train_months: int = 24         # walk-forward: history used to choose settings
    cost_multipliers: Tuple[float, ...] = (0.0, 1.0, 2.0, 4.0)
    sensitivity: bool = True       # also needed for walk-forward
    bootstrap_samples: int = 2000
    bootstrap_block: int = 20
    monte_carlo_paths: int = 2000  # 0 = no Monte Carlo section
    seed: int = 0

    def config(self, item: StrategySpec, cost_multiplier: float = 1.0, params=None) -> PortfolioConfig:
        return PortfolioConfig(strategy=item.strategy, initial_cash=self.initial_cash,
                               fee_rate=self.fee_rate * cost_multiplier, slippage=self.slippage * cost_multiplier,
                               tickers=self.tickers, risk=self.risk, execution=self.execution,
                               strategy_params=dict(item.params if params is None else params))

    def to_dict(self) -> dict:
        record = asdict(self)
        record.update(start=self.start.isoformat(), end=self.end.isoformat(), tickers=list(self.tickers),
                      cost_multipliers=list(self.cost_multipliers),
                      strategies=[asdict(s) for s in self.strategies])
        return record

    @classmethod
    def from_dict(cls, record: dict) -> "EvaluationSpec":
        record = dict(record)
        record["strategies"] = tuple(StrategySpec(**s) for s in record["strategies"])
        record["start"] = date.fromisoformat(str(record["start"]))
        record["end"] = date.fromisoformat(str(record["end"]))
        record["tickers"] = tuple(record["tickers"])
        record["risk"] = RiskLimits(**record["risk"]) if "risk" in record else STRATEGY_ONLY
        if "cost_multipliers" in record:
            record["cost_multipliers"] = tuple(float(m) for m in record["cost_multipliers"])
        return cls(**record)


def prepare(spec: EvaluationSpec, store: Optional[Store] = None) -> EvaluationSpec:
    """Check the request and pin every strategy's settings and label."""
    if not 1 <= len(spec.strategies) <= MAX_STRATEGIES:
        raise ValueError(f"compare between 1 and {MAX_STRATEGIES} strategies")
    if spec.end <= spec.start:
        raise ValueError("end must be after start")
    if (spec.end - spec.start).days > 366 * MAX_YEARS:
        raise ValueError(f"evaluations are limited to {MAX_YEARS} years")
    if not 3 <= spec.window_months <= 36 or not 6 <= spec.train_months <= 60:
        raise ValueError("window_months must be 3-36 and train_months 6-60")
    if not spec.cost_multipliers or any(not 0 <= m <= 10 for m in spec.cost_multipliers):
        raise ValueError("cost multipliers must be between 0 and 10")
    if not 200 <= spec.bootstrap_samples <= 20_000 or not 1 <= spec.bootstrap_block <= 120:
        raise ValueError("bootstrap_samples must be 200-20000 and bootstrap_block 1-120")
    if spec.monte_carlo_paths and not 200 <= spec.monte_carlo_paths <= 20_000:
        raise ValueError("monte_carlo_paths must be 0 (off) or 200-20000")
    pinned, labels = [], set()
    for item in spec.strategies:
        config = spec.config(item).validate(store).pinned(store)
        label = item.label or describe_choice(config.strategy, config.strategy_params)
        if label in labels:
            raise ValueError(f"two strategies are labelled {label!r}; give them different labels")
        labels.add(label)
        pinned.append(StrategySpec(config.strategy, dict(config.strategy_params), label))
    multipliers = tuple(sorted(set(spec.cost_multipliers) | {1.0}))
    return replace(spec, strategies=tuple(pinned), cost_multipliers=multipliers)


def describe_choice(strategy: str, params: dict) -> str:
    if not params:
        return strategy
    return f"{strategy} (" + ", ".join(f"{k} {v:g}" for k, v in params.items()) + ")"


def variants(item: StrategySpec) -> List[Dict[str, float]]:
    """Settings to try around the chosen ones, one setting at a time."""
    cls = BUILT_IN.get(canonical_name(item.strategy))
    if cls is None:
        return []
    found = []
    for name, param in cls.PARAMS.items():
        base = item.params[name]
        for factor in SENSITIVITY_FACTORS:
            value = float(np.clip(base * factor, param.low, param.high))
            value = int(round(value)) if param.integer else round(value, 4)
            candidate = {**item.params, name: value}
            if value == base or candidate in found:
                continue
            try:
                cls(**candidate)
            except ValueError:  # e.g. a fast average no longer shorter than the slow one
                continue
            found.append(candidate)
    return found


# ---------- statistics ----------

def daily_returns(sim: Simulation, initial_cash: float) -> pd.Series:
    equity = pd.Series([r["equity"] for r in sim.curve], index=pd.to_datetime([r["date"] for r in sim.curve]))
    return equity.pct_change().fillna(equity.iloc[0] / initial_cash - 1.0)


def sharpe(returns, rf=0.0) -> float:
    """Annualised Sharpe of daily `returns` over the daily risk-free rate `rf` (aligned with them)."""
    returns = np.asarray(returns, dtype=float) - np.asarray(rf, dtype=float)
    if len(returns) < 2:
        return 0.0
    sd = returns.std(ddof=1)
    return 0.0 if sd < 1e-12 else float(returns.mean() / sd * np.sqrt(TRADING_DAYS))


def max_drawdown(returns) -> float:
    wealth = np.cumprod(1.0 + np.asarray(returns, dtype=float))
    peak = np.maximum.accumulate(np.concatenate([[1.0], wealth]))[1:]
    return float((wealth / peak - 1.0).min()) if len(wealth) else 0.0


def window_stats(returns: pd.Series, rf: pd.Series) -> dict:
    return {"total_return": float(np.prod(1.0 + returns.to_numpy()) - 1.0),
            "sharpe": sharpe(returns, rf.reindex(returns.index).to_numpy()),
            "max_drawdown": max_drawdown(returns), "days": int(len(returns))}


def annual_stats(returns: pd.Series, rf: pd.Series) -> dict:
    if len(returns) < 2:
        return {"days": int(len(returns))}
    return {"annual_return": float(returns.mean() * TRADING_DAYS),
            "volatility": float(returns.std(ddof=1) * np.sqrt(TRADING_DAYS)),
            "sharpe": sharpe(returns, rf.reindex(returns.index).to_numpy()), "days": int(len(returns))}


def kelly(excess) -> float:
    """Kelly's share of the money for daily returns over cash: mean / variance. Above 1 means borrowing."""
    excess = np.asarray(excess, dtype=float)
    variance = excess.var(ddof=1) if len(excess) > 1 else 0.0
    return 0.0 if variance < 1e-24 else float(excess.mean() / variance)


def kelly_report(excess: Dict[str, np.ndarray], rf: np.ndarray, samples: int, block: int, seed: int) -> dict:
    """Kelly's bet on each series, its 95% block-bootstrap interval, and a cautious size.

    Kelly grows money fastest only when the edge is known exactly. It is not, so the cautious size
    is half of the interval's low end, between 0 and 1: no edge that is clear, no bet. `at_full` is
    what holding the full bet, rebalanced daily and borrowing at the T-bill rate, would have done."""
    draws = block_bootstrap(excess, samples, block, seed, kelly)
    out = {}
    for key, values in excess.items():
        full, ci = kelly(values), interval(draws[key])
        row = {"full": full, "ci": ci, "cautious": float(np.clip(ci[0] / 2, 0.0, 1.0)), "at_full": None}
        if full > 0:
            path = np.maximum(rf + full * values, -1.0)  # a loss cannot exceed all the money
            row["at_full"] = {"annual_return": float(np.prod(1 + path) ** (TRADING_DAYS / len(path)) - 1),
                              "max_drawdown": max_drawdown(path)}
        out[key] = row
    return out


def block_bootstrap(series: Dict[str, np.ndarray], samples: int, block: int, seed: int,
                    measure: Callable[[np.ndarray], float] = sharpe) -> Dict[str, np.ndarray]:
    """`measure` (Sharpe) of each series on the same resampled days (circular blocks of
    consecutive days, which keeps short-range dependence); paired, so
    differences between series can be read from the same draws."""
    rng = np.random.default_rng(seed)
    n = len(next(iter(series.values())))
    out = {k: np.empty(samples) for k in series}
    for i in range(samples):
        starts = rng.integers(0, n, size=int(np.ceil(n / block)))
        idx = ((starts[:, None] + np.arange(block)[None, :]) % n).ravel()[:n]
        for key, values in series.items():
            out[key][i] = measure(values[idx])
    return out


MC_HORIZONS = {"1 year": 252, "3 years": 756, "5 years": 1260}
MC_PERCENTILES = (5, 25, 50, 75, 95)


def monte_carlo(series: Dict[str, np.ndarray], paths: int, block: int, seed: int, benchmark: str = BENCHMARK,
                horizons: Dict[str, int] = MC_HORIZONS) -> dict:
    """Possible futures, each stitched together from random blocks of `block` consecutive real days
    (circular), the same days for every series so the comparisons are paired. For each horizon:
    percentiles of the yearly return and of the worst fall, and the chances of ending below the
    start, of a fall of 20% or more on the way, and of ending behind the benchmark. Also a fan of
    growth percentiles every 21 trading days over the longest horizon. This assumes the future is
    made of pieces of this period's past: it cannot show a crisis unlike any in the data."""
    rng = np.random.default_rng(seed + 1)
    n = len(next(iter(series.values())))
    longest = max(horizons.values())
    starts = rng.integers(0, n, size=(paths, int(np.ceil(longest / block))))
    idx = ((starts[:, :, None] + np.arange(block)[None, None, :]) % n).reshape(paths, -1)[:, :longest]
    steps = list(range(20, longest, 21))
    finals: Dict[str, Dict[str, np.ndarray]] = {}
    out = {"paths": paths, "block_days": block, "history_days": n, "percentiles": list(MC_PERCENTILES),
           "horizons": {name: {} for name in horizons}, "fan": {"months": [s // 21 + 1 for s in steps], "series": {}}}
    for key, values in series.items():  # one series at a time: paths x days at once is memory-heavy
        growth = np.cumprod(1 + np.asarray(values, dtype=float)[idx], axis=1)
        finals[key] = {}
        for name, days in horizons.items():
            path = growth[:, :days]
            final = path[:, -1]
            worst = (path / np.maximum.accumulate(path, axis=1) - 1).min(axis=1)
            yearly = np.sign(final) * np.abs(final) ** (TRADING_DAYS / days) - 1
            finals[key][name] = final
            out["horizons"][name][key] = {
                "annual_return": {str(q): float(np.percentile(yearly, q)) for q in MC_PERCENTILES},
                "max_drawdown": {str(q): float(np.percentile(worst, q)) for q in MC_PERCENTILES},
                "p_loss": float((final < 1).mean()), "p_drawdown_20": float((worst <= -0.20).mean())}
        out["fan"]["series"][key] = {str(q): [float(v) for v in np.percentile(growth[:, steps], q, axis=0)]
                                     for q in MC_PERCENTILES}
    if benchmark in finals:
        for name in horizons:
            for key in series:
                if key != benchmark:
                    out["horizons"][name][key]["p_behind_benchmark"] = float(
                        (finals[key][name] < finals[benchmark][name]).mean())
    return out


def interval(draws: np.ndarray) -> List[float]:
    return [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))]


def deflated_sharpe(excess: np.ndarray, trials: int) -> dict:
    """Deflated Sharpe ratio (Bailey and Lopez de Prado, 2014).

    The best of `trials` strategies with no skill at all still shows a
    positive Sharpe by luck. `expected_max_sharpe` is that luck: the
    expected best Sharpe of `trials` such strategies over this many days
    (their Sharpe estimates vary by about 1/sqrt(days)). `probability` is
    the chance that the true Sharpe is above that bar, allowing for the
    returns' skew and fat tails. With one trial it is the probability
    that the Sharpe is above zero.
    """
    excess = np.asarray(excess, dtype=float)
    n = len(excess)
    sd = excess.std(ddof=1) if n > 2 else 0.0
    if sd < 1e-12:
        return {"trials": trials, "expected_max_sharpe": 0.0, "probability": None}
    sr = excess.mean() / sd  # per day
    normal = NormalDist()
    luck = 0.0
    if trials > 1:
        luck = np.sqrt(1.0 / n) * ((1 - EULER_GAMMA) * normal.inv_cdf(1 - 1 / trials)
                                   + EULER_GAMMA * normal.inv_cdf(1 - 1 / (trials * np.e)))
    z = (excess - excess.mean()) / sd
    skew, kurtosis = float(np.mean(z ** 3)), float(np.mean(z ** 4))
    spread = 1 - skew * sr + (kurtosis - 1) / 4 * sr ** 2
    probability = normal.cdf((sr - luck) * np.sqrt(n - 1) / np.sqrt(max(spread, 1e-12)))
    return {"trials": trials, "expected_max_sharpe": float(luck * np.sqrt(TRADING_DAYS)),
            "probability": float(probability)}


def with_defaults(strategy: str, params: dict) -> dict:
    """`params` with every setting the strategy has today: one added after a request was saved is at its default."""
    cls = BUILT_IN.get(canonical_name(strategy))
    if cls is None:
        return params
    filled = {**{k: p.default for k, p in cls.PARAMS.items()}, **ALIASES.get(strategy, ("", {}))[1], **params}
    return {k: v if k not in cls.PARAMS else int(v) if cls.PARAMS[k].integer else float(v) for k, v in filled.items()}


def trial_key(strategy: str, params: dict, tickers) -> str:
    return json.dumps([canonical_name(strategy), params, sorted(tickers)], sort_keys=True)


def trials_tried(store: Store, current: List[str]) -> int:
    """How many different strategy configurations (strategy, settings, assets) have been
    tested in this database: saved backtests and completed evaluations, each evaluation
    with the settings variants it ran, plus `current`. Backtests and evaluations are never
    deleted, so the count only grows."""
    keys = set(current)
    for row in store.list_backtests(limit=100_000):
        config = row["config"]
        params = with_defaults(config["strategy"], config.get("strategy_params") or {})
        keys.add(trial_key(config["strategy"], params, config.get("tickers") or ()))
    for row in store.list_evaluations(limit=100_000):
        if row["status"] != "completed":  # failed before testing anything, or this one (in `current`)
            continue
        try:
            spec = EvaluationSpec.from_dict(row["spec"])
            for item in spec.strategies:
                params = with_defaults(item.strategy, item.params)
                added = params.keys() - item.params.keys()  # no variants of these were run
                for tried in [params] + (variants(replace(item, params=params)) if spec.sensitivity else []):
                    if all(tried[k] == params[k] for k in added):
                        keys.add(trial_key(item.strategy, tried, spec.tickers))
        except (TypeError, ValueError, KeyError):  # a malformed or unfinished request: nothing was tested
            continue
    return len(keys)


def save_snapshot(history: PriceHistory, rf: pd.Series, name: str, folder: Optional[str] = None) -> str:
    """Save the prices and rates an evaluation used, so it can be rerun on exactly the same data."""
    frames = {"adjusted": history.adjusted, "close": history.close, **(history.bars or {}),
              **({"dividend": history.dividends} if history.dividends is not None else {})}
    table = pd.concat({k: v for k, v in frames.items()}, axis=1)
    table.columns = [f"{field}|{ticker}" for field, ticker in table.columns]
    table["risk_free|"] = rf.reindex(table.index)
    folder = folder or SNAPSHOT_DIR
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{name}.parquet")
    if not os.path.exists(path):
        table.to_parquet(path)
    return name


def load_snapshot(name: str, folder: Optional[str] = None) -> Tuple[PriceHistory, pd.Series]:
    folder = folder or SNAPSHOT_DIR
    path = os.path.join(folder, f"{name}.parquet")
    if not os.path.exists(path):
        raise BacktestError(f"no data snapshot {name} in {folder}")
    table = pd.read_parquet(path)
    fields: Dict[str, pd.DataFrame] = {}
    for column in table.columns:
        field_name, ticker = column.split("|", 1)
        if ticker:
            fields.setdefault(field_name, pd.DataFrame(index=table.index))[ticker] = table[column]
    bars = {k: v for k, v in fields.items() if k not in ("adjusted", "close", "dividend")} or None
    return PriceHistory(fields["adjusted"], fields["close"], bars, fields.get("dividend")), table["risk_free|"]


def full_metrics(sim: Simulation, returns: pd.Series, bench: pd.Series, rf: pd.Series, initial_cash: float) -> dict:
    values = [initial_cash] + [r["equity"] for r in sim.curve]
    years = len(returns) / TRADING_DAYS
    mean_equity = float(np.mean(values))
    filled = [o for o in sim.orders if o["price"] is not None]
    costs = float(sum((o["commission"] or 0) + (o["slippage_cost"] or 0) for o in filled))
    traded = float(sum(abs(o["quantity"]) * o["price"] for o in filled))
    exposure = [1.0 - r["cash"] / r["equity"] for r in sim.curve if r["equity"] > 0]
    cutoff = returns.quantile(0.05)
    result = {
        **performance(values, rf.to_numpy() * TRADING_DAYS),
        "final_equity": values[-1],
        "var_95": float(-cutoff), "cvar_95": float(-returns[returns <= cutoff].mean()),
        "worst_day": float(returns.min()), "best_day": float(returns.max()),
        "costs_paid": costs, "cost_drag_per_year": costs / mean_equity / years if years else 0.0,
        "turnover_per_year": traded / mean_equity / years if years else 0.0,
        "orders": len(filled), "average_exposure": float(np.mean(exposure)) if exposure else 0.0,
        "risk_events": int(len(sim.events)),
        "kill_switch_on": min((e["date"] for e in sim.events if e["rule"] == "max_drawdown"), default=None),
    }
    if bench.var() > 0:
        beta = float(np.cov(returns, bench)[0, 1] / bench.var())
        active = returns - bench
        tracking = float(active.std(ddof=1) * np.sqrt(TRADING_DAYS))
        result.update(beta=beta, correlation=float(np.corrcoef(returns, bench)[0, 1]),
                      alpha=float(((returns - rf) - beta * (bench - rf)).mean() * TRADING_DAYS),
                      tracking_error=tracking,
                      information_ratio=float(active.mean() * TRADING_DAYS / tracking) if tracking > 0 else 0.0)
    return result


# ---------- windows and regimes ----------

def calendar_windows(days: pd.DatetimeIndex, months: int, first: Optional[pd.Timestamp] = None):
    """Consecutive windows of `months` calendar months, from `first` (default: the first day)."""
    start = first or days[0]
    windows = []
    while start <= days[-1]:
        stop = start + pd.DateOffset(months=months)
        inside = days[(days >= start) & (days < stop)]
        if len(inside) >= MIN_WINDOW_DAYS:
            windows.append((inside[0], inside[-1]))
        start = stop
    return windows


def regime_labels(spy: pd.Series, days: pd.DatetimeIndex) -> pd.DataFrame:
    """Trend and volatility regime of each day, from SPY up to the previous close."""
    trend_up = (spy > spy.rolling(200).mean()).where(spy.rolling(200).count() == 200)
    vol = np.log(spy).diff().rolling(20).std() * np.sqrt(TRADING_DAYS)
    calm = (vol <= vol.rolling(252, min_periods=120).median()).where(vol.rolling(252, min_periods=120).count() > 0)
    known = pd.DataFrame({"trend": trend_up.map({True: "uptrend", False: "downtrend"}),
                          "volatility": calm.map({True: "calm", False: "volatile"})}).shift(1)
    return known.reindex(days)


# ---------- the evaluation ----------

def code_version() -> str:
    """The git commit the code was run from (and whether it had local changes)."""
    if os.environ.get("TRADING_CODE_VERSION"):
        return os.environ["TRADING_CODE_VERSION"]
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, capture_output=True, text=True,
                                timeout=5, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=PROJECT_ROOT,
                               capture_output=True, text=True, timeout=5).stdout.strip()
        return commit + ("+local-changes" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def data_fingerprint(history: PriceHistory) -> str:
    """SHA-256 of the prices the evaluation used, so a rerun can check it saw the same data."""
    digest = hashlib.sha256()
    frames = ([history.adjusted, history.close] + (list(history.bars.values()) if history.bars else [])
              + ([history.dividends] if history.dividends is not None else []))
    for frame in frames:  # values, dates and tickers only, whatever the source labelled them
        frame = frame.sort_index(axis=1)
        digest.update(",".join(frame.columns).encode())
        digest.update(",".join(d.strftime("%Y-%m-%d") for d in frame.index).encode())
        digest.update(np.round(frame.to_numpy(dtype=float), 6).tobytes())
    return digest.hexdigest()


def warnings_for(spec: EvaluationSpec, days: pd.DatetimeIndex, store: Optional[Store]) -> List[str]:
    notes = ["Past results only. Settings chosen after looking at this period are in-sample: compare "
             "the walk-forward section, where settings are chosen on earlier data only."]
    for item in spec.strategies:
        clean_from = getattr(get_strategy(item.strategy, store, item.params), "out_of_sample_from", None)
        if clean_from and days[0] < pd.Timestamp(clean_from):
            notes.append(f"{item.label}: the model was trained or selected on data before {clean_from}; "
                         "results before that date are not out-of-sample.")
    if any(BY_TICKER[t].kind == "stock" for t in spec.tickers if t in BY_TICKER):
        notes.append("The stock list is today's large caps, so past results are flattered (survivorship bias).")
    if len(days) < 2 * TRADING_DAYS:
        notes.append("Less than two years of data: every interval below is very wide.")
    return notes


Progress = Callable[[float, str], None]


def evaluate(spec: EvaluationSpec, store: Store, market_data: Optional[MarketData] = None,
             progress: Optional[Progress] = None, risk_free: Optional[Callable] = None,
             snapshot: Optional[str] = None) -> dict:
    """Run every analysis; returns a JSON-ready report.

    `risk_free` fetches a FRED series (see alternative.fred_fetcher). With
    `snapshot`, prices and rates come from that saved snapshot instead of
    the cache or a download, so the result can be reproduced exactly."""
    progress = progress or (lambda fraction, message: None)
    spec = prepare(spec, store)
    tickers = list(spec.tickers)
    loaded = tickers + ([BENCHMARK] if BENCHMARK not in tickers else [])

    plans: List[Tuple[StrategySpec, float, Dict[str, float], str]] = []  # (item, cost x, params, kind)
    for item in spec.strategies:
        plans += [(item, m, item.params, "cost") for m in spec.cost_multipliers]
        if spec.sensitivity:
            plans += [(item, 1.0, v, "variant") for v in variants(item)]
    strategies = {id(p): get_strategy(p[0].strategy, store, p[2]) for p in plans}
    warmup = max(70, *(s.lookback for s in strategies.values()))
    need_bars = any(getattr(s, "needs_bars", getattr(s, "uses_context", False)) for s in strategies.values())
    progress(0.0, "loading prices")
    if snapshot:
        history, saved_rf = load_snapshot(snapshot)
    else:
        history = load_history(store, market_data, loaded, spec.start, spec.end, warmup, need_bars=need_bars)
    days = history.close.index[history.close.index >= pd.Timestamp(spec.start)]
    if len(history.close.loc[:pd.Timestamp(spec.start)]) < warmup:
        raise BacktestError(f"not enough price history before {spec.start} for the strategies' lookbacks")
    if len(days) < MIN_WINDOW_DAYS * 3:
        raise BacktestError("the period needs at least 60 trading days")
    # The T-bill rate: what Sharpe is measured over, and what idle cash earns in the runs.
    if snapshot:
        rf, rf_note = saved_rf.reindex(days).fillna(0.0), None
    else:
        rf, rf_note = risk_free_daily(risk_free, days)
    history = history.with_cash_rate(rf * TRADING_DAYS)

    runs: Dict[Tuple[str, float, str], Simulation] = {}
    for i, plan in enumerate(plans):
        item, multiplier, params, _ = plan
        changed = {k: v for k, v in params.items() if item.params.get(k) != v}
        detail = f", trying {describe_choice('', changed).strip(' ()')}" if changed else ""
        progress(0.05 + 0.85 * i / len(plans), f"{item.label}: costs x{multiplier:g}{detail}")
        config = spec.config(item, multiplier, params)
        runs[(item.label, multiplier, json.dumps(params, sort_keys=True))] = simulate(
            config, history, days, store, strategies[id(plan)])
    progress(0.92, "analysing")
    fingerprint = data_fingerprint(history)
    snapshot_id = snapshot or save_snapshot(history, rf, hashlib.sha256(
        (fingerprint + RISK_FREE_SERIES).encode() + np.round(rf.to_numpy(), 12).tobytes()).hexdigest())

    def base(item: StrategySpec) -> Simulation:
        return runs[(item.label, 1.0, json.dumps(item.params, sort_keys=True))]

    spy = history.adjusted[BENCHMARK]
    bench = (spy.loc[days] / spy.loc[days].iloc[0]).pct_change().fillna(0.0)  # bought at the first close
    returns = {item.label: daily_returns(base(item), spec.initial_cash) for item in spec.strategies}
    labels = [item.label for item in spec.strategies]
    reference = labels[0]
    report = {
        "spec": spec.to_dict(),
        "provenance": {"created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       "code_version": code_version(), "data_sha256": fingerprint, "snapshot": snapshot_id,
                       "risk_free": "zero" if rf_note else f"FRED {RISK_FREE_SERIES} (3-month T-bill)",
                       "risk_free_average": float(rf.mean() * TRADING_DAYS),
                       "first_day": days[0].date().isoformat(), "last_day": days[-1].date().isoformat(),
                       "trading_days": int(len(days)), "benchmark": BENCHMARK, "reference": reference,
                       "runs": len(plans)},
        "warnings": warnings_for(spec, days, store) + ([rf_note] if rf_note else []),
    }

    # Summary with bootstrap intervals (paired: the same resampled days for every series).
    # Sharpe is of returns over cash, so the bootstrap resamples excess returns.
    excess = {**{k: (v - rf).to_numpy() for k, v in returns.items()}, BENCHMARK: (bench - rf).to_numpy()}
    draws = block_bootstrap(excess, spec.bootstrap_samples, spec.bootstrap_block, spec.seed)
    trials = trials_tried(store, [trial_key(p[0].strategy, p[2], spec.tickers) for p in plans])
    report["provenance"]["trials"] = trials
    summary = []
    for item in spec.strategies:
        label = item.label
        row = {"label": label, "strategy": item.strategy, "params": item.params,
               **full_metrics(base(item), returns[label], bench, rf, spec.initial_cash),
               "deflated_sharpe": deflated_sharpe((returns[label] - rf).to_numpy(), trials),
               "sharpe_ci": interval(draws[label]),
               "sharpe_vs_benchmark_ci": interval(draws[label] - draws[BENCHMARK])}
        if label != reference:
            row["sharpe_vs_reference_ci"] = interval(draws[label] - draws[reference])
        summary.append(row)
    bench_values = [spec.initial_cash] + list(spec.initial_cash * (1 + bench).cumprod())
    summary.append({"label": f"{BENCHMARK} buy and hold", "strategy": "benchmark", "params": {},
                    **performance(bench_values, rf.to_numpy() * TRADING_DAYS), "final_equity": bench_values[-1],
                    "sharpe_ci": interval(draws[BENCHMARK])})
    report["summary"] = summary
    for row in summary:
        if row.get("kill_switch_on"):
            report["warnings"].append(
                f"{row['label']}: the drawdown limit engaged the kill switch on {row['kill_switch_on']}; it held "
                "cash from then on, so its later results show the risk rule, not the strategy.")
    report["curves"] = curves(returns, bench, days)

    # Rolling windows.
    windows = calendar_windows(days, spec.window_months)
    rolling = []
    for start, stop in windows:
        row = {"start": start.date().isoformat(), "end": stop.date().isoformat(),
               BENCHMARK: window_stats(bench.loc[start:stop], rf)}
        row.update({label: window_stats(returns[label].loc[start:stop], rf) for label in labels})
        rolling.append(row)
    consistency = {}
    for label in labels:
        totals = np.array([w[label]["total_return"] for w in rolling])
        if not len(totals):
            continue
        consistency[label] = {
            "windows": len(totals), "positive": float((totals > 0).mean()),
            "beat_benchmark": float(np.mean([w[label]["total_return"] > w[BENCHMARK]["total_return"]
                                             for w in rolling])),
            "beat_reference": None if label == reference else float(np.mean(
                [w[label]["total_return"] > w[reference]["total_return"] for w in rolling])),
            "worst": float(totals.min()), "best": float(totals.max()),
            "sharpe_spread": float(np.std([w[label]["sharpe"] for w in rolling]))}
    report["rolling"] = {"window_months": spec.window_months, "windows": rolling, "consistency": consistency}

    # Walk-forward: settings chosen on the preceding training period only.
    report["walk_forward"] = walk_forward(spec, runs, days, bench, rf) if spec.sensitivity else []

    # Regimes.
    labelled = regime_labels(spy, days)
    regimes = {}
    for dimension in ("trend", "volatility"):
        groups = {}
        for name in sorted(labelled[dimension].dropna().unique()):
            mask = (labelled[dimension] == name).to_numpy()
            groups[name] = {BENCHMARK: annual_stats(bench[mask], rf),
                            **{label: annual_stats(returns[label][mask], rf) for label in labels}}
        regimes[dimension] = groups
    report["regimes"] = {
        "definitions": {"trend": "uptrend: SPY closed above its 200-day average the day before",
                        "volatility": "calm: SPY's 20-day volatility the day before was at or below its "
                                      "one-year median"},
        **regimes}

    # Monte Carlo: possible futures from blocks of this period's days.
    if spec.monte_carlo_paths:
        progress(0.95, "Monte Carlo")
        report["monte_carlo"] = monte_carlo({**{k: v.to_numpy() for k, v in returns.items()},
                                             BENCHMARK: bench.to_numpy()},
                                            spec.monte_carlo_paths, spec.bootstrap_block, spec.seed)

    report["kelly"] = kelly_report(excess, rf.to_numpy(), spec.bootstrap_samples, spec.bootstrap_block, spec.seed)

    # Stress.
    events = []
    for name, first, last, why in STRESS_EVENTS:
        inside = days[(days >= pd.Timestamp(first)) & (days <= pd.Timestamp(last))]
        if len(inside) < 3:
            continue
        span = slice(inside[0], inside[-1])
        events.append({"name": name, "start": first, "end": last, "description": why,
                       "days": int(len(inside)), BENCHMARK: window_stats(bench.loc[span], rf),
                       **{label: window_stats(returns[label].loc[span], rf) for label in labels}})
    worst = {}
    for label, series in [*returns.items(), (BENCHMARK, bench)]:
        rolling20 = (1 + series).rolling(20).apply(np.prod, raw=True) - 1
        if rolling20.notna().any():
            worst[label] = {"return": float(rolling20.min()), "ending": rolling20.idxmin().date().isoformat()}
    report["stress"] = {"events": events, "worst_20_days": worst}

    # Costs.
    report["costs"] = [{"label": item.label, "multiplier": m, "fee_rate": spec.fee_rate * m,
                        "slippage": spec.slippage * m,
                        **summary_of(runs[(item.label, m, json.dumps(item.params, sort_keys=True))],
                                     spec.initial_cash, rf)}
                       for item in spec.strategies for m in spec.cost_multipliers]

    # Sensitivity: one setting at a time.
    sensitivity = []
    if spec.sensitivity:
        for item in spec.strategies:
            cls = BUILT_IN.get(canonical_name(item.strategy))
            if cls is None:
                continue
            for name in cls.PARAMS:
                points = [{"value": item.params[name], "chosen": True,
                           **summary_of(base(item), spec.initial_cash, rf)}]
                for params in variants(item):
                    changed = [k for k in params if params[k] != item.params[k]]
                    if changed == [name]:
                        run = runs[(item.label, 1.0, json.dumps(params, sort_keys=True))]
                        points.append({"value": params[name], "chosen": False,
                                       **summary_of(run, spec.initial_cash, rf)})
                points.sort(key=lambda p: p["value"])
                sharpes = [p["sharpe"] for p in points]
                sensitivity.append({"label": item.label, "setting": name, "points": points,
                                    "sharpe_range": [min(sharpes), max(sharpes)]})
    report["sensitivity"] = sensitivity
    progress(1.0, "done")
    return report


def summary_of(sim: Simulation, initial_cash: float, rf: pd.Series) -> dict:
    returns = daily_returns(sim, initial_cash)
    filled = [o for o in sim.orders if o["price"] is not None]
    stats = window_stats(returns, rf)
    return {**stats, "cagr": float((1 + stats["total_return"])
                                                   ** (TRADING_DAYS / max(len(returns), 1)) - 1),
            "costs_paid": float(sum((o["commission"] or 0) + (o["slippage_cost"] or 0) for o in filled))}


def curves(returns: Dict[str, pd.Series], bench: pd.Series, days: pd.DatetimeIndex) -> List[dict]:
    """Growth of 1 for each strategy and the benchmark, at most ~600 points."""
    growth = pd.DataFrame({**returns, BENCHMARK: bench}).add(1).cumprod()
    step = max(1, len(days) // 600)
    picked = list(range(0, len(days), step))
    if picked[-1] != len(days) - 1:
        picked.append(len(days) - 1)
    return [{"date": days[i].date().isoformat(), **{k: float(growth.iloc[i][k]) for k in growth.columns}}
            for i in picked]


def walk_forward(spec: EvaluationSpec, runs: Dict, days: pd.DatetimeIndex, bench: pd.Series,
                 rf: pd.Series) -> List[dict]:
    """For each strategy with settings: choose settings on the previous `train_months`,
    trade them over the next window, and join the windows.

    Each candidate's returns come from its own continuous run, so a switch
    of settings between windows is not charged a rebalancing cost; the
    report says so."""
    first_test = days[0] + pd.DateOffset(months=spec.train_months)
    windows = calendar_windows(days, spec.window_months, first=first_test)
    if not windows:
        return []
    results = []
    for item in spec.strategies:
        candidates = [item.params] + variants(item)
        if len(candidates) < 2:
            continue
        series = {json.dumps(c, sort_keys=True): daily_returns(runs[(item.label, 1.0, json.dumps(c, sort_keys=True))],
                                                               spec.initial_cash) for c in candidates}
        chosen_returns, rows = [], []
        for start, stop in windows:
            train = slice(start - pd.DateOffset(months=spec.train_months), start - pd.Timedelta(days=1))
            scores = {key: sharpe(s.loc[train], rf.reindex(s.loc[train].index).to_numpy())
                      for key, s in series.items()}
            best = max(scores, key=scores.get)
            test = series[best].loc[start:stop]
            chosen_returns.append(test)
            rows.append({"start": start.date().isoformat(), "end": stop.date().isoformat(),
                         "chosen": json.loads(best), "training_sharpe": scores[best],
                         "test": window_stats(test, rf)})
        joined = pd.concat(chosen_returns)
        fixed = series[json.dumps(item.params, sort_keys=True)].loc[joined.index]
        results.append({"label": item.label, "candidates": len(candidates), "windows": rows,
                        "walk_forward": window_stats(joined, rf), "fixed_settings": window_stats(fixed, rf),
                        BENCHMARK: window_stats(bench.loc[joined.index], rf),
                        "first_test_day": joined.index[0].date().isoformat()})
    return results


# ---------- the report as Markdown ----------

def _pct(x) -> str:
    return "–" if x is None else f"{x * 100:+.1f}%"


def _num(x) -> str:
    return "–" if x is None else f"{x:.2f}"


def _ci(ci) -> str:
    return "–" if not ci else f"{ci[0]:+.2f} to {ci[1]:+.2f}"


def report_markdown(report: dict, title: str = "Strategy evaluation") -> str:
    spec, prov = report["spec"], report["provenance"]
    lines = [f"# {title}", "",
             f"{prov['first_day']} to {prov['last_day']} ({prov['trading_days']} trading days) · assets "
             f"{', '.join(spec['tickers'])} · fees {spec['fee_rate']:.3%}, slippage {spec['slippage']:.3%} · "
             f"fills: {spec['execution'].replace('_', ' ')} · rebalances "
             f"{spec['risk'].get('rebalance_frequency', 'daily')} · starting cash {spec['initial_cash']:,.0f}", "",
             f"Code `{prov['code_version']}` · data SHA-256 `{prov['data_sha256'][:16]}…` · "
             f"created {prov['created_at']} · {prov['runs']} simulations · risk-free rate: "
             f"{prov.get('risk_free', 'zero')}" + (f", {prov['risk_free_average']:.2%} a year on average"
                                                 if prov.get("risk_free_average") else ""), "",
             "## Read this first", ""]
    lines += [f"- {w}" for w in report["warnings"]]
    labels = [r["label"] for r in report["summary"] if r["strategy"] != "benchmark"]
    lines += ["", "## Summary", "",
              "| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | "
              "Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in report["summary"]:
        deflated = (r.get("deflated_sharpe") or {}).get("probability")
        lines.append(f"| {r['label']} | {_pct(r.get('total_return'))} | {_pct(r.get('cagr'))} | "
                     f"{_pct(r.get('volatility'))} | {_num(r.get('sharpe'))} ({_ci(r.get('sharpe_ci'))}) | "
                     f"{'–' if deflated is None else format(deflated, '.0%')} | "
                     f"{_num(r.get('sortino'))} | {_pct(r.get('max_drawdown'))} | "
                     f"{_ci(r.get('sharpe_vs_benchmark_ci'))} | {_pct(r.get('cost_drag_per_year'))} | "
                     f"{_num(r.get('turnover_per_year'))} |")
    lines += ["", "An interval that contains zero means no detectable difference."]
    if prov.get("trials"):
        luck = next((r["deflated_sharpe"]["expected_max_sharpe"] for r in report["summary"]
                     if r.get("deflated_sharpe")), 0.0)
        lines += ["", f"Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the "
                      f"{prov['trials']} strategy configurations tried in this database. The best of "
                      f"{prov['trials']} strategies with no skill would show a Sharpe of about {luck:.2f} by luck."]
    lines += ["",
              f"## Rolling {report['rolling']['window_months']}-month windows", "",
              "| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |",
              "|---|---|---|---|---|---|---|"]
    for label, c in report["rolling"]["consistency"].items():
        lines.append(f"| {label} | {c['windows']} | {c['positive']:.0%} | {c['beat_benchmark']:.0%} | "
                     f"{'–' if c['beat_reference'] is None else format(c['beat_reference'], '.0%')} | "
                     f"{_pct(c['worst'])} | {_pct(c['best'])} |")
    if report["walk_forward"]:
        lines += ["", "## Walk-forward", "",
                  f"Settings chosen each window by Sharpe over the previous {spec['train_months']} months. "
                  "Switching settings is not charged a rebalancing cost.", "",
                  "| Strategy | Test period from | Walk-forward return / Sharpe | Fixed settings return / Sharpe | "
                  "SPY return / Sharpe |", "|---|---|---|---|---|"]
        for w in report["walk_forward"]:
            lines.append(f"| {w['label']} | {w['first_test_day']} | {_pct(w['walk_forward']['total_return'])} / "
                         f"{_num(w['walk_forward']['sharpe'])} | {_pct(w['fixed_settings']['total_return'])} / "
                         f"{_num(w['fixed_settings']['sharpe'])} | {_pct(w['SPY']['total_return'])} / "
                         f"{_num(w['SPY']['sharpe'])} |")
    for dimension in ("trend", "volatility"):
        groups = report["regimes"].get(dimension, {})
        if not groups:
            continue
        names = list(groups)
        lines += ["", f"## Regimes: {dimension}", "", report["regimes"]["definitions"][dimension], "",
                  "| Strategy | " + " | ".join(f"{n} ({groups[n]['SPY'].get('days', 0)} days): return / Sharpe"
                                             for n in names) + " |",
                  "|---|" + "---|" * len(names)]
        for label in [*labels, "SPY"]:
            cells = [f"{_pct(groups[n][label].get('annual_return'))} / {_num(groups[n][label].get('sharpe'))}"
                     for n in names]
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
    if report["stress"]["events"]:
        lines += ["", "## Stress periods", "", "| Period | Dates | " + " | ".join([*labels, "SPY"]) + " |",
                  "|---|---|" + "---|" * (len(labels) + 1)]
        for e in report["stress"]["events"]:
            cells = [_pct(e[label]["total_return"]) for label in [*labels, "SPY"]]
            lines.append(f"| {e['name']} | {e['start']} to {e['end']} | " + " | ".join(cells) + " |")
    mc = report.get("monte_carlo")
    if mc:
        lines += ["", "## Monte Carlo: possible futures", "",
                  f"{mc['paths']:,} futures, each made of random {mc['block_days']}-day blocks of this period's real "
                  "days, the same days for every strategy. It assumes the future looks like pieces of this past: a "
                  "crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% "
                  "(5th to 95th percentile)."]
        for name, rows in mc["horizons"].items():
            lines += ["", f"### {name}", "", "| Strategy | Median return | Range | Median worst fall | "
                      "Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |",
                      "|---|---|---|---|---|---|---|---|"]
            for label in [*labels, BENCHMARK]:
                r = rows.get(label)
                if not r:
                    continue
                behind = r.get("p_behind_benchmark")
                lines.append(f"| {label} | {_pct(r['annual_return']['50'])} | {_pct(r['annual_return']['5'])} to "
                             f"{_pct(r['annual_return']['95'])} | {_pct(r['max_drawdown']['50'])} | "
                             f"{_pct(r['max_drawdown']['5'])} | {r['p_loss']:.0%} | {r['p_drawdown_20']:.0%} | "
                             f"{'–' if behind is None else format(behind, '.0%')} |")
    if report.get("kelly"):
        lines += ["", "## Kelly: how much to bet", "",
                  "Kelly = average return over cash / variance: the share of the money that would have grown it "
                  "fastest. Above 1x means borrowing. The cautious size is half of the low end of the range, from 0% "
                  "to 100%. It rests on this period's returns, and picking the best of many strategies "
                  "still flatters it.", "",
                  "| Strategy | Full Kelly | 95% range | Return a year at full Kelly | Worst fall at full Kelly | "
                  "Cautious size |", "|---|---|---|---|---|---|"]
        for label in [*labels, BENCHMARK]:
            k = report["kelly"][label]
            full = k["at_full"] or {}
            lines.append(f"| {label} | {k['full']:.1f}x | {k['ci'][0]:.1f}x to {k['ci'][1]:.1f}x | "
                         f"{_pct(full.get('annual_return'))} | {_pct(full.get('max_drawdown'))} | "
                         f"{k['cautious']:.0%} |")
    lines += ["", "## Costs", "", "| Strategy | Costs x | Return | Sharpe | Costs paid |", "|---|---|---|---|---|"]
    for c in report["costs"]:
        lines.append(f"| {c['label']} | {c['multiplier']:g} | {_pct(c['total_return'])} | {_num(c['sharpe'])} | "
                     f"{c['costs_paid']:,.0f} |")
    if report["sensitivity"]:
        lines += ["", "## Sensitivity to settings", "", "| Strategy | Setting | Values: Sharpe |", "|---|---|---|"]
        for s in report["sensitivity"]:
            points = ", ".join(f"{p['value']:g}{'*' if p['chosen'] else ''}: {p['sharpe']:.2f}" for p in s["points"])
            lines.append(f"| {s['label']} | {s['setting']} | {points} |")
        lines.append("\n\\* the chosen value")
    return "\n".join(lines) + "\n"
