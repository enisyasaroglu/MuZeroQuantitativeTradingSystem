"""
The strategy contract: prices in, target weights out.

A strategy sees adjusted closing prices up to and including the decision
day (rows are dates, columns are tickers) and returns the fraction of
equity it wants in each asset. Weights are long-only and may sum to less
than 1; the rest is held in cash. A strategy never sees positions, cash
or risk limits: sizing and safety belong to the risk engine, so any
strategy can be swapped in without touching them.

To add a strategy, implement `target_weights` and register it in
STRATEGIES. A learned agent plugs in the same way, by wrapping its policy
so it returns weights (see muzero_strategy.py).

One exception to "never sees positions": a strategy with
`uses_context = True` is called as `target_weights(prices, context)` and
gets a StrategyContext with the full price history (including daily bars)
and its current holdings. MuZero needs both because it was trained to
observe its own portfolio. Risk limits stay hidden from every strategy.
"""

from dataclasses import dataclass
from typing import Dict, Optional, Protocol, Tuple

import numpy as np
import pandas as pd

from src.portfolio.constraints import PortfolioConstraints
from src.portfolio.methods.risk_parity import RiskParityOptimizer
from src.portfolio.portfolio import OptimizationInputs
from src.service.market_data import PriceHistory


@dataclass(frozen=True)
class StrategyContext:
    history: PriceHistory    # prices up to the decision day, with bars when available
    holdings: pd.Series      # current weight of each asset, a fraction of equity


class InsufficientHistory(ValueError):
    """Not enough price history for the strategy's lookback."""


class Strategy(Protocol):
    name: str
    lookback: int  # rows of history the strategy needs
    params: dict   # its settings

    def target_weights(self, prices: pd.DataFrame) -> pd.Series: ...


def _require(prices: pd.DataFrame, rows: int, name: str):
    if len(prices) < rows:
        raise InsufficientHistory(f"{name} needs {rows} days of prices, got {len(prices)}")


@dataclass(frozen=True)
class Param:
    """One setting of a built-in strategy: its default and allowed range."""

    label: str
    default: float
    low: float
    high: float
    integer: bool = True

    def spec(self, name: str) -> dict:
        return {"name": name, "label": self.label, "default": self.default, "min": self.low,
                "max": self.high, "integer": self.integer}


class BuiltIn:
    """A built-in strategy whose settings are declared in PARAMS.

    `Cls(**params)` checks every setting (known name, a number, in range,
    whole where it must be) and fills in defaults, so a portfolio or
    backtest can never run with a setting the strategy does not accept.
    """

    name = "built_in"
    PARAMS: Dict[str, Param] = {}
    # The same rule written for the strategy editor (function library in
    # strategy_library.py), with {setting} placeholders. Shown as the
    # strategy's logic and used as the starting point of a customised copy.
    CODE = ""

    def __init__(self, **params):
        unknown = sorted(set(params) - set(self.PARAMS))
        if unknown:
            raise ValueError(f"{self.name} has no setting {unknown}; settings: {sorted(self.PARAMS) or 'none'}")
        values = {}
        for key, param in self.PARAMS.items():
            value = params.get(key, param.default)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
                raise ValueError(f"{self.name}: {key} must be a number, got {value!r}")
            if param.integer and float(value) != int(value):
                raise ValueError(f"{self.name}: {key} must be a whole number, got {value}")
            if not param.low <= value <= param.high:
                raise ValueError(f"{self.name}: {key} must be between {param.low} and {param.high}, got {value}")
            values[key] = int(value) if param.integer else float(value)
        self.params = values
        self.__dict__.update(values)
        self.check()

    def check(self):
        """Rules between settings (e.g. fast below slow); raise ValueError."""

    def editor_code(self) -> str:
        """This strategy, with its current settings, as code for the strategy editor."""
        return self.CODE.format(**self.params).lstrip()


class EqualWeight(BuiltIn):
    """1/N in every asset. Hard to beat out of sample (DeMiguel et al., 2009)."""

    name = "equal_weight"
    lookback = 1
    CODE = """
# Equal weight: the same share in every asset, rebalanced daily.
def initialize(context):
    context.lookback = 1

def target_weights(context, data):
    return equal_weight(data.assets)
"""

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        n = prices.shape[1]
        return pd.Series(1.0 / n, index=prices.columns)


