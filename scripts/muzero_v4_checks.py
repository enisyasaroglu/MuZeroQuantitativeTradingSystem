"""
The two checks of MuZero version four (docs/evaluations/muzero_v4.md).

    python -m scripts.muzero_v4_data               # download, once
    python -m scripts.muzero_v4_checks calibrate   # the patterns' strength; no model
    python -m scripts.muzero_v4_checks fake dev    # the markets tuning is allowed on
    python -m scripts.muzero_v4_checks fake final  # the 40 new ones
    python -m scripts.muzero_v4_checks real linear # check 2: the plain rule and the forecaster that went on
"""

import json
import subprocess
import sys

import numpy as np
import pandas as pd
import torch

from scripts.muzero_v3_checks import describe, sharpe
from scripts.muzero_v4_data import PANEL
from src.agents import muzero_v4 as v4
from src.service.analytics import alpha_and_t
from src.service.evaluation import block_bootstrap, interval, kelly_report, monte_carlo

STOCKS, TRAIN, TEST = 150, 1260, 2520  # fake days: five years to learn, ten to trade
FAKE_FROM = "2012-01-01"
KEEP, CENTRE, SPREAD = 0.94, 49.0, 20.0  # real scores: correlation a month apart, average, spread
DRIFT = {"straight": 0.065, "market": 0.068, "none": 0.0}  # daily, per unit of signal, in daily volatilities
DOWN = 3.0                            # by market: how much harder the bad half falls while the market is down
FADE = (1.0, 0.95, 0.9, 0.85)         # how much of today's signal is left in each of the next four weeks
MODELS = {"linear": v4.Linear, "network": v4.Network}


def signal(market, day, pattern):
    """The planted rule: average percentile of value and trend, from -0.5 to 0.5."""
    value, moved = v4.ranks(market, day)
    s = (value + moved) / 2 - 0.5
    if pattern == "market" and not market.up[day]:
        s = np.where(s < 0, DOWN * s, 0.0)
    return s


