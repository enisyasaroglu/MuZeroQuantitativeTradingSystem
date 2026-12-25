"""
Check 1 of MuZero version two: can it find a weak pattern planted in fake data?
It just missed its mark, so checks 2 and 3, on real data, were not written or run
(docs/evaluations/muzero_v2.md).

    python -m scripts.muzero_v2_checks calibrate   # the planted pattern's strength; no model
    python -m scripts.muzero_v2_checks fake dev    # check 1 on the markets tuning is allowed on
    python -m scripts.muzero_v2_checks fake final  # check 1 on the new markets
    python -m scripts.muzero_v2_checks fake final 0.05 0.07  # stronger patterns

Returns are in excess of cash. Orders fill at the close after the decision.
"""

import json
import subprocess
import sys

import numpy as np
import pandas as pd
import torch

from src.agents import muzero_v2 as v2

TICKERS = ["EEM", "EFA", "GLD", "IEF", "SPY", "TLT"]
TRAIN_END = "2021-03-12"
DRIFT = 0.035       # the planted pattern: daily drift per unit of trend, in daily volatilities
FAKE_TRAIN, FAKE_TEST = 3990, 2520  # days: as long as the real training data, then ten years


def real_returns(end):
    """Daily log returns in excess of cash, up to `end`: later data is never loaded."""
    from src.service.alternative import fred_fetcher
    from src.service.config import Settings
    from src.service.store import Store

    adjusted, _ = Store(Settings.from_env().database_url).load_prices(TICKERS, "2004-11-18", end)
    prices = adjusted[TICKERS].dropna()
    rate = fred_fetcher()("DTB3", "2000-01-01", "2026-12-11").reindex(prices.index).ffill() / 100 / 252
    return np.log(prices).diff().iloc[1:].sub(rate.iloc[1:], axis=0)


def play(returns, first, last, decide, cost=v2.COST):
    """Daily returns from trading `decide(day, held)` every 21 days; held weights drift between."""
    held, pending, earned = np.zeros(returns.shape[1]), None, []
    for day in range(first, last):
        growth = held * np.exp(returns[day])
        total = growth.sum() + 1 - held.sum()
        held, paid = growth / total, 0.0
        if pending is not None:
            paid = cost * np.abs(pending - held).sum()
            held, pending = pending, None
        earned.append(total * (1 - paid) - 1)
        if (day - first) % v2.STEP == 0:
            pending = decide(day, held)
    return np.array(earned)


def sharpe(daily):
    return daily.mean() / (daily.std() + 1e-12) * np.sqrt(252)


def trend(returns, day):
    """The planted rule's signal: three-month return in volatilities, against the average fund."""
    past = returns[day - 62:day + 1]
    z = past.sum(axis=0) / (past.std(axis=0) * np.sqrt(63))
    return z - z.mean()


def fake_market(base, seed, drift):
    """Real days shuffled in 21-day blocks, plus the planted drift."""
    rng = np.random.default_rng(seed)
    blocks = rng.integers(0, len(base) - 21, (FAKE_TRAIN + FAKE_TEST) // 21 + 14)
    returns = np.concatenate([base[b:b + 21] for b in blocks])[:252 + FAKE_TRAIN + FAKE_TEST].copy()
    vol = base.std(axis=0)
    if drift:
        for day in range(63, len(returns)):
            returns[day] += drift * vol * trend(returns, day - 1)
    return returns


def knows_the_rule(base, returns, drift):
    """The same planner, given the true expected returns: the signal fades as its window passes."""
    vol, mean = base.std(axis=0), base.mean(axis=0) + base.var(axis=0) / 2

    def decide(day, held):
        push = drift * vol * trend(returns, day)
        expected = np.stack([v2.STEP * (mean + push * fade) for fade in (0.85, 0.5, 0.2)])
        return v2.plan(expected, v2.menu(returns, day), held, returns, day)
    return decide


class Linear(torch.nn.Module):
    """The reference: a plain linear forecast of each month, with the same inputs, training and planner."""

    def __init__(self, features):
        super().__init__()
        self.reward = torch.nn.Linear(features, v2.MONTHS)
        torch.nn.init.zeros_(self.reward.weight)

    def forward(self, x):
        return self.reward(x).transpose(1, 2)


def fake_result(base, seed, drift, with_model):
    torch.set_num_threads(1)
    returns = fake_market(base, seed, drift)
    first, last = 252 + FAKE_TRAIN, len(returns)
    equal = sharpe(play(returns, first, last, lambda day, held: np.full(6, 1 / 6)))
    row = {"seed": seed, "equal": equal,
           "rule": sharpe(play(returns, first, last, knows_the_rule(base, returns, drift))) - equal}
    if with_model:
        for name, model in (("model", v2.Model), ("linear", Linear)):
            agent = v2.Agent(model).fit(returns, first - 1)
            row[name] = sharpe(play(returns, first, last, lambda day, held: agent.decide(returns, day, held))) - equal
            row[f"{name} trust"] = agent.trust
    return row


def fake(seeds, drift, with_model=True, processes=4):
    """Every fake market's result, the seeds shared between a few processes."""
    seeds = list(seeds)
    running = [subprocess.Popen([sys.executable, "-m", "scripts.muzero_v2_checks", "part", str(drift),
                                 str(int(with_model)), *map(str, seeds[i::processes])], stdout=subprocess.PIPE)
               for i in range(processes)]
    outputs = [p.communicate()[0] for p in running]
    if any(p.returncode for p in running):
        raise RuntimeError("a part failed")
    return pd.DataFrame([row for out in outputs for row in json.loads(out)]).sort_values("seed")


def describe(name, gain):
    t = gain.mean() / (gain.std(ddof=1) / np.sqrt(len(gain)))
    return f"{name}: gain over equal weight {gain.mean():+.2f} (t {t:+.1f}, better in {(gain > 0).mean():.0%})"


def main():
    if sys.argv[1] == "part":
        base = real_returns(TRAIN_END).to_numpy()
        drift, with_model = float(sys.argv[2]), sys.argv[3] == "1"
        print(json.dumps([fake_result(base, int(s), drift, with_model) for s in sys.argv[4:]]))
    elif sys.argv[1] == "calibrate":
        for drift in [float(a) for a in sys.argv[2:]] or [DRIFT]:
            print(drift, describe("knows the rule", fake(range(2000, 2040), drift, False)["rule"]))
    elif sys.argv[1] == "fake":
        seeds = range(1000, 1010) if sys.argv[2] == "dev" else range(20)
        # Only the planted strength and none count for check 1; the stronger ones show where it starts to work.
        for drift in [float(a) for a in sys.argv[3:]] or [DRIFT, 0.0]:
            result = fake(seeds, drift)
            print(f"planted {drift}")
            for name in ("model", "linear", "rule"):
                trust = f" | trust {result[name + ' trust'].mean():.2f}" if name != "rule" else ""
                print("  ", describe(name, result[name]) + trust)


if __name__ == "__main__":
    main()
