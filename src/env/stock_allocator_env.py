"""
MuZero as an allocator over the stock ranker.

MuZero cannot pick among about a hundred stocks directly: the tree search
grows with the number of actions, and the observation would change every
time the universe did. Instead the stock ranker (src/service/strategies.py,
StockRanker) chooses the candidates and MuZero chooses how much to hold,
from a small menu:

    0  cash
    1  half: the top 10, half the money (each 5%), half in cash
    2  top 5   (each 20%)
    3  top 10  (each 10%)
    4  top 20  (each 5%)

A slot with no eligible stock stays in cash, as in the ranker itself.

The ranker's picks are refreshed monthly, on the first decision of each
month (the service's `rebalance_frequency: monthly` rule, applied to the
decision day's close). Re-ranking daily turned the portfolio over about 56
times a year and fees took most of the return. Between refreshes the
holdings drift with prices and nothing is traded, unless MuZero picks a
different menu item: then it trades at once to that item on the current
month's picks.

The observation describes the market, not individual stocks, so it has the
same shape whatever the universe: for each of the previous `lookback` days,
MARKET_FEATURES (computed by `market_features`, z-scored with the training
split's mean and standard deviation), then the fraction of money currently
invested, repeated on every row.

Timing and accounting match the other environments: the decision at day t
uses prices up to the close of day t-1, is paid day t's return, costs follow
src/env/costs.py, weights drift with prices between decisions, and the end
of an episode is reported as truncated.

Input: a wide frame of adjusted closes (a `date` column plus one column per
ticker) and an `in_split` column. Rows with in_split = 0 are warm-up history
before the split begins: they feed the ranker and the features, but no
decision is made on them, so a validation or test split never trades on a
day from another split.
"""

import math

import gymnasium as gym
import numpy as np
import pandas as pd
from gymnasium import spaces

from configs.base_config import config
from src.env.costs import CostModel, drifted_weights

MENU = (("Cash", 0, 0.0), ("Half top 10", 10, 0.5), ("Top 5", 5, 1.0), ("Top 10", 10, 1.0), ("Top 20", 20, 1.0))
MAX_PICKS = max(k for _, k, _ in MENU)
MARKET_FEATURES = ("ret_1", "ret_21", "ret_63", "ret_252", "vol_21", "vol_63", "drawdown_252",
                   "breadth_200", "dispersion_21")
NON_PRICE_COLUMNS = ("date", "in_split")
TRADING_DAYS = 252
EPSILON = 1e-8


def menu_weights(action: int, picks, n_assets: int) -> np.ndarray:
    """Weights over the assets for one menu action, given the ranker's picks best first
    (column positions; fewer than k picks leave the empty slots in cash)."""
    _, k, invested = MENU[action]
    weights = np.zeros(n_assets)
    if k:
        chosen = list(picks)[:k]
        weights[chosen] = invested / min(k, n_assets)
    return weights


def market_features(prices: pd.DataFrame) -> pd.DataFrame:
    """One row of market-wide features per day, from adjusted closes (missing before a listing).

    The market is the equal-weight average of the universe's daily returns.
    breadth_200: share of stocks above their 200-day average (the share the
    ranker may hold); dispersion_21: cross-sectional spread of 21-day
    returns. Each row uses that day's close and earlier only.
    """
    daily = prices.pct_change(fill_method=None)
    market = daily.mean(axis=1, skipna=True).fillna(0.0)
    level = np.log1p(market).cumsum()
    above = (prices > prices.rolling(200, min_periods=200).mean()).where(prices.notna())
    listed = prices.notna().sum(axis=1).replace(0, np.nan)
    out = pd.DataFrame(index=prices.index)
    out["ret_1"] = level.diff(1)
    out["ret_21"] = level.diff(21)
    out["ret_63"] = level.diff(63)
    out["ret_252"] = level.diff(252)
    out["vol_21"] = market.rolling(21).std() * math.sqrt(TRADING_DAYS)
    out["vol_63"] = market.rolling(63).std() * math.sqrt(TRADING_DAYS)
    out["drawdown_252"] = level - level.rolling(252, min_periods=1).max()
    out["breadth_200"] = above.sum(axis=1) / listed
    out["dispersion_21"] = (prices / prices.shift(21) - 1.0).std(axis=1)
    return out[list(MARKET_FEATURES)]