class RiskParity(BuiltIn):
    """Each asset contributes the same share of portfolio risk.

    Uses the covariance of recent daily returns (60 days by default), so
    bonds and gold (calmer) get larger weights than emerging-market equity.
    """

    name = "risk_parity"
    PARAMS = {"window": Param("Covariance window (days)", 60, 20, 252)}
    CODE = """
# Risk parity: every asset contributes the same share of portfolio risk,
# estimated from the covariance of the last {window} days of returns.
def initialize(context):
    context.lookback = {window} + 1

def target_weights(context, data):
    return risk_parity(data.history(), days={window})
"""

    @property
    def lookback(self):
        return self.window + 1

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        returns = prices.iloc[-self.lookback:].pct_change().dropna()
        result = RiskParityOptimizer().optimize(
            OptimizationInputs(cov_matrix=returns.cov().to_numpy()), PortfolioConstraints()
        )
        weights = np.clip(result.weights, 0.0, None)
        return pd.Series(weights / weights.sum(), index=prices.columns)


class Momentum(BuiltIn):
    """Hold the assets with the best recent return, if that return is positive.

    Ranks assets by their return over the window (126 trading days, about
    six months, by default), puts an equal share in each of the top k, and
    leaves a slot in cash when its asset's return is negative, a simple
    trend filter that steps aside in broad sell-offs (Antonacci's "dual
    momentum"; Jegadeesh and Titman, 1993).
    """

    name = "momentum"
    PARAMS = {"k": Param("Assets held", 3, 1, 20), "window": Param("Momentum window (days)", 126, 21, 252)}
    CODE = """
# Momentum: rank assets by their return over the last {window} days and
# take the best {k}. A pick whose return is negative leaves its slot in cash.
def initialize(context):
    context.lookback = {window} + 1

def target_weights(context, data):
    prices = data.history()
    scores = momentum(prices, days={window})
    slots = min({k}, len(data.assets))
    winners = [a for a in top(scores, {k}) if scores[a] > 0]
    return {{a: 1.0 / slots for a in winners}}
"""

    @property
    def lookback(self):
        return self.window + 1

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        momentum = prices.iloc[-1] / prices.iloc[-self.lookback] - 1.0
        chosen = momentum.sort_values(ascending=False).head(self.k)
        chosen = chosen[chosen > 0]
        weights = pd.Series(0.0, index=prices.columns)
        weights[chosen.index] = 1.0 / min(self.k, prices.shape[1])
        return weights


class TrendFilter(BuiltIn):
    """Equal weight in every asset trading above its moving average; cash for the rest.

    Faber's (2007) tactical asset allocation: an asset is held while its
    price is above its 200-day (about ten-month) average and sold when it
    falls below, which historically cut drawdowns in long bear markets at
    the cost of whipsaws in choppy ones.
    """

    name = "trend_filter"
    PARAMS = {"window": Param("Moving average (days)", 200, 20, 300)}
    CODE = """
# Trend filter: hold an equal share of every asset whose price is above its
# {window}-day average; the share of an asset below it stays in cash.
def initialize(context):
    context.lookback = {window}

def target_weights(context, data):
    prices = data.history()
    above = prices.iloc[-1] > sma(prices, {window})
    share = 1.0 / len(data.assets)
    return {{a: share for a in data.assets if above[a]}}
"""

    @property
    def lookback(self):
        return self.window

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        above = prices.iloc[-1] > prices.iloc[-self.window:].mean()
        return above.astype(float) / prices.shape[1]


class InverseVolatility(BuiltIn):
    """Weights proportional to 1 / volatility: calmer assets get more.

    A simpler cousin of risk parity that ignores correlations; each asset's
    volatility is measured over recent daily returns (60 days by default).
    """

    name = "inverse_volatility"
    PARAMS = {"window": Param("Volatility window (days)", 60, 20, 252)}
    CODE = """
# Inverse volatility: weights proportional to 1 / volatility of the last
# {window} days of returns, so calmer assets get more.
def initialize(context):
    context.lookback = {window} + 1

def target_weights(context, data):
    return inverse_volatility(data.history(), days={window})
"""

    @property
    def lookback(self):
        return self.window + 1

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        vol = prices.iloc[-self.lookback:].pct_change().dropna().std()
        inverse = 1.0 / vol.where(vol > 0)
        if inverse.isna().all():
            return pd.Series(1.0 / prices.shape[1], index=prices.columns)
        return (inverse / inverse.sum()).fillna(0.0)


