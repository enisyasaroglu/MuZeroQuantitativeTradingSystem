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

import math
from dataclasses import asdict, dataclass
from datetime import date
from typing import Dict, Optional, Protocol, Tuple

import numpy as np
import pandas as pd

from src.portfolio.constraints import PortfolioConstraints
from src.portfolio.methods.risk_parity import RiskParityOptimizer
from src.portfolio.portfolio import OptimizationInputs
from src.service import signals
from src.service.market_data import PriceHistory
from src.service.strategy_library import black_litterman, hrp, min_variance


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
    """One setting of a built-in strategy: its default and allowed range.

    `help` says what the setting does and what changing it tends to do;
    `source` says where the default comes from. No default is called
    "recommended": none has been shown to work better out of sample here."""

    label: str
    default: float
    low: float
    high: float
    integer: bool = True
    help: str = ""
    source: str = ""
    switch: bool = False  # an on/off setting: 1 on, 0 off, shown as a toggle

    def spec(self, name: str) -> dict:
        return {"name": name, "label": self.label, "default": self.default, "min": self.low,
                "max": self.high, "integer": self.integer, "help": self.help, "source": self.source,
                "switch": self.switch}


@dataclass(frozen=True)
class About:
    """What a strategy is, for the library: the idea, its trade-offs and where it comes from."""

    principle: str              # the idea it relies on, and why it might work
    strengths: Tuple[str, ...]
    weaknesses: Tuple[str, ...]
    suits: str                  # market conditions where it tends to do well, and badly
    in_practice: str            # how professional investors use the same idea
    references: Tuple[str, ...]  # published sources


class BuiltIn:
    """A built-in strategy whose settings are declared in PARAMS.

    `Cls(**params)` checks every setting (known name, a number, in range,
    whole where it must be) and fills in defaults, so a portfolio or
    backtest can never run with a setting the strategy does not accept.
    """

    name = "built_in"
    REBALANCE = "daily"  # the rebalance schedule new portfolios start with; the user can change it
    PARAMS: Dict[str, Param] = {}
    ABOUT: Optional[About] = None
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

    def editor_code(self) -> Optional[str]:
        """This strategy, with its current settings, as code for the strategy editor;
        None for a strategy that learns from data and so has no fixed rule to show."""
        return self.CODE.format(**self.params).lstrip() if self.CODE else None


class EqualWeight(BuiltIn):
    """1/N in every asset. Hard to beat out of sample (DeMiguel et al., 2009)."""

    name = "equal_weight"
    lookback = 1
    ABOUT = About(
        principle="Estimating which assets will do best, or how they move together, is so noisy that "
                  "ignoring the estimates often beats using them. Equal weight makes no forecast at all.",
        strengths=("No parameters, so nothing to overfit", "Fully diversified across the chosen assets",
                   "A demanding benchmark: many optimised portfolios fail to beat it out of sample"),
        weaknesses=("Ignores risk: a volatile asset gets the same money as a calm one, so it dominates the "
                    "portfolio's swings", "Always fully invested, so it takes the whole of every crash"),
        suits="Any market, as a baseline. It lags when one asset class leads for years, as US equities did "
              "in the 2010s, and suffers fully in broad sell-offs.",
        in_practice="Equal-weight index funds (for example on the S&P 500) and the usual benchmark for "
                    "judging allocation research.",
        references=("DeMiguel, Garlappi and Uppal (2009), Optimal versus naive diversification: how "
                    "inefficient is the 1/N portfolio strategy?, Review of Financial Studies 22(5)",))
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
    PARAMS = {"window": Param(
        "Covariance window (days)", 60, 20, 252,
        help="Days of returns used to estimate volatility and correlation. Shorter reacts faster when risk "
             "changes but is noisier and trades more; longer is steadier but slow after a shock.",
        source="60 days: a common choice for daily data; not tuned here")}
    ABOUT = About(
        principle="Spread risk, not money: each asset contributes the same share of the portfolio's "
                  "volatility, so no single asset class drives the result. It needs no return forecasts.",
        strengths=("Balanced across asset classes; usually far smaller drawdowns than equal weight",
                   "Uses only risk estimates, which are more reliable than return estimates"),
        weaknesses=("Holds a lot of bonds, so it suffers when stocks and bonds fall together, as in 2022",
                    "Without leverage its returns are modest; institutional versions borrow to scale up",
                    "Correlations measured over a short window can change abruptly in a crisis"),
        suits="Calm markets with falling or stable interest rates and low stock-bond correlation. Rising "
              "rates and inflation shocks hurt it.",
        in_practice="Bridgewater's All Weather approach and many 'risk parity' funds; typically leveraged to a "
                    "volatility target.",
        references=("Maillard, Roncalli and Teiletche (2010), The properties of equally weighted risk "
                    "contribution portfolios, Journal of Portfolio Management 36(4)",
                    "Asness, Frazzini and Pedersen (2012), Leverage aversion and risk parity, Financial "
                    "Analysts Journal 68(1)"))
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
    PARAMS = {
        "k": Param("Assets held", 3, 1, 20,
                   help="How many of the best performers to hold. Fewer is more concentrated: more return when "
                        "the leaders keep leading, larger losses when they turn.",
                   source="3: half of the six research ETFs; a convention, not tested evidence"),
        "window": Param("Momentum window (days)", 126, 21, 252,
                        help="How far back returns are ranked. Shorter windows react faster but chase noise "
                             "and trade more; longer ones are steadier but late at turning points.",
                        source="126 days (6 months): inside the 3-12 month range Jegadeesh and Titman (1993) "
                               "found to work"),
    }
    ABOUT = About(
        principle="Assets that rose most over the past months tend to keep rising for a while, probably "
                  "because investors under-react to news and then pile in. Requiring a positive return adds "
                  "an absolute trend filter.",
        strengths=("One of the most widely documented return patterns, across countries and asset classes",
                   "The positive-return rule moves to cash in long bear markets"),
        weaknesses=("Momentum crashes: sharp reversals, often when a bear market ends, can erase years of gains",
                    "High turnover, so costs matter", "Concentrated in a few assets at a time"),
        suits="Persistent trends in either direction. It struggles in choppy, range-bound markets and at "
              "sudden turning points.",
        in_practice="Factor funds and indices (for example MSCI momentum indices and AQR's momentum funds), and "
                    "as one of the standard equity factors.",
        references=("Jegadeesh and Titman (1993), Returns to buying winners and selling losers, Journal of "
                    "Finance 48(1)",
                    "Asness, Moskowitz and Pedersen (2013), Value and momentum everywhere, Journal of Finance "
                    "68(3)",
                    "Daniel and Moskowitz (2016), Momentum crashes, Journal of Financial Economics 122(2)"))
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
    PARAMS = {"window": Param(
        "Moving average (days)", 200, 20, 300,
        help="Length of the average an asset must stay above. Longer: fewer false signals, but later exits "
             "and re-entries. Shorter: quicker, but more whipsaws and costs.",
        source="200 days: about Faber's ten-month average (2007)")}
    ABOUT = About(
        principle="Time-series momentum: an asset's own recent trend tends to persist, so holding it only "
                  "while it trades above its long-run average sidesteps much of a prolonged decline.",
        strengths=("Historically cut drawdowns in long bear markets (2000-02, 2008)", "Simple and transparent",
                   "Each asset decided on its own, so it diversifies across trends"),
        weaknesses=("Whipsaws: in sideways markets it sells low and buys back higher, repeatedly",
                    "Late by design: it gives up the first part of every rebound",
                    "Useless against one-day crashes such as October 1987 or March 2020's opening fall"),
        suits="Long, persistent trends and slow bear markets. It does badly in volatile, trendless markets.",
        in_practice="Trend following is the core of managed-futures funds (CTAs) such as Man AHL, Winton and "
                    "AQR's managed futures strategies, applied with many more markets and leverage.",
        references=("Faber (2007), A quantitative approach to tactical asset allocation, Journal of Wealth "
                    "Management 9(4)",
                    "Moskowitz, Ooi and Pedersen (2012), Time series momentum, Journal of Financial "
                    "Economics 104(2)",
                    "Hurst, Ooi and Pedersen (2017), A century of evidence on trend-following investing, "
                    "Journal of Portfolio Management 44(1)"))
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
    PARAMS = {"window": Param(
        "Volatility window (days)", 60, 20, 252,
        help="Days of returns used to measure each asset's volatility. Shorter reacts faster to calm or "
             "stormy periods but trades more.",
        source="60 days: a common choice for daily data; not tuned here")}
    ABOUT = About(
        principle="Give each asset money in inverse proportion to its volatility, so each contributes roughly "
                  "the same risk. It equals risk parity when all assets are equally correlated.",
        strengths=("Simpler and more stable than risk parity: no correlations to estimate",
                   "Tilts away from assets whose volatility jumps, which often precedes losses"),
        weaknesses=("Ignores correlation: two highly correlated assets are treated as independent",
                    "Like risk parity, heavy in bonds, so exposed to rate shocks"),
        suits="Markets where volatility clusters and persists. Sudden jumps from calm conditions catch it "
              "fully invested in the 'calm' asset.",
        in_practice="Volatility-weighted indices and a common first step of risk budgeting in multi-asset funds.",
        references=("Kirby and Ostdiek (2012), It's all in the timing: simple active portfolio strategies that "
                    "outperform naive diversification, Journal of Financial and Quantitative Analysis 47(2)",
                    "Maillard, Roncalli and Teiletche (2010), Journal of Portfolio Management 36(4)"))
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
    PARAMS = {
        "fast": Param("Fast average (days)", 50, 5, 100,
                      help="The short average. Shorter makes the rule quicker to react and to trade.",
                      source="50 days: the traditional 'golden cross'"),
        "slow": Param("Slow average (days)", 200, 20, 300,
                      help="The long average that defines the trend. Longer means fewer, later signals.",
                      source="200 days: the traditional 'golden cross'"),
    }
    ABOUT = About(
        principle="When the short-term average climbs above the long-term one, the trend has turned up; the "
                  "asset is held until the averages cross back.",
        strengths=("Slower to flip than a price-versus-average rule, so fewer whipsaws",
                   "Among the oldest documented technical rules"),
        weaknesses=("Signals lag twice over (two averages), so exits come late",
                    "Its historical edge on US stocks largely disappeared after the 1980s once tested "
                    "honestly for data snooping"),
        suits="Long trends; like every trend rule it loses in choppy markets.",
        in_practice="Mostly a component or filter in broader trend-following systems, rarely used alone.",
        references=("Brock, Lakonishok and LeBaron (1992), Simple technical trading rules and the stochastic "
                    "properties of stock returns, Journal of Finance 47(5)",
                    "Sullivan, Timmermann and White (1999), Data-snooping, technical trading rule performance, "
                    "and the bootstrap, Journal of Finance 54(5)"))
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


class HierarchicalRiskParity(BuiltIn):
    """Diversify across clusters of similar assets, then within each cluster.

    Groups assets by how closely their recent returns move together, then
    splits the money down the tree in inverse proportion to each group's
    variance (Lopez de Prado, 2016). It never inverts the full covariance
    matrix, which makes it steadier than classic optimisers.
    """

    name = "hrp"
    PARAMS = {"window": Param(
        "Covariance window (days)", 60, 20, 252,
        help="Days of returns used to estimate correlations and variances. Shorter reacts faster but the "
             "clusters change more often.",
        source="60 days: a common choice for daily data; not tuned here")}
    ABOUT = About(
        principle="Correlated assets are partly the same bet. Clustering them first and budgeting risk between "
                  "clusters avoids double-counting, without the unstable matrix inversion of mean-variance.",
        strengths=("Stable weights under estimation error; designed to do well out of sample",
                   "Respects the structure of the market (stocks with stocks, bonds with bonds)"),
        weaknesses=("The clustering can flip between days, changing weights", "Like risk parity, it leans "
                    "towards calm assets such as bonds", "Few assets (six ETFs) give the tree little to work with"),
        suits="Larger, varied universes with clear groups. With a handful of assets it behaves much like "
              "inverse volatility.",
        in_practice="Used in quantitative asset management as a robust alternative to mean-variance; it is "
                    "available in common portfolio libraries.",
        references=("Lopez de Prado (2016), Building diversified portfolios that outperform out of sample, "
                    "Journal of Portfolio Management 42(4)",))
    CODE = """
# Hierarchical risk parity: cluster assets by the correlation of the last
# {window} days of returns and split risk between and within clusters.
def initialize(context):
    context.lookback = {window} + 1

def target_weights(context, data):
    return hrp(data.history(), days={window})
"""

    @property
    def lookback(self):
        return self.window + 1

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        return pd.Series(hrp(prices.iloc[-self.lookback:], days=self.window)).reindex(prices.columns)