def feature_stats(features: pd.DataFrame) -> dict:
    """Mean and standard deviation of each feature, for z-scoring with the training split's values."""
    return {"mean": features.mean().to_dict(), "std": features.std().to_dict()}


def normalise(features: pd.DataFrame, stats: dict) -> pd.DataFrame:
    mean, std = pd.Series(stats["mean"]), pd.Series(stats["std"])
    return (features - mean[features.columns]) / (std[features.columns] + EPSILON)


def ranked_picks(prices: pd.DataFrame, ranker, max_picks: int = MAX_PICKS) -> np.ndarray:
    """For each day, the column positions of the ranker's best `max_picks` stocks at that close
    (-1 where fewer qualify or the history is too short)."""
    picks = np.full((len(prices), max_picks), -1, dtype=np.int64)
    position = {ticker: i for i, ticker in enumerate(prices.columns)}
    for t in range(ranker.lookback - 1, len(prices)):
        window = prices.iloc[t + 1 - ranker.lookback:t + 1]
        best = ranker.scores(window).index[:max_picks]
        picks[t, :len(best)] = [position[ticker] for ticker in best]
    return picks


class StockAllocatorEnv(gym.Env):
    """MuZero picks one of MENU each day; the ranker picks the stocks (see module docstring)."""

    metadata = {"render_modes": ["human"]}

    def __init__(self, df, window_size: int = None, cost_model: CostModel = None, risk_free_annual=None,
                 stats: dict = None, ranker=None, use_dsr=None):
        super().__init__()
        from src.service.strategies import StockRanker

        if window_size is not None and window_size <= 0:
            raise ValueError("window_size must be a positive integer.")
        if use_dsr:
            raise ValueError("The stock allocator is trained on net log returns only.")
        frame = df.copy()
        frame["date"] = pd.to_datetime(frame["date"])
        frame = frame.sort_values("date").set_index("date")
        in_split = frame.pop("in_split").to_numpy().astype(bool)
        prices = frame.astype(float)
        self.tickers = list(prices.columns)
        self.n_assets = len(self.tickers)
        self.lookback = config.LOOKBACK_WINDOW
        self.window_size = window_size
        self.ranker = ranker or StockRanker()

        features = market_features(prices)
        self.stats = stats or feature_stats(features[in_split])
        self.feature_cols = list(MARKET_FEATURES)
        self.features = normalise(features, self.stats).to_numpy(dtype=np.float32)
        self.picks = ranked_picks(prices, self.ranker)
        self._simple_returns = prices.pct_change(fill_method=None).fillna(0.0).to_numpy()
        self.dates = prices.index

        # A decision at t sees feature rows [t - lookback, t) and the ranker's
        # picks at t-1: all must be complete, and t must be in the split.
        missing = np.concatenate([[0], np.cumsum(np.isnan(self.features).any(axis=1))])
        days = np.arange(len(prices))
        ready = (days >= self.lookback) & (days >= self.ranker.lookback)
        ready[ready] &= (missing[days[ready]] - missing[days[ready] - self.lookback]) == 0
        decision_days = np.flatnonzero(in_split & ready)
        if len(decision_days) == 0:
            raise ValueError("No decision days: the split needs warm-up rows before it (in_split = 0).")
        self._first, self._last = int(decision_days[0]), int(decision_days[-1]) + 1
        if not in_split[self._first:self._last].all():
            raise ValueError("The split's rows must be contiguous.")

        self.cost_model = cost_model or CostModel(fee_rate=config.TRANSACTION_FEE)
        self._risk_free = (np.zeros(len(prices)) if risk_free_annual is None
                           else np.asarray(risk_free_annual, dtype=np.float64))
        self.action_space = spaces.Discrete(len(MENU))
        self.observation_space = spaces.Box(low=-np.inf, high=np.inf,
                                            shape=(self.lookback, len(MARKET_FEATURES) + 1), dtype=np.float32)
        self._window_start, self._window_end = self._first, self._last
        self._reset_state()

    @property
    def action_names(self):
        return [name for name, _, _ in MENU]

    def weights_for(self, action: int, t: int, picks_from: int = None) -> np.ndarray:
        """Target weights for an action decided before day t, on the ranker's picks at the
        close of day `picks_from` (default t-1, the decision day)."""
        if not self.action_space.contains(int(action)):
            raise ValueError(f"Invalid action: {action}")
        picks = self.picks[t - 1 if picks_from is None else picks_from]
        return menu_weights(int(action), picks[picks >= 0], self.n_assets)

    def is_refresh(self, t: int) -> bool:
        """Whether the decision before day t is the first of its month (decision day: t-1)."""
        day, previous = self.dates[t - 1], self.dates[t - 2]
        return (day.year, day.month) != (previous.year, previous.month)

    def _target(self, action: int, t: int) -> np.ndarray:
        if t == self._window_start or self.is_refresh(t):
            self._picks_from = t - 1
        elif int(action) == self._last_action:
            return self.current_weights  # hold: let the weights drift, trade nothing
        self._last_action = int(action)
        return self.weights_for(action, t, self._picks_from)

    def _reset_state(self):
        self.current_step = self._window_start
        self._picks_from, self._last_action = self._window_start - 1, None
        self.current_weights = np.zeros(self.n_assets)
        self.portfolio_value = config.INITIAL_CAPITAL
        self.portfolio_history = [config.INITIAL_CAPITAL]

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        if self.window_size is not None:
            max_start = self._last - self.window_size
            if max_start < self._first:
                raise ValueError("window_size is longer than the split allows.")
            self._window_start = int(self.np_random.integers(self._first, max_start + 1))
            self._window_end = self._window_start + self.window_size
        else:
            self._window_start, self._window_end = self._first, self._last
        self._reset_state()
        return self._get_observation(), {}

    def step(self, action):
        if self.current_step >= self._window_end:
            raise RuntimeError("Episode has ended. Call reset() before taking another step.")
        t = self.current_step
        target = self._target(action, t)
        net_return, parts = self.cost_model.step_log_return(
            weights=target, asset_simple_returns=self._simple_returns[t],
            previous_weights=self.current_weights, rf_annual=self._risk_free[t])
        self.portfolio_value *= np.exp(net_return)
        self.portfolio_history.append(self.portfolio_value)
        growth = parts["gross"] + parts["cash"] - parts["borrow"]
        self.current_weights = drifted_weights(target, self._simple_returns[t], growth)
        self.current_step += 1
        truncated = self.current_step >= self._window_end
        info = {"portfolio_value": self.portfolio_value, "net_return": net_return, "weights": target,
                "turnover": parts["turnover"], "transaction_cost": parts["trade_cost"]}
        return self._get_observation(), float(net_return), False, truncated, info

    def observation_at(self, step: int, invested: float) -> np.ndarray:
        """Rows [step - lookback, step) of the market features, then the invested fraction."""
        window = self.features[step - self.lookback:step]
        held = np.full((self.lookback, 1), invested, dtype=np.float32)
        return np.concatenate([window, held], axis=1)

    def _get_observation(self):
        return self.observation_at(self.current_step, float(self.current_weights.sum()))

    def render(self):
        print(f"Step: {self.current_step}, invested: {self.current_weights.sum():.2f}, "
              f"value: {self.portfolio_value:.2f}")