class MovingAverageCrossover(BuiltIn):
    """Equal weight in every asset whose fast moving average is above its slow one.

    The classic "golden cross" trend rule (50 over 200 days by default),
    applied to each asset separately; an asset in a downtrend is held as
    cash.
    """

    name = "ma_crossover"
    PARAMS = {"fast": Param("Fast average (days)", 50, 5, 100), "slow": Param("Slow average (days)", 200, 20, 300)}
    CODE = """
# Moving-average crossover: hold an equal share of every asset whose
# {fast}-day average is above its {slow}-day average.
def initialize(context):
    context.lookback = {slow}

def target_weights(context, data):
    prices = data.history()
    rising = sma(prices, {fast}) > sma(prices, {slow})
    share = 1.0 / len(data.assets)
    return {{a: share for a in data.assets if rising[a]}}
"""

    def check(self):
        if self.fast >= self.slow:
            raise ValueError(f"ma_crossover: fast ({self.fast}) must be shorter than slow ({self.slow})")

    @property
    def lookback(self):
        return self.slow

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        up = prices.iloc[-self.fast:].mean() > prices.iloc[-self.slow:].mean()
        return up.astype(float) / prices.shape[1]


BUILT_IN: Dict[str, type] = {
    cls.name: cls
    for cls in (EqualWeight, RiskParity, Momentum, TrendFilter, InverseVolatility, MovingAverageCrossover)
}
# Names used before strategies had settings; existing portfolios still name them.
ALIASES: Dict[str, Tuple[str, dict]] = {"momentum_top3": ("momentum", {"k": 3, "window": 126})}
STRATEGIES: Dict[str, Strategy] = {name: cls() for name, cls in BUILT_IN.items()}  # with default settings
_LEARNED: Optional[Dict[str, Strategy]] = None


def learned_strategies() -> Dict[str, Strategy]:
    """Trained agents whose model files are present (loaded on first use)."""
    global _LEARNED
    if _LEARNED is None:
        from src.service.muzero_strategy import MuZeroStrategy, has_model

        _LEARNED = {"muzero": MuZeroStrategy()} if has_model() else {}
    return _LEARNED


def all_strategies() -> Dict[str, Strategy]:
    """Every strategy a portfolio can name, the learned agent first."""
    return {**learned_strategies(), **STRATEGIES}


def canonical_name(name: str) -> str:
    """The catalogue name behind an alias (momentum_top3 -> momentum)."""
    return ALIASES[name][0] if name in ALIASES else name


def describe(strategy: Strategy) -> dict:
    """Name, plain-language description, settings and lookback, for the API."""
    doc = (type(strategy).__doc__ or "").strip()
    summary, _, details = doc.partition("\n\n")
    spec = getattr(strategy, "PARAMS", {})
    return {"name": strategy.name, "summary": " ".join(summary.split()),
            "details": " ".join(details.split()), "params": strategy.params, "lookback_days": strategy.lookback,
            "param_spec": [p.spec(k) for k, p in spec.items()],
            "code": strategy.editor_code() if hasattr(strategy, "editor_code") else None,
            "kind": getattr(strategy, "kind", "built-in"),
            "required_tickers": list(getattr(strategy, "required_tickers", ()))}


def get_strategy(name: str, store=None, params: Optional[dict] = None) -> Strategy:
    """A strategy by name with its settings: built-in (settings checked against
    its PARAMS), the learned agent, or a saved code strategy
    "user:<name>@<version>" (these two take no settings)."""
    from src.service.code_strategy import CodeStrategy, parse_reference

    params = dict(params or {})
    if name in ALIASES:
        name, fixed = ALIASES[name]
        params = {**fixed, **params}
    if name in BUILT_IN:
        return BUILT_IN[name](**params)
    if params:
        raise ValueError(f"{name} takes no settings, got {sorted(params)}")
    if name in learned_strategies():
        return learned_strategies()[name]
    parsed = parse_reference(name)
    if parsed and store is not None:
        saved = store.code_strategy(*parsed)
        if saved is not None:
            return CodeStrategy(parsed[0], parsed[1], saved["code"], saved["lookback"])
    raise ValueError(f"Unknown strategy {name!r}; built-in: {sorted(all_strategies())}, "
                     "or a saved strategy as user:<name>@<version>")
