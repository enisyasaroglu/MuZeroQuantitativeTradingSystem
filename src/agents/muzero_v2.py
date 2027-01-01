"""
MuZero version two: a learned model of the market, planned over exactly.

A network turns each ETF's recent past into a hidden state, a learned
model steps the state forward a month at a time, and a reward head reads
an expected return from every imagined month. The planner then checks
every path of the nine portfolios over those months, with trading costs.

What changed from version one, and why, is in docs/evaluations/muzero_v2.md:
it learns from what all nine portfolios earned (prices do not depend on the
choice, so this is known), decides every 21 days instead of daily, and is
scored against equal weight. As prices ignore the agent, exact planning
replaces the Monte Carlo search and the policy and value networks.
"""

import numpy as np
import torch

from src.portfolio.constraints import PortfolioConstraints
from src.portfolio.methods.risk_parity import RiskParityOptimizer
from src.portfolio.portfolio import OptimizationInputs

STEP = 21             # trading days between decisions
MONTHS = 3            # imagined months, in training and in planning
LOOKBACK = 252        # days of returns the inputs need
RISK_DAYS = 63        # days behind the risk estimate
RISK_AVERSION = 2.5   # as in strategy_library.black_litterman
COST = 0.0012         # fee 0.10% + slippage 0.02% per unit traded
HIDDEN, EPOCHS, LEARNING_RATE, WEIGHT_DECAY = 8, 50, 0.01, 0.1  # chosen on fake markets only
COPIES, FOLDS = 10, 5  # each copy leaves out one fifth of the training years


def inputs(returns, day):
    """(assets, features) known at the close of `day`: each ETF's 1, 3, 6 and 12-month return
    in units of its volatility and its volatility trend, then the average ETF's."""
    past = returns[day - LOOKBACK + 1:day + 1]
    vol = past[-RISK_DAYS:].std(axis=0) + 1e-8
    own = [past[-n:].sum(axis=0) / (vol * np.sqrt(n)) for n in (21, 63, 126, 252)]
    own.append(np.log(vol / (past.std(axis=0) + 1e-8)))
    own = np.clip(np.stack(own, axis=1), -4, 4)
    return np.concatenate([own - own.mean(axis=0), np.tile(own.mean(axis=0), (len(own), 1))], axis=1)


def month_risk(returns, day):
    """Each ETF's volatility over a month, from the last 63 days."""
    return returns[day - RISK_DAYS + 1:day + 1].std(axis=0) * np.sqrt(STEP) + 1e-8


def menu(returns, day):
    """(9, assets) weights: cash, equal weight, all in one ETF, risk parity on 60 days."""
    n = returns.shape[1]
    cov = np.cov(returns[day - 59:day + 1], rowvar=False)
    parity = np.clip(RiskParityOptimizer().optimize(OptimizationInputs(cov_matrix=cov),
                                                    PortfolioConstraints()).weights, 0, None)
    return np.vstack([np.zeros(n), np.full(n, 1 / n), np.eye(n), parity / parity.sum()])


def month_returns(returns, day, month):
    """Each ETF's return in a month after a decision at `day`, which is filled at the next close."""
    start = day + 2 + month * STEP
    return np.expm1(returns[start:start + STEP].sum(axis=0))


class Model(torch.nn.Module):
    """The same small network for every ETF, so it cannot learn that one of them won."""

    steps = MONTHS  # how often the learned model steps forward

    def __init__(self, features, hidden=HIDDEN):
        super().__init__()
        self.represent = torch.nn.Sequential(torch.nn.Linear(features, hidden), torch.nn.Tanh())
        self.dynamics = torch.nn.Linear(hidden, hidden)
        self.reward = torch.nn.Linear(hidden, 1)
        torch.nn.init.zeros_(self.reward.weight)

    def forward(self, x):
        """(batch, assets, features) -> (batch, months, assets) expected returns, each in units
        of that ETF's monthly volatility, so that wild ETFs do not drown out calm ones."""
        state, months = self.represent(x), []
        for _ in range(self.steps):
            months.append(self.reward(state).squeeze(-1))
            state = torch.tanh(state + self.dynamics(state))
        return torch.stack(months, dim=1)