class MinimumVariance(BuiltIn):
    """The least volatile long-only mix of the assets, with a cap per asset.

    Solves for the weights with the lowest expected volatility, from the
    covariance of recent daily returns; no return forecasts are used.
    """

    name = "min_variance"
    PARAMS = {
        "window": Param("Covariance window (days)", 126, 20, 504,
                        help="Days of returns used to estimate risk. Minimum variance relies heavily on these "
                             "estimates, so longer windows give steadier weights; shorter ones react faster.",
                        source="126 days (6 months): a convention; not tuned here"),
        "max_weight": Param("Maximum per asset", 0.4, 0.1, 1.0, integer=False,
                            help="Cap on any one asset. Without it the optimiser often puts nearly everything "
                                 "in the calmest asset (usually bonds).",
                            source="40%: the default per-asset limit of new portfolios"),
        "shrink": Param("Ledoit-Wolf shrinkage", 0, 0, 1, switch=True,
                        help="Pulls the risk estimate towards equal variances and no correlations, further when "
                             "the data are noisy. It matters most with many assets and a short window.",
                        source="Off: the plain estimate, as before (test: docs/evaluations/ledoit_wolf.md)"),
    }
    ABOUT = About(
        principle="The 'low-volatility anomaly': calmer portfolios have historically earned about as much as "
                  "riskier ones, so minimising risk improves risk-adjusted return. It needs no forecasts of "
                  "returns, only of risk.",
        strengths=("Lowest volatility and usually the smallest drawdowns of the risk-based methods",
                   "Uses only risk estimates, which are more reliable than return estimates"),
        weaknesses=("Concentrates in a few calm assets, so it depends on the cap", "Very sensitive to errors in "
                    "the covariance estimate", "Lags strong bull markets in risky assets"),
        suits="Falling or volatile markets. It trails in strong rallies led by volatile assets.",
        in_practice="Minimum-volatility index funds (for example on MSCI minimum volatility indices) and "
                    "low-risk equity strategies.",
        references=("Clarke, de Silva and Thorley (2006), Minimum-variance portfolios in the U.S. equity "
                    "market, Journal of Portfolio Management 33(1)",
                    "Frazzini and Pedersen (2014), Betting against beta, Journal of Financial Economics "
                    "111(1)",
                    "Ledoit and Wolf (2004), A well-conditioned estimator for large-dimensional covariance "
                    "matrices, Journal of Multivariate Analysis 88(2)"))
    CODE = """
# Minimum variance: the long-only weights with the lowest volatility over the
# last {window} days of returns, at most {max_weight:g} in any asset.
# shrink=1 steadies the risk estimate with Ledoit-Wolf shrinkage.
def initialize(context):
    context.lookback = {window} + 1

def target_weights(context, data):
    return min_variance(data.history(), days={window}, max_weight={max_weight}, shrink={shrink})
"""

    @property
    def lookback(self):
        return self.window + 1

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        return pd.Series(min_variance(prices.iloc[-self.lookback:], days=self.window, max_weight=self.max_weight,
                                      shrink=self.shrink)).reindex(prices.columns)


class ShortTermReversal(BuiltIn):
    """Buy the recent losers: hold the k assets that fell most over the last few days.

    Mean reversion: short-term moves often partly reverse as temporary
    selling pressure fades (Lehmann, 1990; Jegadeesh, 1990). Equal share
    in each of the k worst performers, rebalanced daily.
    """

    name = "reversal"
    PARAMS = {
        "k": Param("Assets held", 2, 1, 20,
                   help="How many of the worst recent performers to hold. Fewer is more concentrated.",
                   source="2: a convention for a six-asset universe; not tested evidence"),
        "window": Param("Look-back (days)", 5, 1, 21,
                        help="The period over which losers are measured. Reversal is a short-horizon effect; "
                             "beyond about a month, momentum tends to take over.",
                        source="5 days (one week): the horizon Lehmann (1990) studied"),
    }
    ABOUT = About(
        principle="Prices overshoot in the short run when investors trade on liquidity needs or over-react; "
                  "providing liquidity to them, by buying what just fell, earns the rebound.",
        strengths=("Diversifies trend strategies: it tends to do well when they struggle in choppy markets",
                   "Each position is held only briefly"),
        weaknesses=("Very high turnover: costs can wipe out the effect, and for large, liquid assets it has "
                    "weakened considerably", "Catches falling knives: a loser can keep falling in a real "
                    "sell-off", "No cash filter: always fully invested"),
        suits="Range-bound, liquid markets with no strong trend. It does badly in persistent declines and "
              "momentum-driven markets.",
        in_practice="Statistical-arbitrage and market-making desks trade short-term reversal across thousands "
                    "of stocks, long and short, at low cost; that is very different from a six-ETF version.",
        references=("Lehmann (1990), Fads, martingales, and market efficiency, Quarterly Journal of Economics "
                    "105(1)",
                    "Jegadeesh (1990), Evidence of predictable behavior of security returns, Journal of "
                    "Finance 45(3)"))
    CODE = """
# Short-term reversal: hold an equal share of the {k} assets with the lowest
# return over the last {window} days.
def initialize(context):
    context.lookback = {window} + 1

def target_weights(context, data):
    prices = data.history()
    losers = bottom(returns(prices, days={window}), {k})
    slots = min({k}, len(data.assets))
    return {{a: 1.0 / slots for a in losers}}
"""

    @property
    def lookback(self):
        return self.window + 1

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        change = prices.iloc[-1] / prices.iloc[-1 - self.window] - 1.0
        losers = change.sort_values(ascending=True).head(self.k).index
        weights = pd.Series(0.0, index=prices.columns)
        weights[losers] = 1.0 / min(self.k, prices.shape[1])
        return weights


SKIP_DAYS = 21  # the most recent month, left out of 12-1 momentum


class StockRanker(BuiltIn):
    """Rank stocks on momentum (and optionally low volatility); hold the best k in an uptrend.

    Each day every asset gets a score: its percentile rank on 12-1 momentum
    (the return over the past year, skipping the latest month) times the
    momentum weight, plus its percentile rank on low volatility times the
    low-volatility weight. With the trend rule on, only assets trading above
    their 200-day average are eligible. The k best eligible assets get an
    equal share; a slot with no eligible asset stays in cash. Rebalance it
    monthly: ranked daily, it turns over many times a year.
    """

    name = "stock_ranker"
    REBALANCE = "monthly"
    PARAMS = {
        "k": Param("Stocks held", 10, 1, 50,
                   help="How many of the best-ranked stocks to hold. Fewer is more concentrated: more exposed "
                        "to each pick, right or wrong. More is closer to the market.",
                   source="10: a common size for a concentrated factor portfolio; not tested evidence"),
        "momentum_weight": Param("Momentum weight", 1.0, 0.0, 1.0, integer=False,
                                 help="How much 12-1 momentum counts in the score. 0 leaves it out.",
                                 source="1: momentum alone did best of the blends tried on 2005-2018 (training "
                                        "years only; docs/findings.md)"),
        "lowvol_weight": Param("Low-volatility weight", 0.0, 0.0, 1.0, integer=False,
                               help="How much low volatility counts in the score. Raising it favours calm stocks: "
                                    "smaller losses in sell-offs, usually lower returns in rallies.",
                               source="0: on 2005-2018 adding it lowered both return and Sharpe in this universe "
                                      "(training years only; docs/findings.md)"),
        "trend": Param("Trend rule", 1, 0, 1, switch=True,
                       help="On: a stock must trade above its trend average to be held, so slots move to cash in "
                            "broad declines. Off: always fully invested in the top k.",
                       source="On: Faber (2007); it cut drawdowns in long bear markets"),
        "window": Param("Momentum window (days)", 252, 63, 252,
                        help="The period whose return is ranked, of which the latest month is skipped. "
                             "Shorter windows react faster but trade more.",
                        source="252 days skipping 21 (12-1 momentum): the standard definition since "
                               "Jegadeesh and Titman (1993) and Carhart (1997)"),
        "vol_days": Param("Volatility window (days)", 63, 21, 252,
                          help="The period over which daily volatility is measured for the low-volatility "
                               "rank. Longer is steadier.",
                          source="63 days (3 months): a common short estimation window; not tested evidence"),
        "trend_days": Param("Trend average (days)", 200, 20, 300,
                            help="A stock must trade above its average over this many days to be held. "
                                 "Longer: fewer exits, later ones.",
                            source="200 days: about Faber's ten-month average (2007)"),
    }
    ABOUT = About(
        principle="Winners of the past year tend to keep outperforming for a while (momentum), probably because "
                  "investors under-react to news. Calmer stocks have historically earned about as much as "
                  "riskier ones with smaller losses (the low-volatility anomaly), and can be blended in. The "
                  "trend rule moves a slot to cash when a stock falls below its long-run average.",
        strengths=("Each signal is published, replicated across decades and countries, and simple to audit",
                   "Every part can be switched and weighted, so its contribution can be tested",
                   "The trend rule steps toward cash in broad declines"),
        weaknesses=("The stock list is today's large caps, so a backtest is optimistic: companies that shrank "
                    "or failed are missing (survivorship bias), and momentum is flattered most",
                    "Momentum crashes at sharp market turns", "Concentrated in a few sectors at a time",
                    "On 2005-2018 no blend beat an equal weight of the same stocks on Sharpe"),
        suits="Markets with persistent leadership. It lags in sharp rebounds led by beaten-down stocks (2009, "
              "late 2020).",
        in_practice="Multi-factor equity funds and indices (for example MSCI's momentum and minimum-volatility "
                    "indices and AQR's style funds) combine ranked signals like these, across thousands of "
                    "stocks, rebalanced monthly or quarterly with sector and risk controls.",
        references=("Jegadeesh and Titman (1993), Returns to buying winners and selling losers, Journal of "
                    "Finance 48(1)",
                    "Carhart (1997), On persistence in mutual fund performance, Journal of Finance 52(1)",
                    "Ang, Hodrick, Xing and Zhang (2006), The cross-section of volatility and expected returns, "
                    "Journal of Finance 61(1)",
                    "Blitz and van Vliet (2007), The volatility effect, Journal of Portfolio Management 34(1)",
                    "Faber (2007), A quantitative approach to tactical asset allocation, Journal of Wealth "
                    "Management 9(4)"))
    CODE = """
# Stock ranker: score = {momentum_weight} x rank on 12-1 momentum + {lowvol_weight} x rank on
# low volatility. With the trend rule on ({trend}), only assets above their
# {trend_days}-day average count. Hold the best {k} in equal shares; an empty slot stays in cash.
def initialize(context):
    context.lookback = max({window} + 1, {vol_days} + 1, {trend_days})

def target_weights(context, data):
    prices = data.history()
    trend = momentum(prices, days={window} - 21, skip=21)
    calm = -volatility(prices, days={vol_days})
    score = {momentum_weight} * trend.rank(pct=True) + {lowvol_weight} * calm.rank(pct=True)
    if {trend}:
        score = score[prices.iloc[-1] > sma(prices, {trend_days})]
    picks = top(score.dropna(), {k})
    slots = min({k}, len(data.assets))
    return {{a: 1.0 / slots for a in picks}}
"""

    def check(self):
        if self.momentum_weight + self.lowvol_weight <= 0:
            raise ValueError("stock_ranker: the momentum and low-volatility weights cannot both be 0")

    @property
    def lookback(self):
        return max(self.window + 1, self.vol_days + 1, self.trend_days)

    def scores(self, prices: pd.DataFrame) -> pd.Series:
        """Each eligible asset's score, best first; with the trend rule on, assets below
        their trend average are left out."""
        _require(prices, self.lookback, self.name)
        trend = prices.iloc[-1 - SKIP_DAYS] / prices.iloc[-1 - self.window] - 1.0
        calm = -prices.pct_change(fill_method=None).iloc[-self.vol_days:].std()
        score = self.momentum_weight * trend.rank(pct=True) + self.lowvol_weight * calm.rank(pct=True)
        if self.trend:
            score = score[prices.iloc[-1] > prices.iloc[-self.trend_days:].mean()]
        return score.dropna().sort_values(ascending=False)  # as top() in the editor

    def target_weights(self, prices):
        picks = self.scores(prices).head(self.k).index
        weights = pd.Series(0.0, index=prices.columns)
        weights[picks] = 1.0 / min(self.k, prices.shape[1])
        return weights


