"""
MuZero version three: rank many funds against each other, then plan.

Rules, funds and checks: docs/evaluations/muzero_v3.md. Two forecasters
share the inputs, training and planner: a plain linear model and version
two's network (hidden state, learned model stepped forward by month).
Every month the planner holds all funds equally, or moves part of the
money into the third with the best forecasts.
"""

from dataclasses import dataclass

import numpy as np
import torch

from src.agents.muzero_v2 import COST, MONTHS, RISK_AVERSION, RISK_DAYS, STEP, Model

YEAR, QUARTER = 252, 63
TILTS = (0.0, 0.25, 0.5, 0.75, 1.0)  # share of the money in the best third
EPOCHS, LEARNING_RATE, WEIGHT_DECAY = 50, 0.01, 80  # chosen on fake markets only
COPIES, FOLDS = 10, 5  # each copy leaves out one fifth of the training years
PRICE_INPUTS = 5  # of the 14: five from prices, four economic, payout, four on the state of the economy


@dataclass
class Market:
    returns: np.ndarray  # (days, funds) daily log returns above cash; NaN before a fund starts
    economy: np.ndarray  # (days, 4) daily changes of the four economic series
    payout: np.ndarray   # (days, funds) last 12 months' payouts / price


def rolling_sum(x, n):
    """Sum of the last n rows, NaN for the first n - 1."""
    total = np.cumsum(np.concatenate([np.zeros((1, *x.shape[1:])), x]), axis=0)
    out = np.full(x.shape, np.nan)
    out[n - 1:] = total[n:] - total[:-n]
    return out


def rolling_std(x, n):
    return np.sqrt(np.maximum(rolling_sum(x ** 2, n) / n - (rolling_sum(x, n) / n) ** 2, 0)) + 1e-8


def later(x):
    """One session late: economic data is published after its date."""
    return np.concatenate([np.full((1, *x.shape[1:]), np.nan), x[:-1]])


def relative(x):
    """Each fund against the average fund of the day."""
    count = np.isfinite(x).sum(axis=1, keepdims=True)
    return x - np.nansum(x, axis=1, keepdims=True) / np.maximum(count, 1)


def monthly_vol(returns):
    """Each fund's volatility over a month, from the last 63 days."""
    return rolling_std(returns, RISK_DAYS) * np.sqrt(STEP)


def inputs(market):
    """(days, funds, 14) known at each close; NaN until a fund has a year of history."""
    r, e = market.returns, market.economy
    known = rolling_sum(np.isfinite(r).astype(float), YEAR) > YEAR - 0.5
    r = np.where(np.isfinite(r), r, 0.0)
    vol = rolling_std(r, QUARTER)
    own = [rolling_sum(r, n) / (vol * np.sqrt(n)) for n in (21, 63, 126, 252)]
    own.append(np.log(vol / rolling_std(r, YEAR)))
    spread, level = rolling_std(e, YEAR), np.cumsum(e, axis=0)
    move = rolling_sum(e, QUARTER) / (spread * np.sqrt(QUARTER))
    context = later((level - rolling_sum(level, YEAR) / YEAR) / rolling_std(level, YEAR))
    for i in range(e.shape[1]):
        both = rolling_sum(r * e[:, i:i + 1], YEAR) / YEAR
        product = rolling_sum(r, YEAR) * rolling_sum(e[:, i:i + 1], YEAR) / YEAR ** 2
        own.append(later((both - product) / (rolling_std(r, YEAR) * spread[:, i:i + 1]) * move[:, i:i + 1]))
    own.append(market.payout * 100)
    own = [relative(np.where(known, np.clip(x, -4, 4) if i < 9 else x, np.nan)) for i, x in enumerate(own)]
    everyone = np.repeat(np.clip(context, -4, 4)[:, None], r.shape[1], axis=1)
    return np.concatenate([np.stack(own, axis=2), np.where(known[..., None], everyone, np.nan)], axis=2)


def month_returns(returns, day, month):
    """Each fund's return in a month after a decision at `day`, which is filled at the next close."""
    start = day + 2 + month * STEP
    return np.expm1(returns[start:start + STEP].sum(axis=0))


class Linear(torch.nn.Module):
    """The one to beat: a plain linear forecast of each month."""

    steps = MONTHS

    def __init__(self, features):
        super().__init__()
        self.reward = torch.nn.Linear(features, self.steps)
        torch.nn.init.zeros_(self.reward.weight)

    def forward(self, x):
        return self.reward(x).transpose(1, 2)


