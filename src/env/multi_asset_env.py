"""
Multi-asset daily allocation environment.

Instead of choosing raw weights (a continuous action), the agent picks one
of a small menu of portfolios each day:

    0           all cash
    1           equal weight across every asset
    2 .. N+1    100% in one asset (one action per asset)
    N+2         the portfolio optimiser's allocation, re-solved every
                `rebalance_every` days from the previous `optimizer_lookback`
                days of returns (risk parity by default)

A discrete menu keeps MuZero's tree search small and makes every action
easy to interpret, at the cost of excluding most possible weightings.

Accounting matches the single-asset environment: the observation ends the
day before the return it is paid on, costs follow src/env/costs.py, and
the end of an episode is reported as truncated. Unlike a single position,
portfolio weights drift as prices move, so turnover is measured from the
drifted weights, not from yesterday's targets.
"""

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from configs.base_config import config
from src.env.costs import CostModel, drifted_weights
from src.env.rewards import DifferentialSharpeRatio
from src.portfolio.constraints import PortfolioConstraints
from src.portfolio.methods.risk_parity import RiskParityOptimizer
from src.portfolio.portfolio import Portfolio, PortfolioOptimizerProtocol

NON_FEATURE_COLUMNS = ("date", "tic", "log_return")


class MultiAssetTradingEnv(gym.Env):
    """
    df: long-format panel (one row per date and ticker) with date, tic,
    log_return and feature columns, as written by
    `python3 -m src.pipeline.processor --dataset multi_asset`.

    Observation: (lookback, n_assets * n_features + n_assets). For each of
    the previous `lookback` days, every asset's features, followed by the
    current portfolio weights (repeated on every row).
    """

    metadata = {"render_modes": ["human"]}

    def __init__(self, df, use_dsr=None, optimizer: PortfolioOptimizerProtocol = None,
                 constraints: PortfolioConstraints = None, rebalance_every: int = 20,
                 lookback_window: int = 60, window_size: int = None,
                 cost_model: CostModel = None, risk_free_annual=None):
        """
        Args:
            df: Long-format panel (see class docstring).
            use_dsr: Use the Differential Sharpe reward. Default: config.
            optimizer: Optimiser behind the last action. Default: risk parity.
            constraints: Weight constraints for the optimiser (long-only).
            rebalance_every: Days between optimiser solves.
            lookback_window: Days of returns the optimiser sees.
            window_size: Random training windows of this many days.
            cost_model: Trading costs. Default: config.TRANSACTION_FEE only.
            risk_free_annual: Optional array, one rate per DATE, lagged.
        """
        super().__init__()
        if window_size is not None and window_size <= 0:
            raise ValueError("window_size must be a positive integer.")

        self.window_size = window_size
        self.tickers = sorted(df["tic"].unique())
        self.n_assets = len(self.tickers)
        self.lookback = config.LOOKBACK_WINDOW

        self.feature_cols = [c for c in df.columns if c not in NON_FEATURE_COLUMNS]
        self.n_features = len(self.feature_cols)
        if self.n_features == 0:
            raise ValueError("No feature columns found.")

        self.dates = sorted(df["date"].unique())
        self.n_dates = len(self.dates)
        if self.n_dates <= self.lookback:
            raise ValueError("The panel must contain more dates than the lookback window.")

        wide = {c: df.pivot(index="date", columns="tic", values=c)[self.tickers] for c in self.feature_cols}
        self.panel = np.stack([wide[c].to_numpy() for c in self.feature_cols], axis=-1).astype(np.float32)
        self.raw_returns = df.pivot(index="date", columns="tic", values="log_return")[self.tickers].to_numpy()
        if np.isnan(self.panel).any() or np.isnan(self.raw_returns).any():
            raise ValueError("Missing values after pivoting: every ticker needs every date.")
        self._simple_returns = np.expm1(self.raw_returns)

        self.cost_model = cost_model or CostModel(fee_rate=config.TRANSACTION_FEE)
        self._risk_free = (np.zeros(self.n_dates) if risk_free_annual is None
                           else np.asarray(risk_free_annual, dtype=np.float64))
        if self._risk_free.shape != (self.n_dates,):
            raise ValueError("risk_free_annual needs one value per date.")

        self.action_templates = self._build_static_templates()
        self.action_space = spaces.Discrete(self.n_actions)
        self.observation_space = spaces.Box(
            low=-np.inf, high=np.inf,
            shape=(self.lookback, self.n_assets * self.n_features + self.n_assets),
            dtype=np.float32,
        )

        self.use_dsr = config.USE_DSR_REWARD if use_dsr is None else use_dsr
        self.dsr = DifferentialSharpeRatio(
            eta=config.DSR_ETA, warmup_steps=config.DSR_WARMUP_STEPS, clip=config.DSR_CLIP,
        )
        self.portfolio = Portfolio(
            n_assets=self.n_assets,
            optimizer=optimizer or RiskParityOptimizer(),
            constraints=constraints or PortfolioConstraints(),
            rebalance_every=rebalance_every,
            lookback=lookback_window,
        )

        self._window_start, self._window_end = self.lookback, self.n_dates
        self._reset_state()

    # Actions
    def _build_static_templates(self):
        templates = [np.zeros(self.n_assets), np.full(self.n_assets, 1.0 / self.n_assets)]
        for i in range(self.n_assets):
            weights = np.zeros(self.n_assets)
            weights[i] = 1.0
            templates.append(weights)
        return templates

    @property
    def n_actions(self):
        return len(self.action_templates) + 1

    @property
    def action_names(self):
        return ["Cash", "EqualWeight"] + [f"All-{t}" for t in self.tickers] + ["Optimizer"]

    def _get_action_weights(self, action, t):
        if action < len(self.action_templates):
            return self.action_templates[action]
        # The optimiser sees returns strictly before day t.
        return np.asarray(self.portfolio.propose_weights(t, self.raw_returns), dtype=np.float64)

    def _target_from_action(self, action, t):
        action = int(action)
        if not self.action_space.contains(action):
            raise ValueError(f"Invalid action: {action}")
        return self._get_action_weights(action, t)

    # Episode control
    def _reset_state(self):
        self.current_step = self._window_start
        self.current_weights = np.zeros(self.n_assets)
        self.portfolio_value = config.INITIAL_CAPITAL
        self.portfolio_history = [config.INITIAL_CAPITAL]

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        if self.window_size is not None:
            max_start = self.n_dates - self.window_size
            if max_start < self.lookback:
                raise ValueError("window_size is longer than the data allows.")
            self._window_start = int(self.np_random.integers(self.lookback, max_start + 1))
            self._window_end = self._window_start + self.window_size
        else:
            self._window_start, self._window_end = self.lookback, self.n_dates
        self._reset_state()
        self.dsr.reset()
        self.portfolio.reset()
        return self._get_observation(), {}

    def step(self, action):
        if self.current_step >= self._window_end:
            raise RuntimeError("Episode has ended. Call reset() before taking another step.")
        t = self.current_step
        target = self._target_from_action(action, t)
        net_return, parts = self.cost_model.step_log_return(
            weights=target, asset_simple_returns=self._simple_returns[t],
            previous_weights=self.current_weights, rf_annual=self._risk_free[t],
        )

        self.portfolio_value *= np.exp(net_return)
        self.portfolio_history.append(self.portfolio_value)
        self.portfolio.commit(target)
        # Fees are paid out of every holding in proportion, so weights drift
        # with the pre-fee growth of the portfolio.
        growth = parts["gross"] + parts["cash"] - parts["borrow"]
        self.current_weights = drifted_weights(target, self._simple_returns[t], growth)

        reward = self.dsr.step(net_return) if self.use_dsr else net_return
        self.current_step += 1
        truncated = self.current_step >= self._window_end
        info = {
            "portfolio_value": self.portfolio_value,
            "net_return": net_return,
            "weights": target,
            "turnover": parts["turnover"],
            "transaction_cost": parts["trade_cost"],
        }
        return self._get_observation(), float(reward), False, truncated, info

    def observation_at(self, step, weights):
        """Observation for a decision at `step` while holding `weights`.

        Rows [step - lookback, step) of every asset's features, then the
        weights repeated on every row. Lets a replay buffer store (step,
        weights) instead of whole windows.
        """
        window = self.panel[step - self.lookback:step]
        features = window.reshape(self.lookback, self.n_assets * self.n_features)
        held = np.tile(np.asarray(weights, dtype=np.float32), (self.lookback, 1))
        return np.concatenate([features, held], axis=1)

    def _get_observation(self):
        return self.observation_at(self.current_step, self.current_weights)

    def render(self):
        print(f"Step: {self.current_step}, Weights: {np.round(self.current_weights, 3)}, "
              f"Portfolio Value: {self.portfolio_value:.2f}")


