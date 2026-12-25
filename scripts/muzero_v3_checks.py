"""
The two checks of MuZero version three (docs/evaluations/muzero_v3.md): can it
find weak patterns planted in fake markets, and does it beat equal weight on
real ones?

    python -m scripts.muzero_v3_checks data              # download the funds and economic series
    python -m scripts.muzero_v3_checks calibrate         # the patterns' strength; no model
    python -m scripts.muzero_v3_checks fake dev          # the markets tuning is allowed on
    python -m scripts.muzero_v3_checks fake final        # the 40 new ones
    python -m scripts.muzero_v3_checks real              # check 2: 2010 to 2026

Returns are in excess of cash. Orders fill at the close after the decision.
"""

import json
import subprocess
import sys
from datetime import date

import numpy as np
import pandas as pd
import torch

from src.agents import muzero_v3 as v3
from src.agents.muzero_v2 import Model

FUNDS = ("MDY IWM XLB XLE XLF XLI XLK XLP XLU XLV XLY IYR EWJ EWG EWU EWC EWA EWH EWZ EWY EWT EWW EWS EWQ EWP "
         "IEF TLT LQD TIP GLD SLV DBC USO FXE").split()
SERIES = ["DGS10", "T10Y2Y", "BAA10Y", "VIXCLS"]
DATA, END = "data/raw/muzero_v3/panel.pkl", "2026-12-24"
FAKE_FROM = "2006-05-01"
TRAIN, TEST = 3780, 2520  # fake days: 15 years to learn, ten to trade
DRIFT = {"straight": 0.023, "bent": 0.034, "none": 0.0}  # daily, per unit of trend, in daily volatilities
FADE = (0.85, 0.5, 0.2)   # how much of today's trend is left in each of the next three months
START, HALF = "2010-01-01", "2018-06-30"  # check 2: first year traded, and the end of its first half
MODELS = {"linear": v3.Linear, "network": Model}


def download():
    """Excess log returns, daily economic changes and payout yields, saved once."""
    from src.service.alternative import fred_fetcher
    from src.service.market_data import YahooMarketData

    history, fetch = YahooMarketData().history(FUNDS, date(1999, 1, 1), date.fromisoformat(END)), fred_fetcher()
    days = history.close.index
    economy = pd.DataFrame({s: fetch(s, "1999-01-01", END).reindex(days).ffill() for s in SERIES})
    rate = fetch("DTB3", "1999-01-01", END).reindex(days).ffill().shift(1).bfill() / 100 / 252
    paid = history.dividends[FUNDS].fillna(0).rolling(252, min_periods=1).sum()
    panel = {"returns": np.log(history.adjusted[FUNDS]).diff().sub(rate, axis=0).iloc[1:],
             "economy": economy.bfill().diff().iloc[1:], "payout": (paid / history.close[FUNDS]).iloc[1:]}
    pd.to_pickle(panel, DATA)
    print(len(panel["returns"]), "days;", panel["returns"].notna().sum(axis=1).iloc[[0, 1500, -1]].tolist(), "funds;",
          "payout yields now", panel["payout"].iloc[-1].mul(100).round(1).to_dict())


