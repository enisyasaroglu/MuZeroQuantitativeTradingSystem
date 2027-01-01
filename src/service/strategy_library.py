"""
Functions available to strategies written in the Strategy Builder.

A strategy is Python code that defines

    def initialize(context):          # optional, runs once
        context.lookback = 126        # days of history the strategy needs
        context.assets = [...]        # optional subset of the chosen assets

    def target_weights(context, data):
        prices = data.history()       # adjusted closes, rows = days, columns = assets
        ...
        return {"AAPL": 0.25, ...}    # long-only weights, adding up to at most 1

and is called once per trading day after the close, seeing prices up to
that day only. Whatever is not allocated is held in cash. Risk rules,
position sizing limits and trading costs are applied afterwards by the
portfolio, exactly as for the built-in strategies.

Indicator functions take a price table (or one column) and return the
latest value for every asset, so they compose naturally:

    scores = momentum(prices, 126)
    return equal_weight(top(scores[scores > 0], 5))
"""

import math

import numpy as np
import pandas as pd

TRADING_DAYS = 252
RISK_AVERSION = 2.5  # the market's, as Black-Litterman use it (He and Litterman, 1999)


class Context:
    """Holds the strategy's settings. Set attributes in initialize()."""

    def __init__(self, assets):
        self.assets = list(assets)
        self.lookback = 60


class Data:
    """What the strategy can see on one day."""

    def __init__(self, prices: pd.DataFrame, assets, lookback: int):
        self._prices = prices
        self._assets = list(assets)
        self._lookback = lookback

    @property
    def date(self) -> str:
        """The decision day, as YYYY-MM-DD."""
        return self._prices.index[-1].date().isoformat()

    @property
    def assets(self):
        """The assets the strategy may hold."""
        return list(self._assets)

    def history(self, days: int = None) -> pd.DataFrame:
        """Adjusted closing prices for the last `days` days (default: context.lookback)."""
        days = days or self._lookback
        return self._prices[self._assets].iloc[-days:]

    def current(self) -> pd.Series:
        """Today's adjusted closing price of every asset."""
        return self._prices[self._assets].iloc[-1]


def _last(frame):
    return frame.iloc[-1]


def returns(prices, days: int = 1):
    """Return over the last `days` days, per asset (0.05 = +5%)."""
    return prices.iloc[-1] / prices.iloc[-1 - days] - 1.0


def momentum(prices, days: int = 126, skip: int = 0):
    """Return over `days` days, ignoring the most recent `skip` days (a common
    variant skips the last month to avoid short-term reversals)."""
    end = prices.iloc[-1 - skip]
    start = prices.iloc[-1 - skip - days]
    return end / start - 1.0


def sma(prices, days: int):
    """Simple moving average of the last `days` closes, per asset."""
    return _last(prices.rolling(days).mean())


def ema(prices, days: int):
    """Exponential moving average with a span of `days`, per asset."""
    return _last(prices.ewm(span=days, adjust=False).mean())


def rsi(prices, days: int = 14):
    """Relative Strength Index (0-100, Wilder smoothing). Below 30 is often read
    as oversold, above 70 as overbought."""
    change = prices.diff()
    gain = change.clip(lower=0).ewm(alpha=1 / days, adjust=False).mean()
    loss = (-change.clip(upper=0)).ewm(alpha=1 / days, adjust=False).mean()
    value = 100 - 100 / (1 + gain / loss.replace(0, np.nan))
    value[(loss == 0) & (gain > 0)] = 100.0  # only gains
    value[(loss == 0) & (gain == 0)] = 50.0  # no movement at all
    return _last(value)


def volatility(prices, days: int = 60):
    """Annualised volatility of daily returns over the last `days` days."""
    return prices.pct_change().iloc[-days:].std() * math.sqrt(TRADING_DAYS)


def zscore(prices, days: int = 20):
    """How many standard deviations today's price is from its `days`-day mean."""
    window = prices.iloc[-days:]
    return (window.iloc[-1] - window.mean()) / window.std()


def drawdown(prices):
    """How far each asset is below its highest price in the window (0.1 = 10% below)."""
    return 1.0 - prices.iloc[-1] / prices.max()


def top(scores, k: int):
    """The `k` assets with the highest scores, best first."""
    return list(scores.sort_values(ascending=False).head(k).index)