class MultiAssetWeightsEnv(MultiAssetTradingEnv):
    """The same market and accounting, but the agent chooses the weights.

    Action: n_assets + 1 numbers in [-1, 1] (one per asset, then cash).
    They are scores, turned into long-only weights that sum to 1 by
    softmax(ACTION_SHARPNESS * action); the cash share is not invested.
    With sharpness 5, an action of +1 against -1 elsewhere puts about
    99.98% in one place, so every portfolio on the menu is reachable,
    and everything in between.
    """

    ACTION_SHARPNESS = 5.0

    def __init__(self, df, **kwargs):
        super().__init__(df, **kwargs)
        self.action_space = spaces.Box(low=-1.0, high=1.0, shape=(self.n_assets + 1,), dtype=np.float32)

    @property
    def action_names(self):
        return list(self.tickers) + ["Cash"]

    def weights_from_action(self, action):
        scores = self.ACTION_SHARPNESS * np.clip(np.asarray(action, dtype=np.float64), -1.0, 1.0)
        if scores.shape != (self.n_assets + 1,):
            raise ValueError(f"Expected {self.n_assets + 1} action values, got shape {scores.shape}")
        exp = np.exp(scores - scores.max())
        return (exp / exp.sum())[:-1]

    def _target_from_action(self, action, t):
        return self.weights_from_action(action)
