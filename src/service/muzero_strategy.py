"""
The trained multi-asset MuZero agent as a service strategy.

Each day after the close it rebuilds the observation the agent was trained
on, runs its tree search (temperature 0, no exploration noise, so the same
inputs always give the same decision) and turns the chosen action into
target weights. The risk engine then treats those weights like any other
strategy's.

Features are built exactly as in training (src/pipeline/processor.py):
fully adjusted daily bars (Yahoo's auto-adjust: open, high and low scaled
by adjusted close / close), log returns, the same technical indicators,
then z-scored with each asset's training-split mean and standard
deviation, which are saved in the model's config. Indicators are computed
on the last FEATURE_ROWS days only, so a decision depends on a fixed
window of data whether it is made live, in a backfill or in a backtest.

Actions (MultiAssetTradingEnv): 0 cash, 1 equal weight, 2..7 all in one
ETF (in alphabetical order), 8 risk parity on the last 60 days' returns.
In training the risk-parity weights were re-solved every 20 days; here
they are re-solved on each day the action is chosen.

The model only knows the six ETFs it was trained on, and its training
data ends on 2021-03-12. It showed no edge over equal weight in the
pre-registered evaluation (docs/results/); it is traded to see how it
behaves live, not because it is expected to make money.
"""

import json
import os
from datetime import date
from typing import Optional

import numpy as np
import pandas as pd

from configs.base_config import config as research_config
from src.portfolio.constraints import PortfolioConstraints
from src.portfolio.methods.risk_parity import RiskParityOptimizer
from src.portfolio.portfolio import Portfolio
from src.service.exchange_calendar import previous_session
from src.service.market_data import PriceHistory
from src.service.strategies import About, BuiltIn, InsufficientHistory, Param, StrategyContext

# One folder per training seed (seed_1, seed_2, ...), each with muzero.pth and config.json.
MODEL_DIR = os.environ.get("TRADING_MUZERO_MODEL", os.path.join("models", "muzero_multi_asset"))
FEATURE_ROWS = 250  # days of bars the indicators are computed on
OPTIMIZER_LOOKBACK = 60  # days of returns behind the risk-parity action, as in training
EPSILON = 1e-8


def _flat(model_dir: str) -> bool:
    """The layout before seed folders: one model, config.json and muzero.pth at the root."""
    return os.path.exists(os.path.join(model_dir, "config.json"))


def seed_dir(seed: int, model_dir: str = MODEL_DIR) -> str:
    return model_dir if _flat(model_dir) else os.path.join(model_dir, f"seed_{seed}")


def available_seeds(model_dir: str = MODEL_DIR) -> list:
    if not os.path.isdir(model_dir):
        return []
    if _flat(model_dir):
        return [1]  # a single model is traded as seed 1
    found = [int(name[5:]) for name in os.listdir(model_dir)
             if name.startswith("seed_") and name[5:].isdigit()
             and os.path.exists(os.path.join(model_dir, name, "config.json"))]
    return sorted(found)


def has_model(model_dir: str = MODEL_DIR) -> bool:
    return 1 in available_seeds(model_dir)