def bottom(scores, k: int):
    """The `k` assets with the lowest scores, lowest first."""
    return list(scores.sort_values(ascending=True).head(k).index)


def equal_weight(assets, total: float = 1.0):
    """The same weight in every asset of the list, adding up to `total`."""
    assets = list(assets)
    return {a: total / len(assets) for a in assets} if assets else {}


def inverse_volatility(prices, days: int = 60, total: float = 1.0):
    """Weights proportional to 1 / volatility: calmer assets get more."""
    inverse = 1.0 / volatility(prices, days).replace(0, np.nan)
    inverse = inverse.dropna()
    return (inverse / inverse.sum() * total).to_dict() if len(inverse) else {}


def risk_parity(prices, days: int = 60):
    """Weights at which every asset contributes the same share of risk, from
    the covariance of the last `days` daily returns (adds up to 1)."""
    from src.portfolio.constraints import PortfolioConstraints
    from src.portfolio.methods.risk_parity import RiskParityOptimizer
    from src.portfolio.portfolio import OptimizationInputs

    window = prices.pct_change().iloc[-days:]
    result = RiskParityOptimizer().optimize(OptimizationInputs(cov_matrix=window.cov().to_numpy()),
                                            PortfolioConstraints())
    weights = np.clip(result.weights, 0.0, None)
    return dict(zip(prices.columns, weights / weights.sum()))


def hrp(prices, days: int = 60):
    """Hierarchical risk parity (Lopez de Prado, 2016): cluster assets by the
    correlation of the last `days` daily returns, then split the money between
    clusters in inverse proportion to their variance (adds up to 1)."""
    from src.portfolio.constraints import PortfolioConstraints
    from src.portfolio.methods.hierarchical_risk_parity import HierarchicalRiskParityOptimizer
    from src.portfolio.portfolio import OptimizationInputs

    window = prices.pct_change().iloc[-days:]
    result = HierarchicalRiskParityOptimizer().optimize(OptimizationInputs(cov_matrix=window.cov().to_numpy()),
                                                        PortfolioConstraints())
    weights = np.clip(result.weights, 0.0, None)
    return dict(zip(prices.columns, weights / weights.sum()))


def ledoit_wolf(returns_sample):
    """Covariance shrunk towards equal variances and no correlations (Ledoit and Wolf,
    2004): the noisier the sample, the harder the pull. `returns_sample`: days x assets."""
    x = np.asarray(returns_sample, dtype=float)
    x = x - x.mean(axis=0)
    days, n = x.shape
    sample = x.T @ x / days
    target = np.eye(n) * np.trace(sample) / n
    distance = ((sample - target) ** 2).sum()
    noise = (((x ** 2).T @ (x ** 2)).sum() / days - (sample ** 2).sum()) / days
    pull = min(noise / distance, 1.0) if distance > 0 else 0.0
    return pull * target + (1 - pull) * sample


def min_variance(prices, days: int = 60, max_weight: float = 1.0, shrink: bool = False):
    """The long-only weights with the lowest volatility, from the covariance of the
    last `days` daily returns, each at most `max_weight` (adds up to 1; a cap
    below 1 / number of assets cannot add up to 1 and is raised to it).
    `shrink`: steady the covariance with Ledoit-Wolf shrinkage."""
    from scipy.optimize import minimize

    window = prices.pct_change().iloc[-days:]
    cov = (ledoit_wolf(window.dropna()) if shrink else window.cov().to_numpy()) * TRADING_DAYS
    n = cov.shape[0]
    max_weight = max(max_weight, 1.0 / n)
    cov = cov + np.eye(n) * 1e-10 * np.trace(cov)  # numerically safe when two assets move together
    result = minimize(lambda w: w @ cov @ w, np.full(n, 1.0 / n), jac=lambda w: 2 * cov @ w, method="SLSQP",
                      bounds=[(0.0, max_weight)] * n,
                      constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1.0}],
                      options={"ftol": 1e-12, "maxiter": 500})
    weights = np.clip(result.x, 0.0, None)
    return dict(zip(prices.columns, weights / weights.sum()))