class VolatilityScaledTrend(BuiltIn):
    """Trend following sized by risk: hold each asset in an uptrend, sized so each carries similar risk.

    Time-series momentum as trend-following funds run it (Moskowitz, Ooi
    and Pedersen, 2012), long-only: an asset whose return over the window
    is positive gets a weight of target volatility / number of assets /
    its own volatility, capped per asset. If the weights add up to more
    than 100% they are scaled down: no leverage. Assets in a downtrend,
    and any weight left over, stay in cash.
    """

    name = "vol_trend"
    REBALANCE = "monthly"
    PARAMS = {
        "window": Param("Trend window (days)", 252, 21, 252,
                        help="An asset is held while its return over this period is positive. Shorter reacts "
                             "faster to turns but whipsaws more.",
                        source="252 days (12 months): the main horizon in Moskowitz, Ooi and Pedersen (2012)"),
        "vol_days": Param("Volatility window (days)", 63, 20, 252,
                          help="The period over which each asset's volatility is measured for sizing. Shorter "
                               "adapts faster to calm and stress.",
                          source="63 days (3 months): a common estimation window; not tested evidence"),
        "target_vol": Param("Target volatility (annual)", 0.10, 0.02, 0.40, integer=False,
                            help="The portfolio risk the sizing aims at if all assets trend up and were "
                                 "uncorrelated. Higher holds more and risks more; capped at 100% invested.",
                            source="10%: about a balanced fund's risk; the paper uses 40% per asset with "
                                   "leverage, which this long-only version does not allow"),
        "max_weight": Param("Largest position", 0.40, 0.05, 1.0, integer=False,
                            help="No asset gets more than this, however calm it is. Stops a very calm asset "
                                 "(short bonds, say) from taking most of the money.",
                            source="40%: the service's default risk limit; not tested evidence"),
    }
    ABOUT = About(
        principle="An asset's own past-year trend tends to persist, and sizing every position by its volatility "
                  "makes each contribute similar risk, so calm and volatile assets can sit in one portfolio. "
                  "Together they cut exposure as markets turn down and as they get more volatile.",
        strengths=("The core method of managed-futures funds, documented over more than a century of data",
                   "Cuts exposure automatically in volatile sell-offs", "Each asset decided on its own; "
                   "readable and auditable"),
        weaknesses=("Whipsaws in trendless markets, and late at turning points by design",
                    "Long-only: it cannot profit from falling markets as the funds do",
                    "Volatility measured on the past can be low just before a shock"),
        suits="Long, persistent trends in either direction across varied assets. It does badly in choppy, "
              "range-bound markets and sudden reversals.",
        in_practice="Managed-futures (CTA) funds such as Man AHL, Winton and AQR's managed futures strategies, "
                    "across about a hundred futures markets, long and short, with leverage.",
        references=("Moskowitz, Ooi and Pedersen (2012), Time series momentum, Journal of Financial Economics "
                    "104(2)",
                    "Hurst, Ooi and Pedersen (2017), A century of evidence on trend-following investing, "
                    "Journal of Portfolio Management 44(1)",
                    "Harvey et al. (2018), The impact of volatility targeting, Journal of Portfolio Management "
                    "45(1)"))
    CODE = """
# Volatility-scaled trend: hold each asset whose {window}-day return is positive, sized
# {target_vol} / number of assets / its {vol_days}-day volatility, at most {max_weight} each,
# scaled down if the total is over 100%. The rest stays in cash.
def initialize(context):
    context.lookback = max({window}, {vol_days}) + 1

def target_weights(context, data):
    prices = data.history()
    up = returns(prices, days={window}) > 0
    vol = volatility(prices, days={vol_days})
    share = {target_vol} / len(data.assets)
    weights = {{a: min(share / vol[a], {max_weight}) for a in data.assets if up[a] and vol[a] > 0}}
    total = sum(weights.values())
    if total > 1:
        weights = {{a: w / total for a, w in weights.items()}}
    return weights
"""

    @property
    def lookback(self):
        return max(self.window, self.vol_days) + 1

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        up = prices.iloc[-1] / prices.iloc[-1 - self.window] - 1.0 > 0
        vol = prices.pct_change().iloc[-self.vol_days:].std() * np.sqrt(252)
        held = up & (vol > 0)
        weights = pd.Series(0.0, index=prices.columns)
        weights[held] = np.minimum(self.target_vol / prices.shape[1] / vol[held], self.max_weight)
        total = weights.sum()
        return weights / total if total > 1 else weights


class VolatilityManaged(BuiltIn):
    """Equal weight, with the whole portfolio scaled down when its recent volatility is above a target.

    Volatility-managed portfolios (Moreira and Muir, 2017): risk is
    measured on the last month of the equal-weight portfolio's daily
    returns, and the money invested is target volatility / that
    volatility, at most 100% (no leverage). The rest is held in cash.
    """

    name = "vol_managed"
    REBALANCE = "monthly"
    PARAMS = {
        "vol_days": Param("Volatility window (days)", 21, 10, 126,
                          help="The period over which the portfolio's volatility is measured. Shorter reacts "
                               "faster to a sell-off but moves money more often.",
                          source="21 days (one month): the paper scales by the previous month's variance"),
        "target_vol": Param("Target volatility (annual)", 0.10, 0.02, 0.40, integer=False,
                            help="The portfolio risk it aims at. When markets are calmer than this it is fully "
                                 "invested; when they are more volatile it holds cash in proportion.",
                            source="10%: about a balanced fund's risk; the paper matches the unmanaged "
                                   "portfolio's average volatility, which needs leverage"),
    }
    ABOUT = About(
        principle="Volatility clusters and is partly predictable, but expected returns do not rise as much when "
                  "volatility does. Holding less after volatile weeks and more after calm ones keeps risk "
                  "steadier and has improved risk-adjusted returns in the published tests.",
        strengths=("One rule on top of any portfolio; easy to explain and audit",
                   "Cuts exposure in prolonged, volatile sell-offs such as 2008",
                   "Uses only prices and needs no return forecast"),
        weaknesses=("Without leverage it can only reduce risk, so in calm years it is simply equal weight",
                    "Late in sudden crashes: the volatility it reacts to has already happened",
                    "Can sell after a shock and miss the rebound (2020)"),
        suits="Long, volatile bear markets. It adds little in calm markets and loses some of the recovery after "
              "short, sharp shocks.",
        in_practice="Volatility targeting by risk-parity funds, managed-volatility index funds and many pension "
                    "plans' risk overlays; usually with leverage in calm periods.",
        references=("Moreira and Muir (2017), Volatility-managed portfolios, Journal of Finance 72(4)",
                    "Harvey et al. (2018), The impact of volatility targeting, Journal of Portfolio Management "
                    "45(1)",
                    "Cederburg et al. (2020), On the performance of volatility-managed portfolios, Journal of "
                    "Financial Economics 138(1)"))
    CODE = """
# Volatility-managed equal weight: invest {target_vol} / the equal-weight portfolio's
# volatility over the last {vol_days} days, at most 100%, split equally. The rest stays in cash.
def initialize(context):
    context.lookback = {vol_days} + 1

def target_weights(context, data):
    prices = data.history()
    daily = prices.pct_change().iloc[-{vol_days}:].mean(axis=1)
    vol = daily.std() * 252 ** 0.5
    invested = min(1.0, {target_vol} / vol) if vol > 0 else 1.0
    return equal_weight(data.assets, total=invested)
"""

    @property
    def lookback(self):
        return self.vol_days + 1

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        vol = prices.pct_change().iloc[-self.vol_days:].mean(axis=1).std() * np.sqrt(252)
        invested = min(1.0, self.target_vol / vol) if vol > 0 else 1.0
        return pd.Series(invested / prices.shape[1], index=prices.columns)


class SteadyCore(BuiltIn):
    """Mostly SPY, held back when markets turn wild, with a fixed share in gold.

    Gold (GLD) always gets its fixed share. The rest is the core: SPY, scaled
    by target volatility / SPY's recent volatility, at most 100% (no
    leverage). What the core does not invest stays in cash. Pre-registered in
    docs/evaluations/steady_core.md.
    """

    name = "steady_core"
    REBALANCE = "monthly"
    needs_tickers = ("GLD", "SPY")
    PARAMS = {
        "gold": Param("Gold share", 0.20, 0.0, 0.5, integer=False,
                      help="The fixed share held in gold; the rest is the SPY core. More gold moves the portfolio "
                           "further from the stock market, in both directions.",
                      source="20%: a round number fixed in the pre-registration"),
        "manage": Param("Volatility rule", 1, 0, 1, switch=True,
                        help="On: hold less SPY when it has been volatile. Off: a plain fixed mix.",
                        source="On: fixed in the pre-registration"),
        "vol_days": Param("Volatility window (days)", 21, 10, 126,
                          help="The period over which SPY's volatility is measured. Shorter reacts faster but "
                               "trades more.",
                          source="21 days: as in Volatility-Managed SPY"),
        "target_vol": Param("Target volatility (annual)", 0.15, 0.02, 0.40, integer=False,
                            help="The core is fully invested while SPY is calmer than this, and cut in proportion "
                                 "when it is wilder.",
                            source="15%: as in Volatility-Managed SPY"),
    }
    ABOUT = About(
        principle="Two separate ideas. Volatility clusters, so holding less after wild weeks keeps risk steadier. "
                  "Gold has moved largely independently of stocks, so a fixed share can soften stock crashes.",
        strengths=("Two assets and one rule: easy to explain and cheap to run",
                   "Two different defences against a stock crash", "No borrowing, shorting or stock picking"),
        weaknesses=("Its pre-registered test passed, but the gain could be luck: Sharpe 0.85 against 0.79 for SPY in "
                    "2012-2026, with a lower return, 11.4% a year against 14.3% (docs/evaluations/steady_core.md)",
                    "Usually earns less than SPY when stocks rise strongly",
                    "Late in sudden crashes, and can miss the rebound",
                    "Gold pays no income and can lag for a decade"),
        suits="Long, volatile bear markets and periods when gold holds up. It lags in strong, calm bull markets.",
        in_practice="Multi-asset funds combine volatility targeting with diversifiers such as gold, usually "
                    "alongside bonds.",
        references=("Moreira and Muir (2017), Volatility-managed portfolios, Journal of Finance 72(4)",
                    "Baur and Lucey (2010), Is gold a hedge or a safe haven?, Financial Review 45(2)"))

    @property
    def lookback(self):
        return self.vol_days + 1

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        vol = prices["SPY"].pct_change().iloc[-self.vol_days:].std() * np.sqrt(252)
        invested = min(1.0, self.target_vol / vol) if self.manage and vol > 0 else 1.0
        weights = pd.Series(0.0, index=prices.columns)
        weights["GLD"], weights["SPY"] = self.gold, (1 - self.gold) * invested
        return weights


class QualityValue(BuiltIn):
    """The 20 cheapest S&P 500 stocks that are also profitable, not deep in debt and not collapsing in price.

    Cheapness is the valuation agent's score (the Valuation page), from its
    newest verdicts. To qualify, a company needs a return on capital of at
    least 10% (financials: return on equity), net debt of at most 3 times
    operating profit (financials exempt) and a 12-month return, skipping the
    latest month, of at least -10%. At most 5 come from one sector; each gets
    5% and unfilled places stay in cash. It needs verdicts under 45 days old:
    run `python -m src.service valuation` each month. Past verdicts do not
    exist, so the Backtest page cannot test it; its historical test is in
    docs/evaluations/four_strategies_2026_12.md.
    """

    name = "quality_value"
    REBALANCE = "monthly"
    MAX_AGE_DAYS = 45
    store = None  # set by get_strategy: where the verdicts are
    ABOUT = About(
        principle="Cheap stocks are often cheap for a reason. Asking for profits, modest debt and a price that is "
                  "not collapsing tries to remove the ones that deserve it and keep the ones that are overlooked.",
        strengths=("Every pick has a readable reason on the Valuation page",
                   "Avoids the worst value traps: losses, heavy debt, collapsing prices",
                   "Spread over 20 companies and at least four sectors"),
        weaknesses=("Its pre-registered test failed (2012-2026): 15.1% a year, against 17.4% for simply holding every "
                    "S&P 500 stock it could choose from (docs/evaluations/four_strategies_2026_12.md)",
                    "Value can lag for a decade, as it did in the 2010s",
                    "Company accounts arrive weeks late and can mislead",
                    "Leaves out companies with negative equity, even good ones",
                    "Needs fresh verdicts every month"),
        suits="Recoveries and periods of rising interest rates, when investors care about price. It tends to lag when "
              "a few expensive growth companies lead the market.",
        in_practice="Quality-value is a standard style at fund managers; Greenblatt's 'magic formula' is the "
                    "best-known simple version.",
        references=("Greenblatt (2006), The Little Book That Beats the Market, Wiley",
                    "Asness, Frazzini and Pedersen (2019), Quality minus junk, Review of Accounting Studies 24(1)",
                    "Piotroski (2000), Value investing: the use of historical financial statement information, "
                    "Journal of Accounting Research 38"))

    @property
    def lookback(self):
        return 2

    def target_weights(self, prices):
        from src.service.quality_value import SIZE, pick
        from src.service.universe import INSTRUMENTS

        day = prices.index[-1].date()
        rows = self.store.latest_assessments() if self.store is not None else []
        age = (day - date.fromisoformat(rows[0]["as_of"])).days if rows else None
        if age is None or not 0 <= age <= self.MAX_AGE_DAYS:
            raise InsufficientHistory(
                f"quality_value needs valuation verdicts from the {self.MAX_AGE_DAYS} days before {day}; the newest "
                f"are from {rows[0]['as_of'] if rows else 'never'}. Run: python -m src.service valuation")
        members = {i.ticker for i in INSTRUMENTS if i.kind == "stock" and i.group == "S&P 500"} & set(prices.columns)
        rows = [r for r in rows if r["value_score"] is not None and r["ticker"] in members]
        names = pick({r["ticker"]: r["value_score"] for r in rows}, {r["ticker"]: r["metrics"] for r in rows},
                     {r["ticker"]: r["sector"] for r in rows})
        return pd.Series({t: 1 / SIZE if t in names else 0.0 for t in prices.columns})