class MuZeroStrategy(BuiltIn):
    """MuZero: plans with a learned model of the market and picks one of nine portfolios.

    Every day it encodes the last 60 days of indicators for the six ETFs
    plus its current holdings, searches imagined futures with its learned
    dynamics model (150 by default; 0 takes the network's own choice), and
    picks cash, equal weight, one ETF, or risk parity. It showed no edge
    over equal weight, and its search adds nothing measurable; treat it as
    an experiment.
    """

    name = "muzero"
    kind = "learned"
    uses_context = True
    PARAMS = {
        "seed": Param("Training seed", 1, 1, 3,
                      help="Which of the three training runs to trade. They differ only in their random seed, "
                           "so the spread between them shows how much of a result is luck of training.",
                      source="seed 1: the best validation Sharpe at baseline costs (docs/results)"),
        "simulations": Param("Search simulations", 150, 0, 400,
                             help="Imagined futures searched before each decision. 0 skips the search and takes "
                                  "the network's own first choice: comparing the two shows what planning adds.",
                             source="150: the setting the models were trained with"),
    }
    ABOUT = About(
        principle="Model-based reinforcement learning: the agent learns its own model of how its inputs and "
                  "rewards evolve, then plans by searching possible futures (Monte Carlo tree search) before "
                  "each decision. The idea mastered Go, chess and Atari without being told the rules.",
        strengths=("Shows a complete research pipeline: leakage-controlled data, pre-registration, several "
                   "seeds and a held-out test", "Can in principle learn non-linear patterns no fixed rule "
                   "describes"),
        weaknesses=("Planning helps most when your actions change what happens next; a small trader's orders "
                    "do not move prices, so the search plans over a noisy learned price model",
                    "Out of sample, the search made no detectable difference: seed 2 picks risk parity every "
                    "day with or without it, seed 3's network alone always holds cash, and seed 1's Sharpe "
                    "moved from 0.39 to 0.40 (docs/evaluations/muzero_search_2023_2026)",
                    "Two of three training seeds collapsed to a single fixed portfolio, so results depend on "
                    "the luck of training far more than on planning",
                    "No readable rule, hours of training per configuration, and its training data ends in "
                    "March 2021",
                    "Out of sample (Nov 2023 to Nov 2026) its Sharpe over cash was 0.40, against 0.95 for equal "
                    "weight and 1.11 for SPY (docs/evaluations)"),
        suits="Unknown: the pre-registered evaluation found no edge over simple baselines in any period.",
        in_practice="Reinforcement learning is used in trading mainly for order execution and market making, "
                    "where actions move prices or inventory; daily asset allocation is usually done with "
                    "forecasts plus optimisation instead.",
        references=("Schrittwieser et al. (2020), Mastering Atari, Go, chess and shogi by planning with a "
                    "learned model, Nature 588",
                    "docs/preregistration.md and docs/results/ in this repository"))

    def __init__(self, model_dir: str = MODEL_DIR, **params):
        super().__init__(**params)
        if self.seed not in available_seeds(model_dir):
            raise ValueError(f"muzero: no trained model for seed {self.seed} in {model_dir}; "
                             f"available: {available_seeds(model_dir)}")
        self.model_dir = seed_dir(self.seed, model_dir)
        with open(os.path.join(self.model_dir, "config.json"), encoding="utf-8") as handle:
            saved = json.load(handle)
        self._saved = saved
        self.feature_cols = list(saved["feature_cols"])
        self.stats = saved["normalisation_stats"]["per_ticker"]
        self.required_tickers = tuple(sorted(self.stats))
        self.window = research_config.LOOKBACK_WINDOW
        self.lookback = FEATURE_ROWS + 1
        self.action_names = (["Cash", "EqualWeight"] + [f"All-{t}" for t in self.required_tickers]
                             + ["RiskParity"])
        train_end = next(iter(self.stats.values()))["train_end"][:10]
        # What the model is, as opposed to its settings (self.params).
        self.model_info = {"model": os.path.basename(model_dir), "episodes": saved.get("episode"),
                           "trained_with_simulations": saved["num_simulations"],
                           "trained_until": train_end, "assets": list(self.required_tickers)}
        # Training ended at train_end and the seed was chosen on the validation
        # split, which ended on 2023-10-30 (docs/results); later data is unseen.
        self.out_of_sample_from = "2023-10-31"
        self._agent = None

    def editor_code(self):
        return None  # a trained network has no rule to show as code

    # ---------- model ----------

    def _load_agent(self):
        """Load the network once, on first use (torch is slow to import)."""
        if self._agent is None:
            from dataclasses import fields

            import torch

            from configs.muzero_config import MuZeroConfig
            from src.agents.muzero.muzero_agent import MuZeroAgent

            known = {f.name for f in fields(MuZeroConfig)}
            cfg = MuZeroConfig(**{**{k: v for k, v in self._saved.items() if k in known},
                                  "num_simulations": self.simulations})
            n_assets = len(self.required_tickers)
            agent = MuZeroAgent(cfg, (self.window, n_assets * len(self.feature_cols) + n_assets))
            state = torch.load(os.path.join(self.model_dir, "muzero.pth"), map_location="cpu", weights_only=True)
            agent.network.load_state_dict(state)
            agent.network.eval()
            self._agent = agent
        return self._agent

    # ---------- observation ----------

    def asset_features(self, history: PriceHistory, ticker: str) -> pd.DataFrame:
        """One asset's normalised features, one row per day (date index)."""
        from src.pipeline.processor import DataProcessor

        if history.bars is None:
            raise InsufficientHistory("muzero needs daily bars (open, high, low, volume); none were loaded")
        rows = slice(-self.lookback, None)
        adjusted = history.adjusted[ticker].iloc[rows]
        factor = adjusted / history.close[ticker].iloc[rows]
        frame = pd.DataFrame({
            "date": adjusted.index,
            "open": (history.bars["open"][ticker].iloc[rows] * factor).to_numpy(),
            "high": (history.bars["high"][ticker].iloc[rows] * factor).to_numpy(),
            "low": (history.bars["low"][ticker].iloc[rows] * factor).to_numpy(),
            "close": adjusted.to_numpy(),
            "volume": history.bars["volume"][ticker].iloc[rows].to_numpy(),
        })
        if frame.isna().any().any():
            missing = frame.loc[frame.isna().any(axis=1), "date"].dt.date.astype(str).tolist()
            raise InsufficientHistory(f"muzero: missing daily bars for {ticker} on {missing[:5]}")

        processor = DataProcessor()
        frame = processor.add_technical_indicators(processor.add_log_returns(frame))
        stats = self.stats[ticker]
        mean, std = stats["mean"], stats["std"]
        out = pd.DataFrame(index=pd.DatetimeIndex(frame["date"]))
        for col in self.feature_cols:
            if col == "log_return_norm":
                values = (frame["log_return"] - mean["log_return"]) / (std["log_return"] + EPSILON)
            else:
                values = (frame[col] - mean[col]) / (std[col] + EPSILON)
            out[col] = values.to_numpy()
        return out

    def observation(self, history: PriceHistory, holdings: pd.Series) -> np.ndarray:
        """(60, 6 x features + 6): each day's features per asset, then current weights."""
        features = [self.asset_features(history, t) for t in self.required_tickers]
        if any(len(f) < self.window for f in features):
            raise InsufficientHistory(f"muzero needs {self.lookback} days of bars to compute "
                                      f"{self.window} days of indicators")
        window = np.stack([f.iloc[-self.window:].to_numpy() for f in features], axis=1)  # (days, assets, features)
        panel = window.reshape(self.window, -1)
        held = holdings.reindex(list(self.required_tickers)).fillna(0.0).to_numpy()
        return np.concatenate([panel, np.tile(held, (self.window, 1))], axis=1).astype(np.float32)

    # ---------- decision ----------

    def action_weights(self, action: int, adjusted: pd.DataFrame) -> np.ndarray:
        n = len(self.required_tickers)
        if action == 0:
            return np.zeros(n)
        if action == 1:
            return np.full(n, 1.0 / n)
        if 2 <= action < 2 + n:
            weights = np.zeros(n)
            weights[action - 2] = 1.0
            return weights
        log_returns = np.log(adjusted[list(self.required_tickers)]).diff().dropna().to_numpy()
        portfolio = Portfolio(n, RiskParityOptimizer(), PortfolioConstraints(), lookback=OPTIMIZER_LOOKBACK)
        return np.asarray(portfolio.propose_weights(len(log_returns), log_returns), dtype=np.float64)

    def decide(self, history: PriceHistory, holdings: pd.Series) -> int:
        """The action the agent picks with these prices and holdings: the most visited
        after `simulations` searches, or with 0, the network's own most likely action
        (its policy before any search)."""
        obs = self.observation(history, holdings)
        agent = self._load_agent()
        if self.simulations == 0:
            import torch

            with torch.no_grad():
                state = agent.network.representation(torch.FloatTensor(obs).unsqueeze(0).to(agent.device))
                policy_logits, _ = agent.network.prediction(state)
            return int(torch.argmax(policy_logits, dim=1).item())
        action, _, _ = agent.select_action(obs, temperature=0.0, add_exploration_noise=False)
        return int(action)

    def target_weights(self, prices: pd.DataFrame, context: Optional[StrategyContext] = None) -> pd.Series:
        if context is None:
            raise ValueError("muzero needs the strategy context (bars and holdings)")
        if set(prices.columns) != set(self.required_tickers):
            raise ValueError(f"muzero trades exactly {list(self.required_tickers)}, got {list(prices.columns)}")
        if len(prices) < self.lookback:
            raise InsufficientHistory(f"muzero needs {self.lookback} days of prices, got {len(prices)}")
        action = self.decide(context.history, context.holdings)
        weights = self.action_weights(action, context.history.adjusted)
        return pd.Series(weights, index=list(self.required_tickers)).reindex(prices.columns)