def black_litterman(prices, days: int = 126, ic: float = 0.05, max_weight: float = 1.0):
    """Black-Litterman (1992): start from equal weight as the neutral portfolio
    (there is no market-cap data), add a momentum view on every asset from the
    last `days` daily returns, and pick the long-only weights, each at most
    `max_weight`, that best trade the blended returns against risk (adds up to 1).
    A view is ic x volatility x the asset's momentum z-score (Grinold and Kahn's
    rule): `ic`, the information coefficient, is how well momentum is assumed to
    predict returns."""
    from scipy.optimize import minimize

    from src.portfolio.methods.black_litterman import BlackLittermanEstimator
    from src.portfolio.methods.momentum_views import MomentumViewGenerator

    window = np.log(prices).diff().iloc[-days:]
    cov = window.cov().to_numpy()
    n = cov.shape[0]
    # The generator's view is tilt x z x daily volatility; the rule above, as a daily return, needs
    # tilt = ic / sqrt(252) (annual: ic x z x daily volatility x sqrt(252)).
    P, Q, omega = MomentumViewGenerator(tilt_strength=ic / math.sqrt(TRADING_DAYS)).generate_views(window.to_numpy())
    mu, sigma = BlackLittermanEstimator(risk_aversion=RISK_AVERSION).estimate(cov, P=P, Q=Q, omega=omega)
    mu, sigma = mu * TRADING_DAYS, sigma * TRADING_DAYS
    max_weight = max(max_weight, 1.0 / n)
    result = minimize(lambda w: RISK_AVERSION / 2 * w @ sigma @ w - w @ mu, np.full(n, 1.0 / n),
                      jac=lambda w: RISK_AVERSION * sigma @ w - mu, method="SLSQP",
                      bounds=[(0.0, max_weight)] * n,
                      constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1.0}],
                      options={"ftol": 1e-12, "maxiter": 500})
    weights = np.clip(result.x, 0.0, None)
    return dict(zip(prices.columns, weights / weights.sum()))


def normalize(weights, total: float = 1.0):
    """Scale weights so they add up to `total`."""
    weights = dict(weights)
    s = sum(weights.values())
    return {a: w * total / s for a, w in weights.items()} if s > 0 else {}


def cap(weights, max_weight: float):
    """Limit every weight to `max_weight`; the excess stays in cash."""
    return {a: min(w, max_weight) for a, w in dict(weights).items()}


LIBRARY = {f.__name__: f for f in (returns, momentum, sma, ema, rsi, volatility, zscore, drawdown,
                                   top, bottom, equal_weight, inverse_volatility, risk_parity, hrp, min_variance,
                                   black_litterman, normalize, cap)}


def describe_library():
    """Signature and description of every function, for the editor's library tab."""
    import inspect

    items = [{"name": "data.history", "signature": "data.history(days=None)", "doc": Data.history.__doc__},
             {"name": "data.current", "signature": "data.current()", "doc": Data.current.__doc__},
             {"name": "data.assets", "signature": "data.assets", "doc": Data.assets.__doc__},
             {"name": "data.date", "signature": "data.date", "doc": Data.date.__doc__}]
    for name, func in LIBRARY.items():
        items.append({"name": name, "signature": f"{name}{inspect.signature(func)}",
                      "doc": " ".join((func.__doc__ or "").split())})
    return items


TEMPLATES = {
    "Moving-average trend": '''# Hold every asset trading above its 200-day average, equally weighted.
def initialize(context):
    context.lookback = 200

def target_weights(context, data):
    prices = data.history()
    above = prices.iloc[-1] > sma(prices, 200)
    return equal_weight([a for a in data.assets if above[a]])
''',
    "Momentum top 5": '''# Six-month momentum, skipping the latest month; hold the best five
# that are actually rising.
def initialize(context):
    context.lookback = 150

def target_weights(context, data):
    prices = data.history()
    scores = momentum(prices, days=126, skip=21)
    winners = top(scores[scores > 0], 5)
    return equal_weight(winners)
''',
    "Inverse volatility": '''# Spread risk evenly: calmer assets get more weight.
def initialize(context):
    context.lookback = 60

def target_weights(context, data):
    return inverse_volatility(data.history(), days=60)
''',
    "RSI mean reversion": '''# Buy assets that look oversold (RSI below 30), at most 20% each.
def initialize(context):
    context.lookback = 60

def target_weights(context, data):
    prices = data.history()
    oversold = rsi(prices, 14) < 30
    picks = [a for a in data.assets if oversold[a]]
    return cap(equal_weight(picks), 0.20)
''',
}
