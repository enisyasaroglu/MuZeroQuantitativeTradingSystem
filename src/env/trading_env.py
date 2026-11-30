"""
Single-asset daily trading environment.

The agent chooses Short, Neutral (cash) or Long once per day. Timing: the
observation for a decision ends with yesterday's row, and the action earns
today's return, which models a market-on-close order placed after
yesterday's close and held for one day.
"""

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from configs.base_config import config
from src.env.costs import CostModel
from src.env.rewards import DifferentialSharpeRatio

NON_FEATURE_COLUMNS = ("date", "tic", "log_return")


class StockTradingEnv(gym.Env):
    """
    Action space: 0 Short, 1 Neutral (cash), 2 Long.

    Observation: the previous `config.LOOKBACK_WINDOW` rows of every
    feature column (all columns except date, tic and log_return), plus the
    current position as an extra column.

    Accounting: the position is rebalanced daily to exactly -1, 0 or +1
    times the portfolio value. A long earns the asset's log return, cash
    earns nothing (or the risk-free rate under a cost model that pays cash
    interest), and a short earns log(2 - exp(r)). Trading costs follow
    `cost_model` (src/env/costs.py); the default charges
    config.TRANSACTION_FEE per unit of position change, as in every
    reported result.

    Reward: the net log return, or the Differential Sharpe Ratio when
    use_dsr is True.

    Episodes: with window_size set, reset() samples a random window of that
    many trading days (training). Without it, an episode is the whole frame
    in order (evaluation). Either way the end of an episode is a time
    limit, so step() reports it as truncated, never as terminated.

    Risk halt: if max_drawdown or max_daily_loss is breached, the agent is
    held in cash for the rest of the episode. Both default to 1.0, which
    disables the halt.
    """

    metadata = {"render_modes": ["human"]}

    def __init__(self, df, mode="train", use_dsr=None, window_size=None,
                 max_drawdown=None, max_daily_loss=None,
                 cost_model: CostModel = None, risk_free_annual=None):
        """
        Args:
            df: Processed frame with date, log_return and feature columns.
            mode: Kept for backward compatibility; not used.
            use_dsr: Use the Differential Sharpe reward. Default: config.
            window_size: Random training windows of this many days.
            max_drawdown, max_daily_loss: Risk-halt thresholds in (0, 1].
            cost_model: Trading cost model. Default: fee only.
            risk_free_annual: Optional array, one annual risk-free rate per
                row of df, already lagged so it is known at decision time.
                Used only when the cost model pays cash interest.
        """
        super().__init__()

        max_drawdown = config.MAX_DRAWDOWN if max_drawdown is None else max_drawdown
        max_daily_loss = config.MAX_DAILY_LOSS if max_daily_loss is None else max_daily_loss

        if df is None or df.empty:
            raise ValueError("Input dataframe cannot be empty.")
        if not 0 < max_drawdown <= 1:
            raise ValueError("max_drawdown must be in (0, 1].")
        if not 0 < max_daily_loss <= 1:
            raise ValueError("max_daily_loss must be in (0, 1].")
        if window_size is not None and (
            not isinstance(window_size, int) or isinstance(window_size, bool) or window_size <= 0
        ):
            raise ValueError("window_size must be a positive integer.")
        if "log_return" not in df.columns:
            raise ValueError("Dataframe must contain a 'log_return' column.")

        self.df = df.reset_index(drop=True)
        self.mode = mode
        self.window_size = window_size
        self.max_drawdown = float(max_drawdown)
        self.max_daily_loss = float(max_daily_loss)

        self.feature_cols = [c for c in self.df.columns if c not in NON_FEATURE_COLUMNS]
        if not self.feature_cols:
            raise ValueError("No observation features found in dataframe.")
        self.n_features = len(self.feature_cols)
        self.lookback = config.LOOKBACK_WINDOW

        if len(self.df) <= self.lookback:
            raise ValueError("Dataset must contain more rows than the lookback window.")
        if window_size is not None and window_size > len(self.df) - self.lookback:
            raise ValueError("Dataset does not contain enough trading steps for the requested window_size.")

        # NumPy copies: indexing a DataFrame on every step is slow.
        self._features = self.df[self.feature_cols].to_numpy(dtype=np.float32)
        self._log_returns = self.df["log_return"].to_numpy(dtype=np.float64)

        self.cost_model = cost_model or CostModel(fee_rate=config.TRANSACTION_FEE)
        if risk_free_annual is None:
            self._risk_free = np.zeros(len(self.df))
        else:
            self._risk_free = np.asarray(risk_free_annual, dtype=np.float64)
            if self._risk_free.shape != (len(self.df),) or not np.all(np.isfinite(self._risk_free)):
                raise ValueError("risk_free_annual must be a finite array with one value per row.")

        self.action_space = spaces.Discrete(3)
        self.observation_space = spaces.Box(
            low=-np.inf, high=np.inf, shape=(self.lookback, self.n_features + 1), dtype=np.float32,
        )

        self.use_dsr = config.USE_DSR_REWARD if use_dsr is None else use_dsr
        self.dsr = DifferentialSharpeRatio(
            eta=config.DSR_ETA, warmup_steps=config.DSR_WARMUP_STEPS, clip=config.DSR_CLIP,
        )

        self._window_start = self.lookback
        self._window_end = len(self.df)
        self._reset_state()

    def _reset_state(self):
        self.current_step = self._window_start
        self.current_action = 1
        self.portfolio_value = config.INITIAL_CAPITAL
        self.portfolio_history = [self.portfolio_value]
        self.peak_portfolio_value = self.portfolio_value
        self.risk_halted = False

    def reset(self, seed=None, options=None):
        """Start an episode: a random window (training) or the whole frame."""
        super().reset(seed=seed)
        if self.window_size is not None:
            max_start = len(self.df) - self.window_size
            self._window_start = int(self.np_random.integers(self.lookback, max_start + 1))
            self._window_end = self._window_start + self.window_size
        else:
            self._window_start = self.lookback
            self._window_end = len(self.df)
        self._reset_state()
        self.dsr.reset()
        return self._get_observation(), {}

    def step(self, action):
        """Hold the chosen position for one day and earn that day's return."""
        if self.current_step >= self._window_end:
            raise RuntimeError("Episode has ended. Call reset() before taking another step.")
        action = int(action)
        if not self.action_space.contains(action):
            raise ValueError(f"Invalid action: {action}")
        if self.risk_halted:
            action = 1

        log_return = self._log_returns[self.current_step]
        if not np.isfinite(log_return):
            raise ValueError(f"Invalid log return at index {self.current_step}.")

        position = action - 1
        old_position = self.current_action - 1
        net_return, parts = self.cost_model.step_log_return(
            weights=[position],
            asset_simple_returns=[np.expm1(log_return)],
            previous_weights=[old_position],
            rf_annual=self._risk_free[self.current_step],
        )

        self.portfolio_value *= np.exp(net_return)
        self.portfolio_history.append(self.portfolio_value)
        self.peak_portfolio_value = max(self.peak_portfolio_value, self.portfolio_value)
        drawdown = 1.0 - self.portfolio_value / self.peak_portfolio_value
        daily_loss = max(0.0, -np.expm1(net_return))
        if drawdown >= self.max_drawdown or daily_loss >= self.max_daily_loss:
            self.risk_halted = True  # applies from the next step

        reward = self.dsr.step(net_return) if self.use_dsr else net_return

        self.current_action = action
        self.current_step += 1
        truncated = self.current_step >= self._window_end

        info = {
            "portfolio_value": self.portfolio_value,
            "net_return": net_return,
            "gross_return": float(np.log(max(1.0 + parts["gross"], 0.01))),
            "transaction_cost": parts["trade_cost"],
            "cash_interest": parts["cash"],
            "borrow_cost": parts["borrow"],
            "drawdown": drawdown,
            "daily_loss": daily_loss,
            "risk_halted": self.risk_halted,
            "position": position,
        }
        return self._get_observation(), reward, False, truncated, info

    def observation_at(self, step: int, position: int) -> np.ndarray:
        """Observation for a decision that will earn row `step`'s return.

        Rows [step - lookback, step) of the features, plus `position`
        (-1, 0 or +1) as an extra column. Used by the environment itself
        and by the paper trader, so both see identical inputs.
        """
        if not self.lookback <= step <= len(self.df):
            raise IndexError(f"step {step} outside [{self.lookback}, {len(self.df)}]")
        window = self._features[step - self.lookback:step]
        column = np.full((self.lookback, 1), position, dtype=np.float32)
        return np.concatenate([window, column], axis=1)

    def _get_observation(self):
        return self.observation_at(self.current_step, self.current_action - 1)

    def render(self):
        names = {-1: "Short", 0: "Neutral", 1: "Long"}
        print(
            f"Step: {self.current_step} | Position: {names[self.current_action - 1]} | "
            f"Portfolio: {self.portfolio_value:.2f} | "
            f"Drawdown: {1 - self.portfolio_value / self.peak_portfolio_value:.2%} | "
            f"Risk Halted: {self.risk_halted}"
        )