def fake_market(base, seed, pattern, drift):
    """Real days shuffled in 21-day blocks, every fund with the same average return, plus the pattern."""
    rng, size = np.random.default_rng(seed), 252 + TRAIN + TEST
    starts = rng.integers(0, len(base.returns) - 21, size // 21 + 1)
    rows = np.concatenate([np.arange(s, s + 21) for s in starts])[:size]
    mean = base.returns.mean(axis=0) + base.returns.var(axis=0) / 2
    returns = base.returns[rows] - mean + mean.mean()
    economy = base.economy[rows] - base.economy.mean(axis=0)
    market, vol = v3.Market(returns, economy, base.payout[rows]), base.returns.std(axis=0)
    direction = regime(economy) if pattern == "bent" else np.ones(size)
    if drift:
        for day in range(63, size):
            returns[day] += drift * vol * direction[day - 1] * trend(returns, day - 1)
    return market, vol, direction


def regime(economy):
    """+1 while the credit spread is below its one-year average, -1 otherwise."""
    level = pd.Series(np.cumsum(economy[:, SERIES.index("BAA10Y")]))
    return np.where(level <= level.rolling(252, min_periods=1).mean(), 1.0, -1.0)


def trend(returns, day):
    """The planted rule's signal: three-month return in volatilities, against the average fund."""
    past = returns[day - 62:day + 1]
    z = past.sum(axis=0) / (past.std(axis=0) * np.sqrt(63))
    return z - z.mean()


def play(returns, decisions, last, decide, cost=v3.COST):
    """Daily returns from `decide(day, held)` on each decision day, filled at the next close."""
    held, pending, earned, decisions = np.zeros(returns.shape[1]), None, [], set(decisions)
    growth_of = np.exp(np.nan_to_num(returns))
    for day in range(min(decisions), last):
        growth = held * growth_of[day]
        total = growth.sum() + 1 - held.sum()
        held, paid = growth / total, 0.0
        if pending is not None:
            paid = cost * np.abs(pending - held).sum()
            held, pending = pending, None
        earned.append(total * (1 - paid) - 1)
        if day in decisions:
            pending = decide(day, held)
    return np.array(earned)


def sharpe(daily):
    return daily.mean() / daily.std() * np.sqrt(252)


def fake_result(base, seed, pattern, drift, with_models):
    torch.set_num_threads(1)
    market, vol, direction = fake_market(base, seed, pattern, drift)
    returns, first, last = market.returns, 252 + TRAIN, len(market.returns)
    n, decisions = returns.shape[1], range(first, last, v3.STEP)

    def score(decide):
        return sharpe(play(returns, decisions, last, decide))

    def knows_the_rule(day, held):
        push = v3.STEP * drift * vol * direction[day] * trend(returns, day)
        return v3.plan(np.stack([push * fade for fade in FADE]), held, returns[day - v3.RISK_DAYS + 1:day + 1])

    equal = score(lambda day, held: np.full(n, 1 / n))
    row = {"seed": seed, "equal": equal, "rule": score(knows_the_rule) - equal}
    if with_models:
        x = v3.inputs(market)
        for name, model in MODELS.items():
            agent = v3.Agent(model).fit(market, x, first - 1)
            row[name] = score(lambda day, held: agent.decide(market, x, day, held)) - equal
            row[f"{name} trust"] = agent.trust
    return row


def fake(seeds, pattern, drift, with_models=True, processes=4):
    """Every fake market's result, the seeds shared between a few processes."""
    seeds = [str(s) for s in seeds]
    running = [subprocess.Popen([sys.executable, "-m", "scripts.muzero_v3_checks", "part", pattern, str(drift),
                                 str(int(with_models)), *seeds[i::processes]], stdout=subprocess.PIPE)
               for i in range(processes)]
    outputs = [p.communicate()[0] for p in running]
    if any(p.returncode for p in running):
        raise RuntimeError("a part failed")
    return pd.DataFrame([row for out in outputs for row in json.loads(out)]).sort_values("seed")


def walk_forward(market, days, model, cost, use=slice(None)):
    """Daily returns from 2010, retrained each January on earlier years; also each year's trust."""
    x, agents = v3.inputs(market), {}
    decisions = month_starts(days)

    def decide(day, held):
        year = days[day].year
        if year not in agents:
            agents[year] = v3.Agent(model, use).fit(market, x, int(np.flatnonzero(days.year < year)[-1]))
        return agents[year].decide(market, x, day, held, cost)

    daily = play(market.returns, decisions, len(days), decide, cost)
    return daily, {year: round(agent.trust, 2) for year, agent in agents.items()}


def month_starts(days):
    """The first session of every month from START."""
    return [i for i in range(1, len(days)) if days[i] >= pd.Timestamp(START) and days[i].month != days[i - 1].month]


def bootstrap(a, b, samples=5000, block=20, seed=0):
    """90% interval of the Sharpe difference a - b: the same resampled 20-day blocks for both."""
    rng, n = np.random.default_rng(seed), len(a)
    out = []
    for _ in range(samples):
        rows = ((rng.integers(0, n, n // block + 1)[:, None] + np.arange(block)) % n).ravel()[:n]
        out.append(sharpe(a[rows]) - sharpe(b[rows]))
    return np.percentile(out, [5, 95])


def real():
    torch.set_num_threads(4)
    panel = pd.read_pickle(DATA)
    days = panel["returns"].index
    market = v3.Market(*(panel[k].to_numpy() for k in ("returns", "economy", "payout")))
    decisions, n = month_starts(days), len(FUNDS)
    dates = days[min(decisions):]
    runs, trusts = {}, {}
    for label, cost in (("", v3.COST), (", double costs", 2 * v3.COST)):
        runs["equal weight" + label] = play(market.returns, decisions, len(days),
                                            lambda day, held: np.full(n, 1 / n), cost)
        runs["linear" + label], trusts["linear" + label] = walk_forward(market, days, v3.Linear, cost)
    runs["network"], trusts["network"] = walk_forward(market, days, Model, v3.COST)
    runs["linear, prices only"], trusts["linear, prices only"] = walk_forward(
        market, days, v3.Linear, v3.COST, slice(0, v3.PRICE_INPUTS))
    first = np.asarray(dates <= HALF)
    for name, r in runs.items():
        wealth = np.cumprod(1 + r)
        print(f"{name:28s} Sharpe {sharpe(r):.3f} | halves {sharpe(r[first]):.3f} {sharpe(r[~first]):.3f} | above cash "
              f"{(wealth[-1] ** (252 / len(r)) - 1):.2%} a year | worst fall "
              f"{(wealth / np.maximum.accumulate(wealth) - 1).min():.1%}")
    gain, base = runs["linear"], runs["equal weight"]
    active = gain - base
    print("90% interval of the Sharpe difference:", bootstrap(gain, base).round(3))
    print(f"yearly gain {active.mean() * 252:.2%}, information ratio {sharpe(active) if active.std() else 0:.2f}")
    for name, trust in trusts.items():
        print("trust,", name, trust)
    pd.DataFrame(runs, index=dates).to_pickle("data/raw/muzero_v3/check2.pkl")


def describe(name, gain):
    t = gain.mean() / (gain.std(ddof=1) / np.sqrt(len(gain)))
    return f"   {name:18s} {gain.mean():+.3f} (t {t:+.1f}, better in {(gain > 0).mean():.0%})"


def main():
    command, options = sys.argv[1], sys.argv[2:]
    if command == "data":
        download()
    elif command == "real":
        real()
    elif command == "part":
        panel = {k: v.loc[FAKE_FROM:] for k, v in pd.read_pickle(DATA).items()}
        base = v3.Market(*(panel[k].to_numpy() for k in ("returns", "economy", "payout")))
        print(json.dumps([fake_result(base, int(s), options[0], float(options[1]), options[2] == "1")
                          for s in options[3:]]))
    elif command == "calibrate":
        for pattern in ("straight", "bent"):
            for drift in [float(a) for a in options] or [DRIFT[pattern]]:
                gain = fake(range(2000, 2040), pattern, drift, False)["rule"]
                print(pattern, drift, describe("knows the rule", gain), flush=True)
    elif command == "fake":
        for pattern in options[1:] or DRIFT:
            result = fake(range(1000, 1010) if options[0] == "dev" else range(40), pattern, DRIFT[pattern])
            print(f"{pattern}: gain in Sharpe ratio over equal weight")
            for name in ("rule", *MODELS):
                trust = f" trust {result[name + ' trust'].mean():.2f}" if name in MODELS else ""
                print(describe(name, result[name]) + trust)
            print(describe("network - linear", result["network"] - result["linear"]), flush=True)


if __name__ == "__main__":
    main()