class BlackLitterman(BuiltIn):
    """Equal weight tilted towards assets with strong momentum, by Black-Litterman's blend of views and risk.

    The neutral starting point is equal weight (there is no market-cap
    data, so not the market portfolio of the original method). Each
    asset's momentum over the window becomes a view on its return, held
    with less confidence the noisier the asset; the blended returns go into
    a long-only mean-variance optimisation, each asset at most the largest
    position.
    """

    name = "black_litterman"
    REBALANCE = "monthly"
    PARAMS = {
        "window": Param("Window (days)", 126, 42, 252,
                        help="The days of returns used for both the momentum views and the risk estimate. "
                             "Shorter reacts faster but is noisier.",
                        source="126 days (6 months): inside the 3-12 month momentum range of Jegadeesh and "
                               "Titman (1993); not tested here"),
        "ic": Param("View strength (information coefficient)", 0.05, 0.01, 0.20, integer=False,
                    help="How well momentum is assumed to predict returns: an asset one standard deviation "
                         "ahead on momentum is expected to beat neutral by this times its volatility a year. "
                         "Higher tilts further towards the winners; low values stay close to equal weight.",
                    source="0.05: a typical skilled signal in Grinold and Kahn (2000); not estimated here"),
        "max_weight": Param("Largest position", 0.40, 0.05, 1.0, integer=False,
                            help="No asset gets more than this. Optimisers concentrate easily; a cap keeps the "
                                 "result diversified.",
                            source="40%: the service's default risk limit; not tested evidence"),
    }
    ABOUT = About(
        principle="Plain mean-variance optimisation turns small errors in expected returns into extreme "
                  "portfolios. Black-Litterman starts from a neutral portfolio and moves away from it only as "
                  "far as the views, weighed by their confidence, justify.",
        strengths=("Stable, diversified weights from an optimiser that is otherwise fragile",
                   "Views and their confidence are explicit and auditable",
                   "The standard way institutions combine forecasts with a risk model"),
        weaknesses=("Only as good as its views: momentum views share momentum's crashes",
                    "Equal weight stands in for the market portfolio, which the method assumes",
                    "Several settings (confidence, risk aversion) are judgement, not estimates"),
        suits="Markets with persistent trends, where the momentum views are right. It does badly at sharp "
              "reversals, when the views point the wrong way.",
        in_practice="Goldman Sachs Asset Management, where it was developed, and many multi-asset and pension "
                    "fund allocators, with views from analysts or quantitative signals.",
        references=("Black and Litterman (1992), Global portfolio optimization, Financial Analysts Journal 48(5)",
                    "He and Litterman (1999), The intuition behind Black-Litterman model portfolios, Goldman "
                    "Sachs working paper",
                    "Idzorek (2005), A step-by-step guide to the Black-Litterman model",
                    "Grinold and Kahn (2000), Active portfolio management, 2nd edition (views from signals)"))
    CODE = """
# Black-Litterman: equal weight as the neutral portfolio, momentum views from the
# last {window} days (information coefficient {ic}), long-only, each asset at most {max_weight}.
def initialize(context):
    context.lookback = {window} + 1

def target_weights(context, data):
    return black_litterman(data.history(), days={window}, ic={ic}, max_weight={max_weight})
"""

    @property
    def lookback(self):
        return self.window + 1

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        weights = black_litterman(prices.iloc[-self.lookback:], days=self.window, ic=self.ic,
                                  max_weight=self.max_weight)
        return pd.Series(weights).reindex(prices.columns)


class StrategyBlend(BuiltIn):
    """Several strategies at once: the average of their weights, as if the money were split equally between them.

    Each included strategy runs with its default settings and the blend
    holds the average of their weights, which is the same as giving each
    an equal share of the money and rebalancing between them. Strategies
    built on different ideas (risk balance, relative momentum, trend)
    tend to fail at different times, so the blend is steadier than its
    parts.
    """

    name = "blend"
    REBALANCE = "monthly"
    PARTS = (("risk_parity", "Risk parity"), ("momentum", "Momentum"), ("vol_trend", "Volatility-scaled trend"),
             ("min_variance", "Minimum variance"), ("steady_core", "Steady Core"),
             ("multi_trend", "Multi-speed trend"))
    PARAMS = {
        "risk_parity": Param("Include risk parity", 1, 0, 1, switch=True,
                             help="Risk parity with its default settings: every asset contributes the same risk.",
                             source="On: the risk-balanced part of the blend"),
        "momentum": Param("Include momentum", 1, 0, 1, switch=True,
                          help="Momentum with its default settings: the three best six-month performers.",
                          source="On: the relative-strength part of the blend"),
        "vol_trend": Param("Include volatility-scaled trend", 1, 0, 1, switch=True,
                           help="Volatility-scaled trend with its default settings: assets in a 12-month uptrend, "
                                "sized by risk.",
                           source="On: the trend-following part of the blend"),
        "min_variance": Param("Include minimum variance", 0, 0, 1, switch=True,
                              help="Minimum variance with its default settings: the lowest-volatility mix. It "
                                   "overlaps with risk parity, so it adds less.",
                              source="Off: it largely repeats risk parity's bias to calm assets"),
        "steady_core": Param("Include Steady Core", 0, 0, 1, switch=True,
                             help="Steady Core with its default settings: volatility-managed SPY plus 20% gold. "
                                  "The portfolio must include SPY and GLD.",
                             source="Off: added for the test in docs/evaluations/core_trend.md"),
        "multi_trend": Param("Include multi-speed trend", 0, 0, 1, switch=True,
                             help="Multi-speed trend with its default settings: assets held by how many of their 1, "
                                  "3 and 12-month trends are up. It often holds a lot of cash.",
                             source="Off: added for the test in docs/evaluations/core_trend.md"),
    }
    ABOUT = About(
        principle="No single strategy works in every market, and strategies built on different ideas fail at "
                  "different times. Splitting the money between them diversifies across ideas, not only across "
                  "assets, without having to predict which one will work next.",
        strengths=("Usually steadier than any one strategy, with smaller drawdowns",
                   "No forecasting of which strategy will work: no extra parameters to fit",
                   "Each part stays readable; the blend is their simple average"),
        weaknesses=("Never as good as the best part in hindsight",
                    "Parts that hold similar assets add less diversification than they seem to",
                    "Equal shares ignore that some parts are riskier than others"),
        suits="Changing markets, where leadership rotates between trending, calm and turbulent periods. In a "
              "long, single regime one part alone would have done better.",
        in_practice="Multi-strategy and multi-factor funds, and pension funds allocating between managers; often "
                    "with risk-based rather than equal shares.",
        references=("DeMiguel, Garlappi and Uppal (2009), Optimal versus naive diversification, Review of "
                    "Financial Studies 22(5)",
                    "Asness, Moskowitz and Pedersen (2013), Value and momentum everywhere, Journal of Finance "
                    "68(3)",
                    "Timmermann (2006), Forecast combinations, Handbook of Economic Forecasting"))
    # Each part's rule for the editor, filled in with that part's own default settings.
    PART_CODE = {
        "risk_parity": "    parts.append(risk_parity(prices, days={window}))\n",
        "momentum": ("    scores = momentum(prices, days={window})\n"
                     "    winners = [a for a in top(scores, {k}) if scores[a] > 0]\n"
                     "    parts.append({{a: 1.0 / min({k}, len(data.assets)) for a in winners}})\n"),
        "vol_trend": ("    up = returns(prices, days={window}) > 0\n"
                      "    vol = volatility(prices, days={vol_days})\n"
                      "    trend = {{a: min({target_vol} / len(data.assets) / vol[a], {max_weight})\n"
                      "             for a in data.assets if up[a] and vol[a] > 0}}\n"
                      "    total = sum(trend.values())\n"
                      "    parts.append({{a: w / total for a, w in trend.items()}} if total > 1 else trend)\n"),
        "min_variance": "    parts.append(min_variance(prices, days={window}, max_weight={max_weight}))\n",
        "steady_core": ("    spy_vol = volatility(prices, days={vol_days})[\"SPY\"]\n"
                        "    invested = min(1.0, {target_vol} / spy_vol) if spy_vol > 0 else 1.0\n"
                        "    parts.append({{\"GLD\": {gold}, \"SPY\": (1 - {gold}) * invested}})\n"),
        "multi_trend": ("    vol = volatility(prices, days={vol_days})\n"
                        "    signs = {{a: 0 for a in data.assets}}\n"
                        "    for days in (21, 63, 252):\n"
                        "        r = returns(prices, days=days)\n"
                        "        for a in data.assets:\n"
                        "            signs[a] += 1 if r[a] > 0 else -1 if r[a] < 0 else 0\n"
                        "    share = {target_vol} / len(data.assets)\n"
                        "    speeds = {{a: min(signs[a] / 3 * share / vol[a], {max_weight})\n"
                        "              for a in data.assets if signs[a] > 0 and vol[a] > 0}}\n"
                        "    total = sum(speeds.values())\n"
                        "    parts.append({{a: w / total for a, w in speeds.items()}} if total > 1 else speeds)\n"),
    }

    def check(self):
        if not self.included():
            raise ValueError("blend: include at least one strategy")

    def included(self):
        return [name for name, _ in self.PARTS if self.params[name]]

    def parts(self):
        return [BUILT_IN[name]() for name in self.included()]

    @property
    def lookback(self):
        return max(part.lookback for part in self.parts())

    @property
    def needs_tickers(self):
        return tuple(sorted({t for part in self.parts() for t in getattr(part, "needs_tickers", ())}))

    def editor_code(self):
        names = ", ".join(label for name, label in self.PARTS if self.params[name]).lower()
        body = "".join(self.PART_CODE[part.name].format(**part.params) for part in self.parts())
        return (f"# Strategy blend: the average of the weights of {names},\n"
                f"# each with its default settings.\n"
                f"def initialize(context):\n    context.lookback = {self.lookback}\n\n"
                f"def target_weights(context, data):\n    prices = data.history()\n    parts = []\n{body}"
                f"    return {{a: sum(p.get(a, 0.0) for p in parts) / len(parts) for a in data.assets}}\n")

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        weights = [part.target_weights(prices).reindex(prices.columns).fillna(0.0) for part in self.parts()]
        return sum(weights) / len(weights)


INVERSE_FUND_RISKS = (
    "SH resets daily: over weeks of choppy markets it loses more than the S&P 500's fall would suggest",
    "A fee of about 0.9% a year, and a quick rebound after a switch loses on the way down and the way up")