def train(model_class, x, target, ready, near, epochs=EPOCHS, weight_decay=WEIGHT_DECAY):
    """Ten copies, each fitted without one fifth of the decisions, then what they said about those and
    what happened. `near`: decisions this close share days with the left-out ones."""
    x, target, mask = (torch.tensor(a, dtype=torch.float32) for a in (x, target, ready[:, None].astype(float)))
    size = mask.sum(dim=2, keepdim=True)

    def forecast(model, rows):
        """Against the average fund, as the target is."""
        guess = model(x[rows]) * mask[rows]
        return (guess - guess.sum(dim=2, keepdim=True) / size[rows]) * mask[rows]

    copies, said, happened = [], [], []
    fold = np.minimum(np.arange(len(x)) * FOLDS // len(x), FOLDS - 1)
    for seed in range(COPIES):
        out = np.flatnonzero(fold == seed % FOLDS)
        rows = np.r_[0:max(out[0] - near, 0), min(out[-1] + 1 + near, len(x)):len(x)]
        torch.manual_seed(seed)
        model = model_class(x.shape[-1])
        weights = [p for n, p in model.named_parameters() if n.endswith("weight")]
        biases = [p for n, p in model.named_parameters() if n.endswith("bias")]
        optimiser = torch.optim.AdamW([{"params": weights, "weight_decay": weight_decay},
                                       {"params": biases, "weight_decay": 0.0}], lr=LEARNING_RATE)
        for _ in range(epochs):
            loss = ((forecast(model, rows) - target[rows]) ** 2).sum() / mask[rows].sum()
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
        copies.append(model.eval())
        with torch.no_grad():
            said.append(forecast(model, out))
        happened.append(target[out])
    return copies, torch.cat(said), torch.cat(happened)


class Agent:
    """Ten copies of a forecaster, averaged and trusted as far as they were right on left-out years."""

    def __init__(self, model=Model, use=slice(None)):
        self.model, self.use = model, use  # `use`: which inputs it is given

    def fit(self, market, x, last_day, every=5):
        """Learn from decisions whose three months all end by `last_day`; `x` is inputs(market)."""
        days = np.arange(YEAR, last_day - 1 - MONTHS * STEP, every)
        x, vol = x[days][..., self.use], monthly_vol(np.nan_to_num(market.returns))[days]
        ready = np.isfinite(x).all(axis=2)
        days, x, vol, ready = (a[ready.sum(axis=1) >= 6] for a in (days, x, vol, ready))
        self.mean, self.std = x[ready].mean(axis=0), x[ready].std(axis=0) + 1e-8
        earned = np.stack([[month_returns(market.returns, d, m) for m in range(MONTHS)] for d in days])
        count = ready.sum(axis=1)[:, None, None]
        earned = np.where(ready[:, None], earned, 0.0)
        target = np.where(ready[:, None], (earned - earned.sum(axis=2, keepdims=True) / count) / vol[:, None], 0.0)
        x = np.where(ready[..., None], (x - self.mean) / self.std, 0.0)
        self.copies, said, happened = train(self.model, x, target, ready, MONTHS * STEP // every + 1)
        self.trust = float(torch.clamp((said * happened).sum() / (said ** 2).sum().clamp(min=1e-12), min=0))
        return self

    def expected(self, x_day, vol_day):
        """(months, funds) expected returns above the average fund's, for funds that all have inputs."""
        x = torch.tensor((x_day[:, self.use] - self.mean) / self.std, dtype=torch.float32)[None]
        with torch.no_grad():
            guess = np.mean([model(x)[0].numpy() for model in self.copies], axis=0)
        return self.trust * (guess - guess.mean(axis=1, keepdims=True)) * vol_day

    def decide(self, market, x, day, held, cost=COST):
        ready = np.isfinite(x[day]).all(axis=1)
        recent = market.returns[day - RISK_DAYS + 1:day + 1, ready]
        expected = self.expected(x[day, ready], recent.std(axis=0) * np.sqrt(STEP))
        weights = np.zeros(len(ready))
        weights[ready] = plan(expected, held[ready], recent, cost)
        return weights


def plan(expected, held, recent, cost=COST):
    """The first step of the best path through the five tilts: expected return minus trading costs
    minus a charge for the risk of differing from equal weight, over every path of the months."""
    n = expected.shape[1]
    menus = np.full((len(expected), len(TILTS), n), 1 / n)
    for month, row in enumerate(expected):
        best = np.zeros(n)
        best[np.argsort(-row, kind="stable")[:max(n // 3, 1)]] = 1 / max(n // 3, 1)
        menus[month] += np.array(TILTS)[:, None] * (best - 1 / n)
    away = menus - 1 / n
    risk = RISK_AVERSION / 2 * ((away @ recent.T) ** 2).mean(axis=2) * STEP
    worth = np.einsum("mtf,mf->mt", menus, expected) - risk
    ahead = np.zeros(len(TILTS))
    for month in range(len(expected) - 1, 0, -1):
        switching = cost * np.abs(menus[month - 1][:, None] - menus[month][None]).sum(axis=2)
        ahead = (worth[month] + ahead - switching).max(axis=1)
    return menus[0][int(np.argmax(worth[0] + ahead - cost * np.abs(menus[0] - held).sum(axis=1)))]