def fake_market(panel, seed, pattern, drift):
    """150 real stocks' days shuffled in 21-day blocks, each with the same average return and a made-up
    value score, plus the pattern. Everything is above cash, so cash earns nothing."""
    rng, size = np.random.default_rng(seed), 252 + TRAIN + TEST
    real = panel["returns"].loc[FAKE_FROM:]
    real = real.loc[:, real.notna().all() & panel["scores"].notna().any()]  # as traded: stocks that get scored
    names = rng.choice(real.shape[1], STOCKS, replace=False)
    cash, economy = panel["cash"].loc[FAKE_FROM:].to_numpy(), panel["economy"].diff().loc[FAKE_FROM:].to_numpy()
    level = (real.mean() - cash.mean()).mean()
    base = real.to_numpy()[:, names]
    starts = rng.integers(0, len(base) - 21, size // 21 + 1)
    rows = np.concatenate([np.arange(s, s + 21) for s in starts])[:size]
    returns = np.maximum(base[rows] - base.mean(axis=0) + level, -0.95)
    z = [rng.normal(size=STOCKS)]
    for _ in range(size // 21):
        z.append(KEEP * z[-1] + np.sqrt(1 - KEEP ** 2) * rng.normal(size=STOCKS))
    score = np.repeat(np.clip(CENTRE + SPREAD * np.array(z), 0, 100), 21, axis=0)[:size]
    market = v4.Market(returns, score, panel["spy"].loc[FAKE_FROM:].to_numpy()[rows] - cash[rows],
                       np.cumsum(economy[rows] - economy.mean(axis=0), axis=0), np.zeros(size))
    vol = base.std(axis=0)
    if drift:
        for day in range(127, size):
            push = drift * vol * signal(market, day - 1, pattern)
            market.returns[day] += push - push.mean()
            market.price[day] = market.price[day - 1] * (1 + market.returns[day])
        market = v4.Market(market.returns, score, market.spy, market.economy, market.cash)
    return market, vol


def fake_result(panel, seed, pattern, drift, with_models):
    torch.set_num_threads(1)
    market, vol = fake_market(panel, seed, pattern, drift)
    first, last = 252 + TRAIN, len(market.returns)
    lessons = v4.Lessons(market, np.arange(252, last, v4.WEEK))
    weekly = {int(d) for d in lessons.days if d >= first}
    average = float(np.nanmean(lessons.earned[lessons.days < first - 21]))

    def score(decide):
        return sharpe(v4.play(market, decide, first, last)[0])

    def knows_the_rule(day, i):
        push = v4.WEEK * drift * vol * signal(market, day, pattern)
        return np.array(FADE)[:, None] * (push - push.mean()), average

    base = score(v4.control(market, weekly))
    row = {"seed": seed, "control": base, "down": 1 - market.up[first:].mean(),
           "rule": score(v4.planner(market, lessons, knows_the_rule)) - base,
           "plain": score(v4.PlainRule(market, weekly)) - base}
    if with_models:
        for name, model in MODELS.items():
            agent = v4.Agent(model).fit(lessons, first - 1)
            row[name] = score(v4.planner(market, lessons,
                                         lambda day, i: (agent.expected(lessons, i), agent.average))) - base
            row[f"{name} trust"] = agent.trust
    return row


def fake(seeds, pattern, drift, with_models=True, processes=4):
    """Every fake market's result, the seeds shared between a few processes."""
    seeds = [str(s) for s in seeds]
    running = [subprocess.Popen([sys.executable, "-m", "scripts.muzero_v4_checks", "part", pattern, str(drift),
                                 str(int(with_models)), *seeds[i::processes]], stdout=subprocess.PIPE)
               for i in range(processes)]
    outputs = [p.communicate()[0] for p in running]
    if any(p.returncode for p in running):
        raise RuntimeError("a part failed")
    return pd.DataFrame([row for out in outputs for row in json.loads(out)]).sort_values("seed")


def week_ends(days, since):
    """The last session of every week from `since`."""
    week = days.to_period("W")
    last = [i for i in range(len(days)) if i + 1 == len(days) or week[i] != week[i + 1]]
    return [i for i in last if days[i] >= pd.Timestamp(since)]


def real_market(panel):
    """The panel as a Market. A month-end's scores are known at that day's close."""
    days = panel["returns"].index
    score = panel["scores"].reindex(days, method="ffill")
    return days, v4.Market(panel["returns"].to_numpy(), score.to_numpy(), panel["spy"].to_numpy(),
                           panel["economy"].to_numpy(), panel["cash"].to_numpy())


def kelly_sized(excess, years):
    """From 2018: each January, the cautious Kelly size of the strategy's own results since 2015."""
    sized = excess[years >= 2018].copy()
    for year in range(2018, years.max() + 1):
        past = excess[years < year]
        size = kelly_report({"a": past}, np.zeros(len(past)), 1000, 20, 0)["a"]["cautious"]
        sized[years[years >= 2018] == year] *= size
    return sized


def real(name):
    torch.set_num_threads(4)
    days, market = real_market(pd.read_pickle(PANEL))
    lessons = v4.Lessons(market, week_ends(days, "2012-01-01"))
    weekly = week_ends(days, "2015-01-01")
    first, last, agents = weekly[0], len(days), {}

    def forecast(day, i):
        year = days[day].year
        if year not in agents:
            agents[year] = v4.Agent(MODELS[name]).fit(lessons, int(np.flatnonzero(days.year < year)[-1]))
        return agents[year].expected(lessons, i), agents[year].average

    runs = {}
    for label, times in (("", 1), (", double costs", 2)):
        cost, borrow = v4.COST * times, v4.BORROW * times
        runs["control" + label] = v4.play(market, v4.control(market, set(weekly)), first, last, cost, borrow)
        runs["plain" + label] = v4.play(market, v4.PlainRule(market, set(weekly)), first, last, cost, borrow)
        model = v4.planner(market, lessons, forecast, cost, borrow)
        runs[name + label] = v4.play(market, model, first, last, cost, borrow)
    spy = (market.spy - market.cash)[first:last]
    runs["SPY"] = np.array([spy, spy * 0, spy * 0])
    dates, cash = days[first:last], market.cash[first:last]
    pd.to_pickle({"runs": runs, "dates": dates, "cash": cash, "trust": {y: a.trust for y, a in agents.items()}},
                 "data/raw/muzero_v4/check2.pkl")
    early, crash = np.asarray(dates <= "2020-12-31"), np.asarray(dates.year == 2022)
    for key, (r, side, traded) in runs.items():
        wealth = np.cumprod(1 + r + cash)
        alpha, t = alpha_and_t(r, spy)
        beta = np.cov(r, spy)[0, 1] / spy.var(ddof=1)
        fall = (wealth / np.maximum.accumulate(wealth) - 1).min()
        print(f"{key}\n    Sharpe {sharpe(r):.3f} | halves {sharpe(r[early]):.3f} {sharpe(r[~early]):.3f} | "
              f"{wealth[-1] ** (252 / len(r)) - 1:.1%} a year, worst fall {fall:.1%} | "
              f"alpha {alpha:+.1%} (t {t or 0:+.1f}) beta {beta:.2f}\n    a year above cash: long side "
              f"{(r - side).mean() * 252:+.2%}, short side {side.mean() * 252:+.2%}, without 2022 "
              f"{side[~crash].mean() * 252:+.2%} | traded {traded.mean() * 252:.1f}x a year")
    draws = block_bootstrap({k: runs[k][0] for k in ("control", "plain", name)}, 5000, 20, 0)
    for key in ("plain", name):
        active = runs[key][0] - runs["control"][0]
        print(key, "minus control: 95% interval of the Sharpe difference",
              np.round(interval(draws[key] - draws["control"]), 3),
              f"information ratio {sharpe(active) if active.std() else 0:.2f}")
    print("trust", {year: round(agent.trust, 2) for year, agent in agents.items()})
    print("market down on", len([d for d in weekly if not market.up[d]]), "of", len(weekly), "weeks")
    series = {k: runs[k][0] for k in ("control", "plain", name, "SPY")}
    series["plain, short side"], series[name + ", short side"] = runs["plain"][1], runs[name][1]
    traded = {k: v for k, v in series.items() if v.std() > 0}
    for key, row in kelly_report(traded, cash, 2000, 20, 0).items():
        print("Kelly", key,
              f"full {row['full']:.1f} ({row['ci'][0]:.1f} to {row['ci'][1]:.1f}), cautious {row['cautious']:.0%}")
    years = np.asarray(dates.year)
    for key in ("control", "plain", name, "SPY"):
        sized = kelly_sized(series[key], years)
        print("Kelly-sized", key, f"Sharpe {sharpe(sized) if sized.std() else 0:.2f} against "
              f"{sharpe(series[key][years >= 2018]):.2f}, {sized.mean() * 252:+.1%} a year above cash")
    futures = monte_carlo({k: series[k] + cash for k in ("control", "plain", name, "SPY")}, 2000, 20, 0)["horizons"]
    for horizon, rows in futures.items():
        print("Monte Carlo", horizon,
              {k: f"loss {v['p_loss']:.0%}, 20% fall {v['p_drawdown_20']:.0%}" for k, v in rows.items()})
    long = week_ends(days, "2012-01-01")
    r = v4.play(market, v4.PlainRule(market, set(long)), long[0], last)[0]
    print(f"plain rule from 2012: Sharpe {sharpe(r):.2f}, SPY {sharpe((market.spy - market.cash)[long[0]:last]):.2f}")
    by_year = pd.DataFrame({k: runs[k][0] + cash for k in ("control", "plain", name, "SPY")}, index=dates)
    print((by_year.groupby(by_year.index.year).apply(lambda y: (1 + y).prod() - 1) * 100).round(1).to_string())


def main():
    command, options = sys.argv[1], sys.argv[2:]
    if command == "part":
        panel = pd.read_pickle(PANEL)
        print(json.dumps([fake_result(panel, int(s), options[0], float(options[1]), options[2] == "1")
                          for s in options[3:]]))
    elif command == "real":
        real(options[0])
    elif command == "calibrate":
        for pattern in ("straight", "market"):
            for drift in [float(a) for a in options] or [DRIFT[pattern]]:
                result = fake(range(2000, 2040), pattern, drift, False)
                print(pattern, drift, describe("knows the rule", result["rule"]),
                      describe("plain rule", result["plain"]), flush=True)
    elif command == "fake":
        for pattern in options[1:] or DRIFT:
            result = fake(range(1000, 1010) if options[0] == "dev" else range(40), pattern, DRIFT[pattern])
            print(f"{pattern}: gain in Sharpe ratio over the control ({result['control'].mean():.2f}); "
                  f"market down {result['down'].mean():.0%} of days")
            for name in ("rule", "plain", *MODELS):
                trust = f" trust {result[name + ' trust'].mean():.2f}" if name in MODELS else ""
                print(describe(name, result[name]) + trust)
            print(describe("network - linear", result["network"] - result["linear"]), flush=True)


if __name__ == "__main__":
    main()