class MuZeroEnsemble(BuiltIn):
    """Averages the decisions of MuZero's three trained copies, and holds less when markets are volatile.

    The copies differ only by the luck of training, yet they often disagree.
    Each day every copy picks its portfolio from the same prices and current
    holdings; the three are averaged, then scaled by target volatility / the
    mix's volatility over the last month, at most 100% (no leverage). The
    rest is cash. Nothing is retrained, so it knows no more than the copies.
    """

    name = "muzero_ensemble"
    kind = "learned"
    uses_context = True
    PARAMS = {
        "simulations": MuZeroStrategy.PARAMS["simulations"],
        "target_vol": Param("Target volatility (annual)", 0.10, 0.02, 0.40, integer=False,
                            help="The risk it aims at. It is fully invested while the mix is calmer than this and "
                                 "holds cash in proportion when it is wilder.",
                            source="10%: fixed in the pre-registration"),
        "vol_days": Param("Volatility window (days)", 21, 10, 126,
                          help="The period over which the mix's volatility is measured.",
                          source="21 days: fixed in the pre-registration"),
    }
    ABOUT = About(
        principle="Averaging several models trained on the same data cancels part of each one's luck. A volatility "
                  "rule on top keeps risk steadier, because wild periods tend to cluster.",
        strengths=("Depends less on one lucky or unlucky training run", "Holds a blend instead of jumping all in to "
                   "one fund", "Cuts exposure when markets turn wild"),
        weaknesses=("Its pre-registered test failed (Nov 2023 to Dec 2026): Sharpe 0.31, no better than the single "
                    "agent's 0.32, against 0.86 for equal weight and 0.98 for SPY (docs/evaluations/"
                    "four_strategies_2026_12.md)",
                    "Cannot know more than its three copies, and none of them has shown an edge",
                    "Their training data ends in March 2021", "Late in sudden crashes",
                    "No readable rule, and three times the computing"),
        suits="Unknown, as for MuZero itself: no edge has been shown in any kind of market.",
        in_practice="Ensembles are standard wherever machine learning is used in investing; a single trained model is "
                    "rarely trusted.",
        references=("Schrittwieser et al. (2020), Mastering Atari, Go, chess and shogi by planning with a learned "
                    "model, Nature 588",
                    "Lakshminarayanan, Pritzel and Blundell (2017), Simple and scalable predictive uncertainty "
                    "estimation using deep ensembles, NeurIPS 30"))

    def __init__(self, model_dir: str = MODEL_DIR, **params):
        super().__init__(**params)
        self.copies = [MuZeroStrategy(model_dir, seed=seed, simulations=self.simulations)
                       for seed in available_seeds(model_dir)]
        first = self.copies[0]
        self.required_tickers, self.lookback = first.required_tickers, first.lookback
        self.out_of_sample_from = first.out_of_sample_from
        self.model_info = {**first.model_info, "copies": len(self.copies)}

    def editor_code(self):
        return None

    def target_weights(self, prices: pd.DataFrame, context: Optional[StrategyContext] = None) -> pd.Series:
        mix = sum(copy.target_weights(prices, context) for copy in self.copies) / len(self.copies)
        daily = prices.pct_change().iloc[-self.vol_days:] @ mix
        vol = daily.std() * np.sqrt(252)
        return mix * (min(1.0, self.target_vol / vol) if vol > 0 else 1.0)


