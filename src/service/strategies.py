"""
The strategy contract: prices in, target weights out.

A strategy sees adjusted closing prices up to and including the decision
day (rows are dates, columns are tickers) and returns the fraction of
equity it wants in each asset. Weights are long-only and may sum to less
than 1; the rest is held in cash. A strategy never sees positions, cash
or risk limits: sizing and safety belong to the risk engine, so any
strategy can be swapped in without touching them.

To add a strategy, implement `target_weights` and register it in
STRATEGIES. A learned agent (MuZero, PPO) plugs in the same way, by
wrapping its policy so it returns weights.
"""

from typing import Dict, Protocol

import numpy as np
import pandas as pd

from src.portfolio.constraints import PortfolioConstraints
from src.portfolio.methods.risk_parity import RiskParityOptimizer
from src.portfolio.portfolio import OptimizationInputs


class InsufficientHistory(ValueError):
    """Not enough price history for the strategy's lookback."""


class Strategy(Protocol):
    name: str
    lookback: int  # rows of history the strategy needs
    params: dict   # its settings, for display

    def target_weights(self, prices: pd.DataFrame) -> pd.Series: ...


def _require(prices: pd.DataFrame, rows: int, name: str):
    if len(prices) < rows:
        raise InsufficientHistory(f"{name} needs {rows} days of prices, got {len(prices)}")


class EqualWeight:
    """1/N in every asset. Hard to beat out of sample (DeMiguel et al., 2009)."""

    name = "equal_weight"
    lookback = 1
    params: dict = {}

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        n = prices.shape[1]
        return pd.Series(1.0 / n, index=prices.columns)


class RiskParity:
    """Each asset contributes the same share of portfolio risk.

    Uses the covariance of the last 60 days' returns, so bonds and gold
    (calmer) get larger weights than emerging-market equity.
    """

    name = "risk_parity"

    def __init__(self, window: int = 60):
        self.window = window
        self.lookback = window + 1
        self.params = {"covariance_window_days": window}

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        returns = prices.iloc[-self.lookback:].pct_change().dropna()
        result = RiskParityOptimizer().optimize(
            OptimizationInputs(cov_matrix=returns.cov().to_numpy()), PortfolioConstraints()
        )
        weights = np.clip(result.weights, 0.0, None)
        return pd.Series(weights / weights.sum(), index=prices.columns)


class MomentumTopK:
    """Hold the assets with the best six-month return, if that return is positive.

    Ranks assets by their return over the last 126 trading days (about six
    months), puts an equal share in each of the top three, and leaves a slot in cash
    when its asset's return is negative, a simple trend filter that
    steps aside in broad sell-offs (Antonacci's "dual momentum" idea).
    """

    def __init__(self, k: int = 3, window: int = 126):
        self.k = k
        self.window = window
        self.lookback = window + 1
        self.name = f"momentum_top{k}"
        self.params = {"assets_held": k, "momentum_window_days": window}

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        momentum = prices.iloc[-1] / prices.iloc[-self.lookback] - 1.0
        chosen = momentum.sort_values(ascending=False).head(self.k)
        chosen = chosen[chosen > 0]
        weights = pd.Series(0.0, index=prices.columns)
        weights[chosen.index] = 1.0 / self.k
        return weights


STRATEGIES: Dict[str, Strategy] = {s.name: s for s in (EqualWeight(), RiskParity(), MomentumTopK(k=3))}


def describe(strategy: Strategy) -> dict:
    """Name, plain-language description, settings and lookback, for the API."""
    doc = (type(strategy).__doc__ or "").strip()
    summary, _, details = doc.partition("\n\n")
    return {"name": strategy.name, "summary": " ".join(summary.split()),
            "details": " ".join(details.split()), "params": strategy.params, "lookback_days": strategy.lookback}


def get_strategy(name: str, store=None) -> Strategy:
    """A built-in strategy by name, or a saved code strategy "user:<name>@<version>"."""
    from src.service.code_strategy import CodeStrategy, parse_reference

    if name in STRATEGIES:
        return STRATEGIES[name]
    parsed = parse_reference(name)
    if parsed and store is not None:
        saved = store.code_strategy(*parsed)
        if saved is not None:
            return CodeStrategy(parsed[0], parsed[1], saved["code"], saved["lookback"])
    raise ValueError(f"Unknown strategy {name!r}; built-in: {sorted(STRATEGIES)}, "
                     "or a saved strategy as user:<name>@<version>")