class Agent:
    """Ten copies of the model, averaged, and the planner.

    Each copy is tested on the fifth of the years it did not train on. `trust` is the slope of
    what happened on what was forecast there: 1 if the forecasts were right, 0 if they were
    noise. Forecasts are shrunk by it towards one return for every ETF, which means equal weight."""

    def __init__(self, model=Model):
        self.model = model
        self.record = {}  # what it was trained on, saved with it

    def fit(self, returns, last_day, every=5):
        """Learn from decisions whose three months all end by `last_day` (an index)."""
        days = range(LOOKBACK - 1, last_day - 1 - MONTHS * STEP, every)
        x = np.stack([inputs(returns, d) for d in days])
        menus = np.stack([menu(returns, d) for d in days])
        earned = np.stack([[month_returns(returns, d, m) for m in range(MONTHS)] for d in days])
        risk = np.stack([month_risk(returns, d) for d in days])
        earned = earned / risk[:, None]
        self.mean, self.std = x.mean(axis=(0, 1)), x.std(axis=(0, 1)) + 1e-8
        x, menus, earned = (torch.tensor(a, dtype=torch.float32) for a in ((x - self.mean) / self.std, menus, earned))
        # What each portfolio earns above equal weight, all nine at once, per unit of the risk it takes to differ.
        versus = (menus - menus[:, 1:2]) * torch.tensor(risk, dtype=torch.float32)[:, None]
        versus = versus / versus.norm(dim=-1, keepdim=True).clamp(min=1e-6)
        target = torch.einsum("bai,bmi->bma", versus, earned)
        self.average = float(np.mean([month_returns(returns, d, 0) for d in days]))  # of every ETF alike
        self.copies, forecast, happened = [], [], []
        fold = np.minimum(np.arange(len(x)) * FOLDS // len(x), FOLDS - 1)
        near = MONTHS * STEP // every + 1  # decisions this close share days with the left-out ones
        for seed in range(COPIES):
            out = np.flatnonzero(fold == seed % FOLDS)
            use = np.r_[0:max(out[0] - near, 0), min(out[-1] + 1 + near, len(x)):len(x)]
            torch.manual_seed(seed)
            model = self.model(x.shape[-1])
            torch.nn.init.constant_(model.reward.bias, float(earned.mean()))
            weights = [p for n, p in model.named_parameters() if n.endswith("weight")]
            biases = [p for n, p in model.named_parameters() if n.endswith("bias")]
            optimiser = torch.optim.AdamW([{"params": weights, "weight_decay": WEIGHT_DECAY},
                                           {"params": biases, "weight_decay": 0.0}], lr=LEARNING_RATE)
            for _ in range(EPOCHS):
                loss = ((torch.einsum("bai,bmi->bma", versus[use], model(x[use])) - target[use]) ** 2).mean()
                optimiser.zero_grad()
                loss.backward()
                optimiser.step()
            self.copies.append(model.eval())
            with torch.no_grad():
                guess = model(x[out])
            forecast.append(guess - guess.mean(dim=-1, keepdim=True))
            happened.append(earned[out] - earned[out].mean(dim=-1, keepdim=True))
        forecast, happened = torch.cat(forecast), torch.cat(happened)
        self.trust = float(torch.clamp((forecast * happened).sum() / (forecast ** 2).sum().clamp(min=1e-12), 0, 1))
        return self

    def save(self, path):
        torch.save({"record": self.record, "mean": torch.tensor(self.mean), "std": torch.tensor(self.std),
                    "average": self.average, "trust": self.trust,
                    "copies": [model.state_dict() for model in self.copies]}, path)

    @classmethod
    def load(cls, path):
        saved, agent = torch.load(path, map_location="cpu", weights_only=True), cls()
        agent.mean, agent.std = saved["mean"].numpy(), saved["std"].numpy()
        agent.average, agent.trust, agent.copies = saved["average"], saved["trust"], []
        agent.record = saved.get("record", {})  # empty in models saved before December 2026
        for state in saved["copies"]:
            model = agent.model(len(agent.mean))
            model.load_state_dict(state)
            agent.copies.append(model.eval())
        return agent

    def expected(self, returns, day):
        """(months, assets) expected returns, averaged over the copies, as far as they are trusted."""
        x = torch.tensor((inputs(returns, day) - self.mean) / self.std, dtype=torch.float32)[None]
        with torch.no_grad():
            guess = np.mean([model(x)[0].numpy() for model in self.copies], axis=0)
        guess = guess - guess.mean(axis=1, keepdims=True)
        return self.average + self.trust * guess * month_risk(returns, day)

    def decide(self, returns, day, held, cost=COST):
        return plan(self.expected(returns, day), menu(returns, day), held, returns, day, cost)


def plan(expected, weights, held, returns, day, cost=COST):
    """The first step of the best path through the nine portfolios: expected return minus trading
    costs minus a charge for the risk of differing from equal weight, over every path of the
    imagined months. With nothing to expect, that is equal weight."""
    cov = np.cov(returns[day - RISK_DAYS + 1:day + 1], rowvar=False) * STEP
    away = weights - weights[1]
    risk = RISK_AVERSION / 2 * np.einsum("ai,ij,aj->a", away, cov, away)
    worth = expected @ weights.T - risk  # (months, portfolios)
    switching = cost * np.abs(weights[:, None] - weights[None]).sum(axis=-1)
    later = np.zeros(len(weights))
    for month in range(len(expected) - 1, 0, -1):
        later = (worth[month] + later - switching).max(axis=1)
    return weights[int(np.argmax(worth[0] + later - cost * np.abs(weights - held).sum(axis=1)))]