class MarketHedge(BuiltIn):
    """The S&P 500 in an uptrend, an inverse S&P 500 fund in a downtrend: it can gain while the market falls.

    SPY is held while it trades above its moving average. Below it, the
    money moves to SH, a fund that returns the opposite of the S&P 500's
    daily move: the portfolio profits from a lasting decline instead of
    only stepping aside, without borrowing shares or a margin account.
    With a band, a price within that distance of the average counts as
    no clear trend and the money waits in cash. It holds one fund at a
    time, so its portfolio needs a largest-position limit of 100%.
    """

    name = "market_hedge"
    required_tickers = ("SH", "SPY")
    PARAMS = {
        "window": Param("Moving average (days)", 200, 20, 300,
                        help="SPY above this average is an uptrend, below it a downtrend. Longer: fewer false "
                             "switches, later turns. Shorter: quicker, more whipsaws.",
                        source="200 days: about Faber's ten-month average (2007)"),
        "band": Param("Neutral band", 0.0, 0.0, 0.10, integer=False,
                      help="Within this distance of the average (0.02 = 2%) the trend counts as unclear and the "
                           "money waits in cash, so small crossings do not flip the portfolio from long to short.",
                      source="0: Faber's plain rule. Bands against whipsaws are common practice; no level is "
                             "tested evidence"),
        "hedge": Param("Share hedged in a downtrend", 1.0, 0.0, 1.0, integer=False,
                       help="How much of the money goes to SH in a downtrend; the rest waits in cash. 0 makes it "
                            "a plain trend filter that steps aside.",
                       source="1: fully short the market in a downtrend; not tested evidence"),
    }
    ABOUT = About(
        principle="Trends in the stock market tend to persist for months, so the same rule that keeps a trend "
                  "follower out of a long decline can also bet on the decline continuing. Trend-following funds "
                  "go short in downtrends; an inverse fund does that with an ordinary purchase.",
        strengths=("Can make money in long bear markets such as 2008 and 2022, not only avoid losses",
                   "No borrowing or margin: SH is bought like any fund, and can lose at most what was put in",
                   "One readable rule, checked against one average"),
        weaknesses=INVERSE_FUND_RISKS + (
            "Whipsaws cost double: in a sideways market it is short at the lows and long at the highs",
            "A single fund: no diversification beyond the S&P 500"),
        suits="Long, persistent trends in either direction, such as 2008 or 2022. It does badly in sharp "
              "V-shaped recoveries (2020) and in sideways markets that cross the average often.",
        in_practice="Managed-futures (CTA) funds short stock index futures in downtrends; private investors use "
                    "inverse ETFs for the same exposure without a margin account.",
        references=("Faber (2007), A quantitative approach to tactical asset allocation, Journal of Wealth "
                    "Management 9(4)",
                    "Moskowitz, Ooi and Pedersen (2012), Time series momentum, Journal of Financial Economics "
                    "104(2)",
                    "Cheng and Madhavan (2009), The dynamics of leveraged and inverse exchange-traded funds, "
                    "Journal of Investment Management 7(4)"))
    CODE = """
# Market hedge: SPY while it is more than {band} above its {window}-day average;
# SH (the inverse S&P 500 fund), {hedge} of the money, while it is more than {band}
# below; cash in between.
def initialize(context):
    context.lookback = {window}

def target_weights(context, data):
    prices = data.history()
    price, average = prices["SPY"].iloc[-1], sma(prices, {window})["SPY"]
    if price > average * (1 + {band}):
        return {{"SPY": 1.0}}
    if price < average * (1 - {band}):
        return {{"SH": {hedge}}}
    return {{}}
"""

    @property
    def lookback(self):
        return self.window

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        weights = pd.Series(0.0, index=prices.columns)
        price, average = prices["SPY"].iloc[-1], prices["SPY"].rolling(self.window).mean().iloc[-1]
        if price > average * (1 + self.band):
            weights["SPY"] = 1.0
        elif price < average * (1 - self.band):
            weights["SH"] = self.hedge
        return weights