V2_MODEL_DIR = os.environ.get("TRADING_MUZERO_V2_MODEL", os.path.join("models", "muzero_v2"))


def excess_returns(adjusted: pd.DataFrame, rate: pd.Series) -> np.ndarray:
    """Daily log returns above cash. `rate` is the T-bill yield in percent; each day uses the
    one of the session before, as that day's own is published later."""
    daily = rate.reindex(adjusted.index.union(rate.index)).ffill().reindex(adjusted.index).shift(1) / 100 / 252
    return np.log(adjusted).diff().iloc[1:].sub(daily.iloc[1:], axis=0).to_numpy()


class MuZeroV2(BuiltIn):
    """MuZero rebuilt: forecasts six ETFs from what all nine portfolios would have earned, and plans three months ahead.

    Ten small networks turn each ETF's returns over 1 to 12 months and its
    volatility into expected returns for the next three months. Every path
    through nine portfolios (cash, equal weight, one ETF, risk parity) is
    then checked, after trading costs and a charge for the risk of
    differing from equal weight. Forecasts count only as far as they were
    right on years the networks did not train on, so without a reliable
    forecast it holds equal weight. Each year uses a model trained only on
    earlier years. It narrowly failed its first pre-registered check, so
    treat it as an experiment.
    """

    name = "muzero_v2"
    kind = "learned"
    uses_context = True
    REBALANCE = "monthly"
    required_tickers = ("EEM", "EFA", "GLD", "IEF", "SPY", "TLT")
    lookback = 253  # 252 daily returns
    ABOUT = About(
        principle="Learn a model of the market, then plan on it, as MuZero does. As a small trader's orders do not "
                  "move prices, what every choice would have earned is known: it learns from all of them, and "
                  "exact planning replaces the tree search.",
        strengths=("Holds equal weight instead of cash when it has no reliable forecast",
                   "Finds a clear pattern planted in fake data, capturing about 90% of what is possible",
                   "Trained walk-forward: each year's model saw only earlier years"),
        weaknesses=("Failed its first pre-registered check: on a weak planted pattern it gained 0.09 of Sharpe ratio "
                    "where 0.105 was needed (docs/evaluations/muzero_v2.md)",
                    "No better than a plain linear model on the same fake data",
                    "Six ETFs and monthly decisions give it little to learn from",
                    "Can put everything in one ETF", "Needs a new model each January"),
        suits="Unknown: no edge has been shown in any kind of market. It is built to stay near equal weight.",
        in_practice="Closer to how funds use machine learning than version one: forecast returns, distrust the "
                    "forecasts, then optimise after costs.",
        references=("Schrittwieser et al. (2020), Mastering Atari, Go, chess and shogi by planning with a learned "
                    "model, Nature 588",
                    "docs/evaluations/muzero_v2.md in this repository"))

    def __init__(self, model_dir: str = V2_MODEL_DIR, rates=None, **params):
        super().__init__(**params)
        self.model_dir = model_dir
        self.years = self.available_years(model_dir)
        if not self.years:
            raise ValueError(f"muzero_v2: no trained model in {model_dir}; run python -m scripts.train_muzero_v2")
        self._agents, self._rates, self._rate = {}, rates, None

    @staticmethod
    def available_years(model_dir: str = V2_MODEL_DIR) -> list:
        if not os.path.isdir(model_dir):
            return []
        return sorted(int(f[:-4]) for f in os.listdir(model_dir) if f.endswith(".pth") and f[:-4].isdigit())

    def editor_code(self):
        return None

    @property
    def model_info(self) -> dict:
        try:
            trained_until = self.agent(pd.Timestamp(self.years[-1], 1, 1)).record.get("trained_to")
        except Exception:
            trained_until = None  # an unreadable model fails when it trades, not when strategies are listed
        return {"model": "muzero_v2", "assets": list(self.required_tickers), "trained_until": trained_until}

    def model_problem(self, day: pd.Timestamp) -> Optional[str]:
        """What is wrong with the model used on `day`, if anything: it is for an earlier year, or it
        did not learn from every session before its year, or it does not say."""
        year = max(y for y in self.years if y <= day.year)
        needed = previous_session(date(day.year - 1, 12, 31)).isoformat()
        trained_to = self.agent(day).record.get("trained_to")
        if year < day.year:
            problem = f"there is no model for {day.year}, so it uses the one for {year}"
        elif trained_to is None:
            problem = f"the model for {year} does not say what data trained it"
        elif trained_to < needed:
            problem = f"the model for {year} was trained on data to {trained_to}, not to {needed}"
        else:
            return None
        return f"{problem}; run python -m scripts.train_muzero_v2 {day.year}, then restart the service"

    def agent(self, day: pd.Timestamp):
        """The newest model trained only on years before this day's."""
        usable = [year for year in self.years if year <= day.year]
        if not usable:
            raise InsufficientHistory(f"muzero_v2 has no model trained before {day.year}")
        if usable[-1] not in self._agents:
            from src.agents.muzero_v2 import Agent

            self._agents[usable[-1]] = Agent.load(os.path.join(self.model_dir, f"{usable[-1]}.pth"))
        return self._agents[usable[-1]]

    def rate(self, day: pd.Timestamp) -> pd.Series:
        """The T-bill yield, fetched once and again when it ends more than ten days before `day`."""
        if self._rate is None or self._rate.index[-1] < day - pd.Timedelta(days=10):
            if self._rates is None:
                from src.service.alternative import fred_fetcher

                self._rates = fred_fetcher()
            end = max(day, pd.Timestamp.now().normalize()).date().isoformat()
            self._rate = self._rates("DTB3", "2000-01-01", end).dropna()
        return self._rate

    def target_weights(self, prices: pd.DataFrame, context: Optional[StrategyContext] = None) -> pd.Series:
        if context is None:
            raise ValueError("muzero_v2 needs the strategy context (current holdings)")
        assets = list(self.required_tickers)
        if set(prices.columns) != set(assets):
            raise ValueError(f"muzero_v2 trades exactly {assets}, got {list(prices.columns)}")
        if len(prices) < self.lookback:
            raise InsufficientHistory(f"muzero_v2 needs {self.lookback} days of prices, got {len(prices)}")
        returns = excess_returns(prices[assets].iloc[-self.lookback:], self.rate(prices.index[-1]))
        held = context.holdings.reindex(assets).fillna(0.0).to_numpy()
        weights = self.agent(prices.index[-1]).decide(returns, len(returns) - 1, held)
        return pd.Series(weights, index=assets).reindex(prices.columns)
