"""
A trained PPO agent as a service strategy.

PPO was trained (main_ppo.py --dataset multi_asset) on the same six-ETF
environment, features, normalisation and nine actions as MuZero, so it
reuses MuZero's observation and action code; only the network and the
decision differ. PPO has no search: it takes its policy network's most
likely action (deterministic, so the same inputs give the same choice).

Each seed's final model is traded, not one picked on validation data, so
everything after its training data ends is out of sample.
"""

import json
import os
from datetime import date, timedelta

from configs.base_config import config as research_config
from src.service.muzero_strategy import FEATURE_ROWS, MuZeroStrategy, available_seeds, seed_dir
from src.service.strategies import About, BuiltIn, Param

MODEL_DIR = os.environ.get("TRADING_PPO_MODEL", os.path.join("models", "ppo_multi_asset"))


def has_model(model_dir: str = MODEL_DIR) -> bool:
    return 1 in available_seeds(model_dir)


class PPOStrategy(MuZeroStrategy):
    """PPO: a policy network trained by trial and error to pick one of nine portfolios, without planning.

    Every day it encodes the last 60 days of indicators for the six ETFs
    plus its current holdings, exactly as MuZero does, and takes its
    policy network's most likely choice: cash, equal weight, one ETF, or
    risk parity. Where MuZero searches imagined futures before deciding,
    PPO reacts directly, so comparing the two shows what planning adds.
    """

    name = "ppo"
    PARAMS = {
        "seed": Param("Training seed", 1, 1, 3,
                      help="Which of the three training runs to trade. They differ only in their random seed, so "
                           "the spread between them shows how much of a result is luck of training.",
                      source="seed 1; each seed's final model, none chosen on later data"),
    }
    ABOUT = About(
        principle="Model-free reinforcement learning: the agent tries actions in a simulated market, and its "
                  "policy is nudged toward actions that earned more than expected (Proximal Policy "
                  "Optimization, with small, clipped steps so training stays stable). It learns what to do, "
                  "not how the market works.",
        strengths=("The standard modern RL algorithm, simple and stable to train",
                   "Same inputs and actions as MuZero, so it is a direct comparison with planning",
                   "Fast: one network call per decision"),
        weaknesses=("Trained on 2010-2021 data only; markets since may differ",
                    "A few thousand simulated years of one history: it can memorise rather than learn",
                    "A black box: its choices cannot be read as a rule"),
        suits="Markets like its training years. Nothing in its training shows it can handle regimes it never "
              "saw.",
        in_practice="RL is used in trade execution and market making at large firms; for allocation it remains "
                    "mostly research.",
        references=("Schulman et al. (2017), Proximal policy optimization algorithms, arXiv:1707.06347",
                    "Jiang, Xu and Liang (2017), A deep reinforcement learning framework for the financial "
                    "portfolio management problem, arXiv:1706.10059"))

    def __init__(self, model_dir: str = MODEL_DIR, **params):
        BuiltIn.__init__(self, **params)
        if self.seed not in available_seeds(model_dir):
            raise ValueError(f"ppo: no trained model for seed {self.seed} in {model_dir}; "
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
        train_end = next(iter(self.stats.values()))["train_end"][:10]
        self.model_info = {"model": os.path.basename(model_dir), "episodes": saved.get("num_episodes"),
                           "trained_until": train_end, "assets": list(self.required_tickers)}
        self.out_of_sample_from = (date.fromisoformat(train_end) + timedelta(days=1)).isoformat()
        self._agent = None

    def _load_agent(self):
        if self._agent is None:
            import torch

            from src.agents.ppo.ppo_agent import PPOActorCritic

            n_assets = len(self.required_tickers)
            n_actions = 2 + n_assets + 1  # cash, equal weight, one per ETF, risk parity
            policy = PPOActorCritic((self.window, n_assets * len(self.feature_cols) + n_assets), n_actions)
            policy.load_state_dict(torch.load(os.path.join(self.model_dir, "ppo.pth"), map_location="cpu",
                                              weights_only=True))
            policy.eval()
            self._agent = policy
        return self._agent

    def decide(self, history, holdings) -> int:
        """The policy network's most likely action for these prices and holdings."""
        import torch

        obs = self.observation(history, holdings)
        with torch.no_grad():
            logits, _ = self._load_agent()(torch.FloatTensor(obs).unsqueeze(0))
        return int(torch.argmax(logits, dim=-1).item())