class DualMomentum(BuiltIn):
    """Antonacci's Global Equities Momentum: the stronger of US and world stocks while they beat T-bills.

    Relative momentum picks between US (SPY) and developed international
    (EFA) stocks by their return over the window. Absolute momentum then
    asks whether US stocks returned more than Treasury bills (BIL) over
    the same window; if not, the money goes to US bonds (AGG). It holds
    one fund at a time and is checked once a month, so its portfolio
    needs a largest-position limit of 100%. With multi-horizon scoring,
    each fund is scored by the average of its returns over the window and
    a half, a quarter and a twelfth of it, so the result depends less on
    one choice of lookback.
    """

    name = "dual_momentum"
    REBALANCE = "monthly"
    required_tickers = ("AGG", "BIL", "EFA", "SPY")
    PARAMS = {
        "window": Param("Lookback (days)", 252, 63, 252,
                        help="Returns over this period decide. Shorter reacts faster to turns but switches more "
                             "often on noise.",
                        source="252 days (12 months): Antonacci's lookback (2014)"),
        "multi_horizon": Param("Multi-horizon scoring", 0, 0, 1, switch=True,
                               help="Score by the average return over the full, half, quarter and twelfth of the "
                                    "lookback (12, 6, 3 and 1 months by default) instead of the full lookback only.",
                               source="Off: Antonacci's single lookback. Averaging lookbacks is a common way to "
                                      "lower the luck of one window; not tested evidence here"),
    }
    ABOUT = About(
        principle="Relative momentum (the asset that rose more keeps outperforming for a while) chooses between "
                  "US and international stocks; absolute momentum (an asset that beat cash tends to keep doing "
                  "so) decides whether to own stocks at all. Together they ride equity bull markets and sit in "
                  "bonds through long bear markets.",
        strengths=("Sat in bonds through most of the 2000-02 and 2008 bear markets in published tests",
                   "At most one trade a month, so low costs", "Widely published and easy to check"),
        weaknesses=("Holds one fund, so a wrong switch costs the whole portfolio",
                    "Late at turning points: it can sell near a bottom and buy back higher, as in 2018 and 2020",
                    "Results since the book (2014) have trailed its published backtest"),
        suits="Long trends and long bear markets. It does badly in sharp, quick sell-offs that recover "
              "within months.",
        in_practice="Popular with private investors and model-portfolio services; institutions use the same two "
                    "kinds of momentum across many more assets.",
        references=("Antonacci (2014), Dual Momentum Investing, McGraw-Hill",
                    "Jegadeesh and Titman (1993), Returns to buying winners and selling losers, Journal of "
                    "Finance 48(1)",
                    "Moskowitz, Ooi and Pedersen (2012), Time series momentum, Journal of Financial Economics "
                    "104(2)"))

    def horizons(self):
        if not self.multi_horizon:
            return (self.window,)
        return (self.window, self.window // 2, self.window // 4, self.window // 12)

    @property
    def lookback(self):
        return self.window + 1

    def editor_code(self):
        days = self.horizons()
        score = (f"returns(prices, days={days[0]})" if len(days) == 1 else
                 "(" + " + ".join(f"returns(prices, days={d})" for d in days) + f") / {len(days)}")
        return (f"# Dual momentum (Global Equities Momentum): if US stocks (SPY) scored more than\n"
                f"# T-bills (BIL), hold whichever of SPY and EFA scored more; otherwise US bonds (AGG).\n"
                f"def initialize(context):\n    context.lookback = {self.lookback}\n\n"
                f"def target_weights(context, data):\n    prices = data.history()\n    score = {score}\n"
                f"    if score[\"SPY\"] <= score[\"BIL\"]:\n        return {{\"AGG\": 1.0}}\n"
                f"    return {{\"SPY\": 1.0}} if score[\"SPY\"] >= score[\"EFA\"] else {{\"EFA\": 1.0}}\n")

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        days = self.horizons()
        parts = [prices.iloc[-1] / prices.iloc[-1 - d] - 1.0 for d in days]
        score = parts[0] if len(parts) == 1 else sum(parts[1:], parts[0]) / len(parts)
        weights = pd.Series(0.0, index=prices.columns)
        if score["SPY"] <= score["BIL"]:
            weights["AGG"] = 1.0
        else:
            weights["SPY" if score["SPY"] >= score["EFA"] else "EFA"] = 1.0
        return weights


class TrendHedge(BuiltIn):
    """The trend filter, but while the S&P 500 falls, the cash it leaves goes to an inverse S&P 500 fund.

    Every asset except SH gets an equal share, held while the asset
    trades above its moving average. The shares of assets below it are
    cash, as in the trend filter, unless SPY itself is below its average:
    then that cash goes to SH, which gains when the US market falls. The
    hedge setting scales how much of it does. The portfolio needs SPY and
    SH among its assets.
    """

    name = "trend_hedge"
    needs_tickers = ("SH", "SPY")
    PARAMS = {
        "window": Param("Moving average (days)", 200, 20, 300,
                        help="An asset is held while it trades above this average, and the market counts as "
                             "falling while SPY is below it. Longer: fewer false signals, later turns.",
                        source="200 days: about Faber's ten-month average (2007)"),
        "hedge": Param("Share of idle cash hedged", 1.0, 0.0, 1.0, integer=False,
                       help="How much of the cash left by assets in a downtrend goes to SH while SPY is also in a "
                            "downtrend. 0 makes it the plain trend filter.",
                       source="1: all of it; not tested evidence"),
    }
    ABOUT = About(
        principle="The trend filter steps out of falling assets. When the whole US market is falling as well, "
                  "the cash it leaves can bet on the decline continuing, through a fund that rises as the S&P "
                  "500 falls, instead of earning nothing.",
        strengths=("Keeps the trend filter's diversification across assets",
                   "Earns in long equity bear markets with money that would otherwise sit in cash",
                   "Hedges only while the market itself is falling, so not in an isolated sell-off of one asset"),
        weaknesses=INVERSE_FUND_RISKS + (
            "SH falls if the market rebounds before the averages turn, on top of the assets bought back late",
            "Shorting US stocks hedges equity holdings, not falling bonds or gold"),
        suits="Long bear markets in US stocks with a mix of assets, such as 2008 or 2022. It does badly in sharp "
              "V-shaped recoveries and in sideways markets.",
        in_practice="Tactical allocation funds that overlay a short index position when their trend signals turn "
                    "negative; trend-following funds do the same with futures.",
        references=("Faber (2007), A quantitative approach to tactical asset allocation, Journal of Wealth "
                    "Management 9(4)",
                    "Hurst, Ooi and Pedersen (2017), A century of evidence on trend-following investing, "
                    "Journal of Portfolio Management 44(1)",
                    "Cheng and Madhavan (2009), The dynamics of leveraged and inverse exchange-traded funds, "
                    "Journal of Investment Management 7(4)"))
    CODE = """
# Trend with hedge: an equal share of every asset except SH, held while the asset is
# above its {window}-day average. While SPY is below its own average, {hedge} of the
# cash left by the assets in a downtrend goes to SH (the inverse S&P 500 fund).
def initialize(context):
    context.lookback = {window}

def target_weights(context, data):
    prices = data.history()
    above = prices.iloc[-1] > sma(prices, {window})
    assets = [a for a in data.assets if a != "SH"]
    weights = {{a: 1.0 / len(assets) for a in assets if above[a]}}
    if not above["SPY"]:
        weights["SH"] = {hedge} * (1.0 - sum(weights.values()))
    return weights
"""

    @property
    def lookback(self):
        return self.window

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        above = prices.iloc[-1] > prices.rolling(self.window).mean().iloc[-1]
        assets = [a for a in prices.columns if a != "SH"]
        weights = pd.Series(0.0, index=prices.columns)
        for a in assets:
            if above[a]:
                weights[a] = 1.0 / len(assets)
        if not above["SPY"]:
            weights["SH"] = self.hedge * (1.0 - sum(weights[a] for a in assets))
        return weights


class MLRanker(BuiltIn):
    """A gradient-boosted model, retrained monthly on past prices only, holding the assets it expects to rise most.

    For every asset and day it measures six features: returns over 1, 3, 6
    and 12 months, 3-month volatility and the distance from the 200-day
    average. Each month it fits a gradient-boosted tree model (scikit-learn)
    that predicts the next month's return from them, using only months
    whose outcome was already known: the training data ends on the last
    session of the previous month, so the model never sees the future. It
    then holds, in equal shares, the best-predicted assets whose predicted
    return is positive; the rest stays in cash.
    """

    name = "ml_ranker"
    REBALANCE = "monthly"
    HORIZON = 21          # days ahead the model predicts
    FEATURE_DAYS = 252    # history behind the longest feature
    PARAMS = {
        "k": Param("Assets held", 3, 1, 20,
                   help="How many of the best-predicted assets are held. Fewer: more concentrated in the "
                        "model's view, so more exposed to its mistakes.",
                   source="3: as the momentum strategy, for comparison; not tested evidence"),
        "train_years": Param("Training history (years)", 3, 1, 5,
                             help="Years of past data each month's model learns from. Longer: more examples, "
                                  "but older market regimes weigh as much as recent ones.",
                             source="3 years: a common walk-forward window; not tested evidence"),
    }
    ABOUT = About(
        principle="Supervised machine learning: instead of a fixed rule, a model learns from past data how "
                  "momentum, volatility and trend related to the following month's return, and the relation "
                  "is re-learned every month as markets change. Tree ensembles can find non-linear patterns, "
                  "such as momentum mattering only when volatility is low.",
        strengths=("Walk-forward: every month's model is trained on earlier data only, so a backtest is "
                   "honestly out of sample", "Can combine signals in ways no hand-written rule does",
                   "Re-learns as markets change"),
        weaknesses=("Monthly returns are mostly noise: with few assets the model has few examples and "
                    "overfits easily", "A black box: its reasons for a pick cannot be read like a rule",
                    "Published machine-learning gains are largest in thousands of stocks, not a few ETFs"),
        suits="Many assets and long histories, where there is enough data to learn from. With a handful of "
              "ETFs its results are close to chance.",
        in_practice="Quantitative funds use gradient-boosted trees and neural networks on hundreds of features "
                    "across thousands of stocks, with careful cross-validation against overfitting.",
        references=("Gu, Kelly and Xiu (2020), Empirical asset pricing via machine learning, Review of "
                    "Financial Studies 33(5)",
                    "Friedman (2001), Greedy function approximation: a gradient boosting machine, Annals of "
                    "Statistics 29(5)",
                    "Lopez de Prado (2018), Advances in Financial Machine Learning, Wiley"))

    def __init__(self, **params):
        super().__init__(**params)
        self._models = {}  # one fitted model per (training cutoff, assets)

    @property
    def lookback(self):
        return self.FEATURE_DAYS + self.HORIZON + self.train_years * 252

    @staticmethod
    def features(prices: pd.DataFrame) -> pd.DataFrame:
        """Rows (date, asset), six feature columns."""
        daily = prices.pct_change()
        parts = {f"ret_{d}": prices / prices.shift(d) - 1.0 for d in (21, 63, 126, 252)}
        parts["vol_63"] = daily.rolling(63).std() * np.sqrt(252)
        parts["trend_200"] = prices / prices.rolling(200).mean() - 1.0
        return pd.concat({k: v.stack(future_stack=True) for k, v in parts.items()}, axis=1)

    def model(self, prices: pd.DataFrame):
        """The model fitted on data up to the last session before this month."""
        from sklearn.ensemble import HistGradientBoostingRegressor

        today = prices.index[-1]
        cutoff = prices.index[prices.index < today.to_period("M").start_time]
        cutoff = cutoff[-1] if len(cutoff) else prices.index[0]
        key = (cutoff, tuple(prices.columns))
        if key not in self._models:
            known = prices.loc[:cutoff].iloc[-self.lookback:]
            target = (known.shift(-self.HORIZON) / known - 1.0).stack(future_stack=True).rename("target")
            data = self.features(known).join(target).dropna()
            if len(data) < 100:
                raise InsufficientHistory(f"{self.name} has only {len(data)} training examples before {cutoff.date()}")
            fitted = HistGradientBoostingRegressor(max_iter=100, max_depth=3, learning_rate=0.05,
                                                   random_state=0)
            fitted.fit(data.drop(columns="target").to_numpy(), data["target"].to_numpy())
            self._models = {key: fitted}  # keep only the current month's
        return self._models[key]

    def predictions(self, prices: pd.DataFrame) -> pd.Series:
        """Predicted next-month return of every asset with complete features today."""
        _require(prices, self.lookback, self.name)
        today = self.features(prices.iloc[-self.FEATURE_DAYS - 1:]).loc[prices.index[-1]].dropna()
        if today.empty:
            return pd.Series(dtype=float)
        return pd.Series(self.model(prices).predict(today.to_numpy()), index=today.index)

    def target_weights(self, prices):
        predicted = self.predictions(prices)
        picks = predicted[predicted > 0].sort_values(ascending=False).head(self.k).index
        weights = pd.Series(0.0, index=prices.columns)
        weights[list(picks)] = 1.0 / self.k
        return weights


class ExponentiatedGradient(BuiltIn):
    """An online learner that shifts money, day by day, toward the assets that have been doing well.

    Helmbold et al.'s exponentiated gradient (1998): start equally weighted
    at the beginning of the window, then after each day multiply every
    asset's weight by exp(learning rate x its price change / the
    portfolio's), and rescale to 100%. Assets that beat the portfolio gain
    weight a little at a time. Replaying the last window from equal weights
    each day keeps the decision a fixed function of recent prices.
    """

    name = "exp_gradient"
    PARAMS = {
        "window": Param("Learning window (days)", 252, 21, 300,
                        help="Days the learner replays from equal weights. Longer: weights drift further from "
                             "equal toward long-run winners.",
                        source="252 days (one year); not tested evidence"),
        "eta": Param("Learning rate", 0.05, 0.0, 1.0, integer=False,
                     help="How strongly each day's result moves the weights. 0 stays at equal weight; high values "
                          "chase recent winners.",
                     source="0.05: the order used in Helmbold et al. (1998)'s experiments"),
    }
    ABOUT = About(
        principle="Online learning: the portfolio is updated after every day from that day's results alone, with "
                  "a guarantee that over time it does nearly as well as the best fixed mix chosen in hindsight. "
                  "It needs no model of the market and no training phase.",
        strengths=("Provable regret bound against the best constant-mix portfolio", "Simple, fast and fully "
                   "readable: one line of update rule", "Starts from equal weight, a strong baseline"),
        weaknesses=("The guarantee is relative to a constant mix, not to SPY", "Small learning rates stay close "
                    "to equal weight; large ones chase noise", "Ignores costs: it trades a little every day"),
        suits="Markets where some assets lead for long stretches. In choppy markets it stays near equal weight.",
        in_practice="Studied widely in online portfolio selection research; used as a building block in adaptive "
                    "allocation rather than on its own.",
        references=("Helmbold, Schapire, Singer and Warmuth (1998), On-line portfolio selection using "
                    "multiplicative updates, Mathematical Finance 8(4)",
                    "Li and Hoi (2014), Online portfolio selection: a survey, ACM Computing Surveys 46(3)"))
    CODE = """
# Exponentiated gradient: start equally weighted {window} days ago; after each day multiply
# every weight by exp({eta} x its price change / the portfolio's), then rescale to 100%.
def initialize(context):
    context.lookback = {window} + 1

def target_weights(context, data):
    prices = data.history()
    weights = {{a: 1.0 / len(data.assets) for a in data.assets}}
    for day in range(1, len(prices)):
        change = prices.iloc[day] / prices.iloc[day - 1]
        growth = sum(weights[a] * change[a] for a in data.assets)
        weights = {{a: weights[a] * math.exp({eta} * change[a] / growth) for a in data.assets}}
        total = sum(weights.values())
        weights = {{a: w / total for a, w in weights.items()}}
    return weights
"""

    @property
    def lookback(self):
        return self.window + 1

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        window = prices.iloc[-self.lookback:]
        assets = list(prices.columns)
        weights = {a: 1.0 / len(assets) for a in assets}
        for day in range(1, len(window)):
            change = window.iloc[day] / window.iloc[day - 1]
            growth = sum(weights[a] * change[a] for a in assets)
            weights = {a: weights[a] * math.exp(self.eta * change[a] / growth) for a in assets}
            total = sum(weights.values())
            weights = {a: w / total for a, w in weights.items()}
        return pd.Series(weights).reindex(prices.columns)


class StrategyBandit(BuiltIn):
    """A learner that follows the built-in strategies that have been working, with more money on those that did best.

    Hedge algorithm (Freund and Schapire, 1997) over six built-in strategies
    with default settings: equal weight, risk parity, momentum, trend
    filter, volatility-scaled trend and minimum variance. Over the window
    it simulates each one, rebalanced on the first session of every month,
    and gives it a share of the money proportional to exp(learning rate x
    its log growth). The portfolio holds the share-weighted mix of their
    current weights. A learning rate of 0 is an equal blend of all six.
    """

    name = "strategy_bandit"
    REBALANCE = "monthly"
    EXPERTS = ("equal_weight", "risk_parity", "momentum", "trend_filter", "vol_trend", "min_variance")
    PARAMS = {
        "window": Param("Scoring window (days)", 126, 21, 252,
                        help="How far back each strategy's results are scored. Shorter reacts faster to which "
                             "strategy works now, but follows luck more.",
                        source="126 days (6 months); not tested evidence"),
        "eta": Param("Learning rate", 10.0, 0.0, 50.0, integer=False,
                     help="How strongly results decide the shares. 0 is an equal blend; 10 gives a strategy that "
                          "grew 10% more about 2.7 times the share; high values follow the single best.",
                     source="10: moderate; not tested evidence"),
    }
    ABOUT = About(
        principle="A multi-armed bandit, or learning with expert advice: treat each strategy as an expert, and "
                  "shift trust toward the ones whose advice has paid recently. The Hedge algorithm guarantees "
                  "results close to the best expert in hindsight when one stays best.",
        strengths=("Picks up a regime in which one style keeps working", "Never bets everything on one "
                   "strategy unless the learning rate is very high", "Readable: the shares show whom it trusts"),
        weaknesses=("Strategies' leadership changes often, so it can follow last year's winner into its "
                    "slump", "Its guarantee assumes the best expert stays best", "Slow: it simulates six "
                    "strategies for every decision"),
        suits="Long regimes in which one style keeps working (trend in 2008, momentum in 2020-21). It does "
              "badly when leadership rotates quickly.",
        in_practice="Multi-strategy funds reallocate capital between strategies by recent risk-adjusted results; "
                    "bandit methods are used for the same problem in online advertising and recommendation.",
        references=("Freund and Schapire (1997), A decision-theoretic generalization of on-line learning and an "
                    "application to boosting, Journal of Computer and System Sciences 55(1)",
                    "Cesa-Bianchi and Lugosi (2006), Prediction, Learning, and Games, Cambridge University Press"))

    def __init__(self, **params):
        super().__init__(**params)
        self._experts = {name: BUILT_IN[name]() for name in self.EXPERTS}
        self._cache = {}  # (expert, date, assets) -> its weights decided that day

    @property
    def lookback(self):
        return max(e.lookback for e in self._experts.values()) + self.window + 1

    def expert_weights(self, name: str, prices: pd.DataFrame, day) -> pd.Series:
        key = (name, day, tuple(prices.columns))
        if key not in self._cache:
            self._cache[key] = self._experts[name].target_weights(prices.loc[:day]).reindex(prices.columns).fillna(0.0)
        return self._cache[key]

    def shares(self, prices: pd.DataFrame) -> pd.Series:
        """Each strategy's share of the money, from its log growth over the window."""
        _require(prices, self.lookback, self.name)
        days = prices.index[-self.window - 1:]
        daily = prices.loc[days].pct_change().iloc[1:]
        months = pd.Series(days[:-1], index=days[:-1]).groupby(days[:-1].to_period("M")).first()
        rebalance = sorted({days[0], *months.tolist()})
        growth = {}
        for name in self.EXPERTS:
            held = pd.DataFrame([self.expert_weights(name, prices, d) for d in rebalance], index=rebalance)
            held = held.reindex(days[:-1]).ffill()
            returns = (held.to_numpy() * daily.to_numpy()).sum(axis=1)
            growth[name] = float(np.log1p(returns).sum())
        scores = pd.Series(growth)
        raw = np.exp(self.eta * (scores - scores.max()))
        return raw / raw.sum()

    def target_weights(self, prices):
        shares = self.shares(prices)
        today = prices.index[-1]
        return sum(shares[name] * self.expert_weights(name, prices, today) for name in self.EXPERTS)


class RegimeSwitch(StrategyBandit):
    """Predicts which of six strategies will do best next month from market conditions, and holds that one.

    The six are Strategy Bandit's, with default settings. Conditions on a
    decision day come from the equal-weight mix of the assets: is it above
    its 200-day average (trend up or down), and is its 21-day volatility
    above its median over the training window (calm or wild)? Over the last
    `train_years`, each strategy is simulated with monthly rebalancing and
    its return in every month is recorded with that month's condition. The
    prediction for a strategy is its average return in past months with
    today's condition; the strategy with the highest prediction is held. With
    fewer than `min_months` past months in today's condition it holds an
    equal blend of the six. Pre-registered in
    docs/evaluations/regime_switch_2012_2026.md.
    """

    name = "regime_switch"
    REBALANCE = "monthly"
    CONDITIONS = ("up-calm", "up-wild", "down-calm", "down-wild")
    TREND_DAYS, VOL_DAYS = 200, 21
    PARAMS = {
        "train_years": Param("Training window (years)", 5, 3, 10,
                             help="How many past years the predictions learn from. Longer gives more months per "
                                  "condition but may mix different market eras.",
                             source="5 years: fixed in the pre-registration; not tested evidence"),
        "min_months": Param("Fewest months per condition", 6, 2, 24,
                            help="Past months needed in today's condition before trusting a prediction; with fewer "
                                 "it holds an equal blend of the six strategies.",
                            source="6: fixed in the pre-registration; not tested evidence"),
    }
    ABOUT = About(
        principle="Strategies take turns: trend following tends to win in long falls, risk-balanced portfolios in "
                  "calm markets, momentum in steady rises. If those patterns repeat, the current market condition "
                  "should predict which strategy does best next, and holding that one should beat any fixed choice.",
        strengths=("Every switch can be explained: one condition, one table of past averages", "Uses only "
                   "prices known on the day", "Reuses six well-understood strategies instead of a black box"),
        weaknesses=("Its pre-registered test failed (2012-2026, six ETFs): Sharpe 0.43 against 0.79 for SPY, and "
                    "no better than an equal blend of the six strategies (docs/evaluations/"
                    "regime_switch_2012_2026.md)",
                    "About 15 past months per condition: the averages are noisy", "Holds one strategy at a "
                    "time, so a wrong pick costs a whole month", "Conditions that were rare in the training "
                    "window (long bear markets) give the least reliable predictions"),
        suits="Markets whose conditions persist for months and in which the same strategies keep winning in the "
              "same conditions. It does badly when conditions flip quickly or the winners change.",
        in_practice="Regime-based allocation: multi-asset managers and risk-parity funds tilt between styles by "
                    "trend and volatility regimes, usually blending rather than switching outright.",
        references=("Ang and Bekaert (2002), International asset allocation with regime shifts, Review of "
                    "Financial Studies 15(4)",
                    "Hamilton (1989), A new approach to the economic analysis of nonstationary time series and "
                    "the business cycle, Econometrica 57(2)"))

    @property
    def lookback(self):
        return (max(e.lookback for e in self._experts.values()) + int(self.train_years) * 252
                + self.TREND_DAYS + 1)

    def _mix(self, prices: pd.DataFrame) -> pd.Series:
        """The equal-weight mix of the assets, rebalanced daily, as a price index."""
        return (1 + prices.pct_change().fillna(0.0).mean(axis=1)).cumprod()

    def condition_on(self, mix: pd.Series, vols: pd.Series, day, threshold: float) -> str:
        upto = mix.loc[:day]
        trend = "up" if upto.iloc[-1] >= upto.iloc[-self.TREND_DAYS:].mean() else "down"
        return f"{trend}-{'wild' if vols.loc[day] > threshold else 'calm'}"

    def table(self, prices: pd.DataFrame) -> Tuple[pd.DataFrame, str]:
        """Past months (condition and each strategy's return), and today's condition."""
        _require(prices, self.lookback, self.name)
        train = int(self.train_years) * 252
        days = prices.index[-train - 1:]
        mix = self._mix(prices)
        vols = mix.pct_change().rolling(self.VOL_DAYS).std()
        threshold = float(vols.loc[days].median())
        starts = pd.Series(days, index=days).groupby(days.to_period("M")).first().tolist()
        today = prices.index[-1]
        daily = prices.pct_change()
        rows = []
        for begin, end in zip(starts, starts[1:]):
            held = daily.loc[begin:end].iloc[1:]
            row = {"start": begin, "condition": self.condition_on(mix, vols, begin, threshold)}
            for name in self.EXPERTS:
                w = self.expert_weights(name, prices, begin)
                row[name] = float(np.prod(1 + held.fillna(0.0).to_numpy() @ w.to_numpy()) - 1)
            rows.append(row)
        return pd.DataFrame(rows), self.condition_on(mix, vols, today, threshold)

    def decide(self, prices: pd.DataFrame) -> dict:
        """Today's condition, each strategy's predicted return and the pick (None: the equal blend)."""
        past, now = self.table(prices)
        same = past[past["condition"] == now] if len(past) else past
        predicted = same[list(self.EXPERTS)].mean() if len(same) else pd.Series(dtype=float)
        pick = None if len(same) < self.min_months else str(predicted.idxmax())
        return {"condition": now, "months": int(len(same)), "predicted": predicted.to_dict(), "pick": pick}

    def target_weights(self, prices):
        pick = self.decide(prices)["pick"]
        today = prices.index[-1]
        if pick is None:
            return sum(self.expert_weights(n, prices, today) for n in self.EXPERTS) / len(self.EXPERTS)
        return self.expert_weights(pick, prices, today)


class MultiSpeedTrend(BuiltIn):
    """Trend at three speeds: each asset sized by how many of its 1, 3 and 12-month trends are up.

    The managed-futures way of following trends without betting on one
    horizon: an asset's trend strength is the average sign of its 1, 3 and
    12-month returns (+1 all up, -1 all down). Held only when positive, with
    a weight of strength x target volatility / number of assets / its own
    volatility, capped per asset, scaled down if over 100%. Long-only, the
    rest in cash.
    """

    name = "multi_trend"
    REBALANCE = "monthly"
    PARAMS = {
        "vol_days": Param("Volatility window (days)", 63, 20, 252,
                          help="The period over which each asset's volatility is measured for sizing. Shorter "
                               "adapts faster to calm and stress.",
                          source="63 days (3 months): a common estimation window; not tested evidence"),
        "target_vol": Param("Target volatility (annual)", 0.10, 0.02, 0.40, integer=False,
                            help="The risk aimed at per fully-trending asset. Higher holds more and risks more; "
                                 "capped at 100% invested.",
                            source="10%: about a balanced fund's risk; not tested evidence"),
        "max_weight": Param("Largest position", 0.40, 0.05, 1.0, integer=False,
                            help="No asset gets more than this, however calm it is.",
                            source="40%: the service's default risk limit; not tested evidence"),
    }
    ABOUT = About(
        principle="Trends persist at several horizons, but no single horizon works best every decade. Averaging "
                  "the signs of a fast (1-month), medium (3-month) and slow (12-month) trend gives a strength "
                  "between -1 and +1 that turns down gradually instead of all at once, and sizing by volatility "
                  "makes calm and wild assets carry similar risk.",
        strengths=("Diversified across speeds: less dependent on one lucky look-back", "Scales out of an asset "
                   "step by step as its trends break, instead of all at once", "Readable: every weight "
                   "follows from three returns and a volatility"),
        weaknesses=("Whipsaws in trendless markets like any trend rule", "The fast trend adds trading and "
                    "costs", "Long-only: cannot profit from downtrends as the funds do"),
        suits="Long trends in either direction across varied assets. It does badly in choppy markets and "
              "sharp V-shaped reversals.",
        in_practice="The standard design of managed-futures (CTA) programmes, which blend several trend speeds "
                    "across about a hundred futures markets, long and short.",
        references=("Hurst, Ooi and Pedersen (2017), A century of evidence on trend-following investing, "
                    "Journal of Portfolio Management 44(1)",
                    "Baltas and Kosowski (2013), Momentum strategies in futures markets and trend-following "
                    "funds, SSRN 1968996"))
    CODE = """
# Trend at three speeds: strength = average sign of the 21, 63 and 252-day returns; held when
# positive, sized strength x {target_vol} / number of assets / its {vol_days}-day volatility,
# at most {max_weight} each, scaled down if the total is over 100%. The rest stays in cash.
def initialize(context):
    context.lookback = max(253, {vol_days} + 1)

def target_weights(context, data):
    prices = data.history()
    vol = volatility(prices, days={vol_days})
    signs = {{a: 0 for a in data.assets}}
    for days in (21, 63, 252):
        r = returns(prices, days=days)
        for a in data.assets:
            signs[a] += 1 if r[a] > 0 else -1 if r[a] < 0 else 0
    share = {target_vol} / len(data.assets)
    weights = {{a: min(signs[a] / 3 * share / vol[a], {max_weight})
               for a in data.assets if signs[a] > 0 and vol[a] > 0}}
    total = sum(weights.values())
    if total > 1:
        weights = {{a: w / total for a, w in weights.items()}}
    return weights
"""

    @property
    def lookback(self):
        return max(253, self.vol_days + 1)

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        strength = signals.trend_strength(prices)
        vol = signals.volatility(prices, self.vol_days)
        held = (strength > 0) & (vol > 0)
        weights = pd.Series(0.0, index=prices.columns)
        weights[held] = np.minimum(strength[held] * self.target_vol / prices.shape[1] / vol[held], self.max_weight)
        total = weights.sum()
        return weights / total if total > 1 else weights


class CrossAssetCarry(BuiltIn):
    """Hold the assets that pay the most above cash: dividend and bond yields minus the T-bill rate.

    Carry is what an asset pays you to hold it if nothing else changes. For
    funds it is the past year's dividends or distributions over the price
    (a bond fund's running yield, a stock fund's dividend yield), minus the
    T-bill rate that cash would have earned. Equal shares in the `k` assets
    with the highest carry above `min_carry`; with none, cash.
    """

    name = "carry"
    REBALANCE = "monthly"
    uses_context = True    # needs dividends and the cash rate, not only prices
    needs_bars = False     # but not daily open/high/low bars
    PARAMS = {
        "k": Param("Assets held", 3, 1, 20,
                   help="How many of the highest-carry assets to hold. Fewer is more concentrated in the "
                        "highest payers.",
                   source="3: as the momentum strategy, for comparison; not tested evidence"),
        "min_carry": Param("Least carry to hold (annual)", 0.0, -0.05, 0.05, integer=False,
                           help="An asset is held only if it pays at least this much more than cash a year. "
                                "Higher holds fewer assets and more cash.",
                           source="0: hold only what pays more than cash; not tested evidence"),
    }
    ABOUT = About(
        principle="Assets that pay a high income relative to cash tend to earn that income and more, because "
                  "investors demand to be paid for the risks that come with it (a weak currency, a long bond's "
                  "rate risk, a cyclical company). Carry is one of the best-documented return sources across "
                  "asset classes.",
        strengths=("Uses information that is known for sure today (the income), not a forecast",
                   "Documented across currencies, bonds, equities and commodities",
                   "Low turnover: yields change slowly"),
        weaknesses=("Crashes when the risks it is paid for arrive: high-carry assets fall together in crises",
                    "This version covers fund income only: true currency and commodity carry need forward and "
                    "futures prices, which the service does not have", "When cash pays more than everything "
                    "(2023-24), it holds cash"),
        suits="Calm, range-bound markets where income accrues. It does badly in sudden risk-off episodes and "
              "when rates jump.",
        in_practice="Carry is a core factor at multi-asset hedge funds and in alternative risk-premia products, "
                    "traded long-short across about forty currencies, bond markets, equity indices and "
                    "commodities.",
        references=("Koijen, Moskowitz, Pedersen and Vrugt (2018), Carry, Journal of Financial Economics "
                    "127(2)",
                    "Asness, Moskowitz and Pedersen (2013), Value and momentum everywhere, Journal of Finance "
                    "68(3)"))

    lookback = 253

    def target_weights(self, prices, context=None):
        _require(prices, self.lookback, self.name)
        if context is None or context.history.dividends is None:
            raise ValueError("carry needs dividend data: run it in a portfolio, backtest or evaluation")
        history = context.history
        day = prices.index[-1]
        close = history.close.reindex(columns=prices.columns).loc[:day]
        paid = history.dividends.reindex(columns=prices.columns).loc[:day]
        rate = history.cash_rate.loc[:day].dropna() if history.cash_rate is not None else pd.Series(dtype=float)
        score = signals.carry(close, paid, float(rate.iloc[-1]) if len(rate) else 0.0)
        chosen = score[score > self.min_carry].nlargest(self.k).index
        weights = pd.Series(0.0, index=prices.columns)
        weights[chosen] = 1.0 / len(chosen) if len(chosen) else 0.0
        return weights


class MonthEndRebalancing(BuiltIn):
    """A stock/bond mix that leans against pension funds' month-end rebalancing.

    Large balanced funds rebalance to fixed stock/bond weights near each
    month-end. When stocks have beaten bonds during the month they must
    sell stocks and buy bonds, which weighs on stocks in the last days of
    the month (and the reverse after a bad month). Holds `stock_weight` in
    SPY and the rest in IEF; for the month's last `window` sessions, it
    moves `tilt` out of whichever side beat the other by more than
    `threshold` since the month began.
    """

    name = "month_end_flow"
    REBALANCE = "daily"   # it acts on specific days: rebalancing less often would miss them
    required_tickers = ("IEF", "SPY")
    PARAMS = {
        "stock_weight": Param("Usual stock share", 0.6, 0.2, 0.9, integer=False,
                              help="The share in SPY outside the month-end window; the rest is in IEF.",
                              source="60%: the classic balanced-fund mix whose rebalancing creates the flow"),
        "tilt": Param("Month-end shift", 0.3, 0.05, 0.6, integer=False,
                      help="How much moves from the side that outperformed to the other one in the window. "
                           "Larger bets more on the flow.",
                      source="0.3: a moderate bet; not tested evidence"),
        "threshold": Param("Outperformance that triggers it", 0.02, 0.0, 0.10, integer=False,
                           help="How far stocks must have beaten bonds (or the reverse) since the month began "
                                "before the shift is made. Higher trades only after big months.",
                           source="2%: a material gap; not tested evidence"),
        "window": Param("Month-end window (sessions)", 3, 1, 7,
                        help="The month's last sessions during which the shift is held.",
                        source="3: where the published effect concentrates; not tested evidence"),
    }
    ABOUT = About(
        principle="Pension and balanced funds hold trillions at fixed stock/bond weights and rebalance near "
                  "month-ends whatever the price, so after stocks beat bonds they must sell stocks. That "
                  "selling is forced and predictable, and it has been measured to push stock returns down in "
                  "the last days of such months.",
        strengths=("A flow with a mechanical cause, not a pattern found by searching data",
                   "Small, short bets around an ordinary 60/40 mix: the rest of the time it is a balanced "
                   "portfolio", "Easy to check: the trigger is one number per month"),
        weaknesses=("Trades about twice a month, so costs eat much of a small edge",
                    "Once published and widely known, such effects tend to shrink",
                    "Needs daily rebalancing and next-close fills (the service's default) to hit the right days"),
        suits="Months with large gaps between stock and bond returns. In quiet months it is simply a 60/40 "
              "portfolio.",
        in_practice="Banks' and hedge funds' trading desks forecast month-end pension rebalancing flows and "
                    "position ahead of them; it is a well-known calendar trade on Wall Street.",
        references=("Harvey, Mazzoleni and Melone (2025), The unintended consequences of rebalancing, "
                    "NBER working paper 33554",
                    "Etula, Rinne, Suominen and Vaittinen (2020), Dash for cash: monthly market impact of "
                    "institutional liquidity needs, Review of Financial Studies 33(1)"))

    @property
    def lookback(self):
        return 30

    def check(self):
        if not self.tilt <= self.stock_weight <= 1 - self.tilt:
            raise ValueError(f"{self.name}: the shift ({self.tilt}) must fit inside the usual stock share "
                             f"({self.stock_weight}) and the bond share ({1 - self.stock_weight:.2f})")

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        stocks = self.stock_weight
        held_on = signals.return_day(prices.index[-1].date())
        if signals.sessions_left_in_month(held_on) < self.window:
            mtd = signals.month_to_date(prices[["SPY", "IEF"]])
            gap = mtd["SPY"] - mtd["IEF"]
            if gap > self.threshold:
                stocks -= self.tilt   # funds will sell stocks: hold fewer
            elif gap < -self.threshold:
                stocks += self.tilt   # funds will buy stocks: hold more
        return pd.Series({"IEF": 1.0 - stocks, "SPY": stocks}).reindex(prices.columns).fillna(0.0)


class TurnOfMonth(BuiltIn):
    """Invested only around the turn of each month, when stock returns have historically concentrated.

    Equal shares in the chosen assets for the last `before` sessions of each
    month and the first `after` of the next; cash (earning the T-bill rate)
    the rest of the time. Salaries, pension contributions and fund inflows
    arriving at month-starts have been linked to the effect.
    """

    name = "turn_of_month"
    REBALANCE = "daily"   # it acts on specific days: rebalancing less often would miss them
    PARAMS = {
        "before": Param("Sessions before month-end", 1, 0, 3,
                        help="How many of the month's last sessions to be invested.",
                        source="1: the window in Lakonishok and Smidt (1988)"),
        "after": Param("Sessions after month-start", 3, 1, 5,
                       help="How many of the new month's first sessions to be invested.",
                       source="3: the window in Lakonishok and Smidt (1988)"),
    }
    ABOUT = About(
        principle="A large share of the stock market's long-run return has arrived in the few days around "
                  "each month's turn, linked to regular cash flows (salaries, pension contributions, fund "
                  "inflows) that are invested then. Being in the market only then captures much of the return "
                  "with a fraction of the time at risk.",
        strengths=("Out of the market about four days in five: far less exposure to crashes",
                   "Cash earns interest the rest of the time", "One of the longest-documented calendar effects"),
        weaknesses=("Trades twice a month: costs can take most of the edge",
                    "Misses the rest of the market's return, so it trails buy-and-hold in strong years",
                    "Needs daily rebalancing and next-close fills (the service's default) to hit the right days"),
        suits="Markets whose returns cluster around month-turns. It lags in steady bull markets that rise "
              "every day.",
        in_practice="A known calendar effect that trading desks and some systematic funds overlay on equity "
                    "exposure, usually with futures to keep costs low.",
        references=("Lakonishok and Smidt (1988), Are seasonal anomalies real? A ninety-year perspective, "
                    "Review of Financial Studies 1(4)",
                    "McConnell and Xu (2008), Equity returns at the turn of the month, Financial Analysts "
                    "Journal 64(2)"))
    lookback = 2

    def target_weights(self, prices):
        _require(prices, self.lookback, self.name)
        invested = signals.in_turn_of_month(signals.return_day(prices.index[-1].date()), self.before, self.after)
        return pd.Series(1.0 / prices.shape[1] if invested else 0.0, index=prices.columns)


BUILT_IN: Dict[str, type] = {
    cls.name: cls
    for cls in (EqualWeight, RiskParity, Momentum, TrendFilter, InverseVolatility, MovingAverageCrossover,
                HierarchicalRiskParity, MinimumVariance, ShortTermReversal, StockRanker, VolatilityScaledTrend,
                VolatilityManaged, BlackLitterman, StrategyBlend, MarketHedge, DualMomentum, TrendHedge,
                MLRanker, ExponentiatedGradient, StrategyBandit, RegimeSwitch, SteadyCore, QualityValue,
                MultiSpeedTrend, CrossAssetCarry,
                MonthEndRebalancing, TurnOfMonth)
}
# Named variants with fixed settings. A strategy's code is "<name>_base" for its
# default settings and "<name>_adv" for its advanced variant; momentum_top3 is an
# older name that existing portfolios still use.
ALIASES: Dict[str, Tuple[str, dict]] = {
    "momentum_top3": ("momentum", {"k": 3, "window": 126}),
    "market_hedge_adv": ("market_hedge", {"band": 0.02}),
    "dual_momentum_adv": ("dual_momentum", {"multi_horizon": 1}),
}
STRATEGIES: Dict[str, Strategy] = {name: cls() for name, cls in BUILT_IN.items()}  # with default settings
_LEARNED: Optional[Dict[str, Strategy]] = None
_LEARNED_VARIANTS: Dict[Tuple[str, str], Strategy] = {}  # one loaded network per (agent, settings)


def learned_strategies() -> Dict[str, Strategy]:
    """Trained agents whose model files are present, with default settings (loaded on first use)."""
    global _LEARNED
    if _LEARNED is None:
        from src.service import ppo_strategy
        from src.service.muzero_strategy import MuZeroEnsemble, MuZeroStrategy, MuZeroV2, available_seeds, has_model

        _LEARNED = {"muzero": MuZeroStrategy()} if has_model() else {}
        if len(available_seeds()) > 1:
            _LEARNED["muzero_ensemble"] = MuZeroEnsemble()
        if MuZeroV2.available_years():
            _LEARNED["muzero_v2"] = MuZeroV2()
        if ppo_strategy.has_model():
            _LEARNED["ppo"] = ppo_strategy.PPOStrategy()
    return _LEARNED


def learned_with(name: str, params: dict) -> Strategy:
    """A trained agent with these settings, checked; the same object for the same settings,
    so its network is loaded once however many days or runs use it."""
    default = learned_strategies()[name]
    checked = type(default)(**params).params if params else default.params
    if checked == default.params:
        return default
    key = (name, repr(sorted(checked.items())))
    if key not in _LEARNED_VARIANTS:
        _LEARNED_VARIANTS[key] = type(default)(**checked)
    return _LEARNED_VARIANTS[key]


def all_strategies() -> Dict[str, Strategy]:
    """Every strategy a portfolio can name, the learned agent first."""
    return {**learned_strategies(), **STRATEGIES}


def _strip_base(name: str) -> str:
    """equal_weight_base -> equal_weight: a strategy's code for its default settings."""
    base = name.removesuffix("_base")
    return base if base != name and (base in BUILT_IN or base in learned_strategies()) else name


def canonical_name(name: str) -> str:
    """The catalogue name behind a code or alias (momentum_top3 -> momentum, risk_parity_base -> risk_parity)."""
    name = _strip_base(name)
    return ALIASES[name][0] if name in ALIASES else name


# What the app shows; the names above stay the identifiers stored with portfolios.
TITLES: Dict[str, str] = {
    "equal_weight": "Equal Weight", "risk_parity": "Risk Parity", "momentum": "Momentum",
    "momentum_top3": "Momentum (Top 3)", "trend_filter": "Trend Filter", "inverse_volatility": "Inverse Volatility",
    "ma_crossover": "Moving-Average Crossover", "hrp": "Hierarchical Risk Parity", "min_variance": "Minimum Variance",
    "reversal": "Short-Term Reversal", "stock_ranker": "Stock Ranker", "vol_trend": "Volatility-Scaled Trend",
    "vol_managed": "Volatility-Managed", "black_litterman": "Black-Litterman", "blend": "Strategy Blend",
    "market_hedge": "Market Hedge", "market_hedge_adv": "Market Hedge (Advanced)", "dual_momentum": "Dual Momentum",
    "dual_momentum_adv": "Dual Momentum (Advanced)", "trend_hedge": "Trend with Hedge",
    "muzero": "MuZero Agent", "ppo": "PPO Agent",
    "ml_ranker": "ML Ranker", "exp_gradient": "Exponentiated Gradient", "strategy_bandit": "Strategy Bandit",
    "regime_switch": "Market-Conditions Switcher", "steady_core": "Steady Core",
    "quality_value": "Quality Value (S&P 500)", "muzero_ensemble": "MuZero Advanced",
    "muzero_v2": "MuZero Version Two",
    "multi_trend": "Multi-Speed Trend", "carry": "Cross-Asset Carry", "month_end_flow": "Month-End Rebalancing Flow",
    "turn_of_month": "Turn of the Month",
}

# The family each strategy belongs to, for grouping in the app.
CATEGORIES: Dict[str, str] = {
    "equal_weight": "Benchmark",
    "risk_parity": "Risk-based allocation", "inverse_volatility": "Risk-based allocation",
    "hrp": "Risk-based allocation", "min_variance": "Risk-based allocation", "vol_managed": "Risk-based allocation",
    "momentum": "Momentum", "dual_momentum": "Momentum",
    "trend_filter": "Trend following", "ma_crossover": "Trend following", "vol_trend": "Trend following",
    "multi_trend": "Trend following",
    "carry": "Carry",
    "month_end_flow": "Calendar and flows", "turn_of_month": "Calendar and flows",
    "market_hedge": "Hedging", "trend_hedge": "Hedging",
    "reversal": "Mean reversion",
    "stock_ranker": "Factor", "quality_value": "Factor",
    "black_litterman": "Bayesian allocation",
    "blend": "Multi-strategy", "steady_core": "Multi-strategy",
    "muzero": "Machine learning", "muzero_ensemble": "Machine learning",
    "muzero_v2": "Machine learning", "ppo": "Machine learning",
    "ml_ranker": "Machine learning",
    "exp_gradient": "Machine learning",
    "strategy_bandit": "Machine learning", "regime_switch": "Machine learning",
}


def title(name: str) -> str:
    """The display name of a strategy ("risk_parity" -> "Risk Parity")."""
    return TITLES.get(name, name)


def code_of(name: str) -> str:
    """The code the app shows under a strategy's title: "<name>_base" for its default
    settings, the variant's own name for a variant ("risk_parity" -> "risk_parity_base")."""
    return name if name in ALIASES else f"{name}_base"


def describe(strategy: Strategy) -> dict:
    """Name, plain-language description, settings and lookback, for the API."""
    doc = (type(strategy).__doc__ or "").strip()
    summary, _, details = doc.partition("\n\n")
    spec = getattr(strategy, "PARAMS", {})
    return {"name": strategy.name, "title": title(strategy.name), "strategy_code": code_of(strategy.name),
            "category": CATEGORIES.get(strategy.name, "Other"),
            "variants": [{"name": a, "title": title(a), "params": fixed}
                         for a, (target, fixed) in ALIASES.items() if target == strategy.name],
            "summary": " ".join(summary.split()),
            "details": " ".join(details.split()), "params": strategy.params, "lookback_days": strategy.lookback,
            "param_spec": [p.spec(k) for k, p in spec.items()],
            "code": strategy.editor_code(),
            "kind": getattr(strategy, "kind", "built-in"),
            "recommended_rebalance": getattr(strategy, "REBALANCE", "daily"),
            "about": asdict(strategy.ABOUT) if getattr(strategy, "ABOUT", None) else None,
            "model": getattr(strategy, "model_info", None),  # a trained agent: what was trained, on what
            "required_tickers": list(getattr(strategy, "required_tickers", ())),
            "needs_tickers": list(getattr(strategy, "needs_tickers", ()))}


def get_strategy(name: str, store=None, params: Optional[dict] = None) -> Strategy:
    """A strategy by name with its settings: built-in or the learned agent (settings
    checked against its PARAMS), or a saved code strategy "user:<name>@<version>"
    (no settings)."""
    from src.service.code_strategy import CodeStrategy, parse_reference

    params = dict(params or {})
    name = _strip_base(name)
    if name in ALIASES:
        name, fixed = ALIASES[name]
        params = {**fixed, **params}
    if name in BUILT_IN:
        strategy = BUILT_IN[name](**params)
        if hasattr(strategy, "store"):
            strategy.store = store
        return strategy
    if name in learned_strategies():
        return learned_with(name, params)
    if params:
        raise ValueError(f"{name} takes no settings, got {sorted(params)}")
    parsed = parse_reference(name)
    if parsed and store is not None:
        saved = store.code_strategy(*parsed)
        if saved is not None:
            return CodeStrategy(parsed[0], parsed[1], saved["code"], saved["lookback"])
    raise ValueError(f"Unknown strategy {name!r}; built-in: {sorted(all_strategies())}, "
                     "or a saved strategy as user:<name>@<version>")
