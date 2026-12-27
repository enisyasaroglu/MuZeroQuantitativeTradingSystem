"""
The two checks of MuZero version five (docs/evaluations/muzero_v5.md).

    python -m scripts.muzero_v5_checks practice   # practice markets 1000-1009, for tuning
    python -m scripts.muzero_v5_checks check1     # 40 new fake markets, once
    python -m scripts.muzero_v5_checks real       # check 2, once
"""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import torch

from scripts.industry_swing_test import CRASHES, FOLDER, french
from src.agents import muzero_v5 as v5
from src.service.analytics import alpha_and_t
from src.service.evaluation import block_bootstrap, interval, kelly_report, monte_carlo

# Fake markets: the log of a day's variance is the sum of a slow, a middle and a fast wave (variance and
# half-life in days), set to match how long wild weeks last in real data before July 1963.
WAVES = ((0.75, 750), (0.25, 40), (0.30, 5))
DAILY, MEAN = 0.0070, 0.08 / 252
LEARN, TRADE = 37 * 252, 20 * 252


def sharpe(excess, year=252):
    return excess.mean() / excess.std(ddof=1) * year ** 0.5


def fake_market(seed, pattern=True):
    """Returns above cash (cash earns nothing), and the true expected variance of each next week at each day."""
    rng, n = np.random.default_rng(seed), LEARN + TRADE
    waves = np.zeros((len(WAVES), n))
    for i, (size, half) in enumerate(WAVES):
        keep, shock = 0.5 ** (1 / half), rng.normal(size=n)
        waves[i, 0] = shock[0] * size ** 0.5
        for t in range(1, n):
            waves[i, t] = keep * waves[i, t - 1] + ((1 - keep ** 2) * size) ** 0.5 * shock[t]
    returns = MEAN + DAILY * np.exp(np.minimum(waves.sum(axis=0), 3) / 2) * rng.normal(size=n)
    if not pattern:
        rng.shuffle(returns)
        return returns, None
    ahead = np.zeros((n, v5.WEEKS * 5))
    for k in range(v5.WEEKS * 5):  # days 2.. after the check, as the order fills at the next close
        keep = np.array([0.5 ** ((k + 2) / half) for _, half in WAVES])
        spare = sum(size * (1 - a ** 2) for (size, _), a in zip(WAVES, keep))
        ahead[:, k] = DAILY ** 2 * np.exp(keep @ waves + spare / 2)
    return returns, ahead.reshape(n, v5.WEEKS, 5).sum(axis=2)


def fake_result(seed, pattern):
    """Gains in Sharpe ratio over the market in the 20 years after training: the trader who knows the
    true risk, the agent, and the simple rule."""
    torch.set_num_threads(1)
    returns, truth = fake_market(seed, pattern)
    cash, last = np.zeros(len(returns)), len(returns) - 1
    weeks = np.arange(4, len(returns) - 1, 5)
    old, new = weeks[weeks < LEARN], weeks[weeks >= LEARN]
    x = v5.inputs(returns, cash)
    gain, risk = v5.outcomes(returns[:LEARN], cash[:LEARN], old)
    agent = v5.Agent().fit(x[old], gain, risk).calibrate()
    chosen = {"agent": v5.choose(*agent.forecast(x[new]), agent.charge)}
    seen = old[old > v5.YEAR]
    chosen["rule"] = v5.simple_rule(returns, new, setting(returns, seen))
    if pattern:
        mean = np.full((len(weeks), v5.WEEKS), MEAN * 5)
        charge = v5.calibrate(mean[:len(seen)], truth[seen])
        chosen["knows"] = v5.choose(mean[:len(new)], truth[new], charge)
    market = v5.play(returns, cash, new[:1], [1.0], last)[0]
    out = {k: sharpe(v5.play(returns, cash, new, h, last)[0]) - sharpe(market) for k, h in chosen.items()}
    return {**{k: float(v) for k, v in out.items()}, "holding": float(chosen["agent"].mean()), "trust": agent.trust}


def setting(returns, weeks):
    """The simple rule's one setting: an average holding of 100% on these weeks."""
    low, high = 1e-4, 0.1
    for _ in range(40):
        middle = (low * high) ** 0.5
        low, high = (middle, high) if v5.simple_rule(returns, weeks, middle).mean() < 1 else (low, middle)
    return middle


def fake(seeds, pattern):
    seeds = [str(s) for s in seeds]
    running = [subprocess.Popen([sys.executable, "-m", "scripts.muzero_v5_checks", "part", str(int(pattern)),
                                 *seeds[i::6]], stdout=subprocess.PIPE) for i in range(6)]
    outputs = [p.communicate()[0] for p in running]
    if any(p.returncode for p in running):
        raise RuntimeError("a part failed")
    table = pd.DataFrame([row for out in outputs for row in json.loads(out)])
    print("with the pattern" if pattern else "nothing planted")
    for name in ("knows", "agent", "rule"):
        if name in table:
            g = table[name]
            print(f"  {name:6} gain {g.mean():+.3f} (t {g.mean() / g.std() * len(g) ** 0.5:+.1f})")
    print(f"  average holding {table['holding'].mean():.2f}, trust in return forecasts {table['trust'].mean():.2f}")
    return table


def week_ends(days, since, until):
    """The last session of each week, from the last one before `since`."""
    group = days.to_period("W")
    ends = [i for i in range(len(days) - 1) if group[i] != group[i + 1]]
    start = [i for i in ends if days[i] < pd.Timestamp(since)][-1]
    return np.array([i for i in ends if start <= i and days[i + 1] <= pd.Timestamp(until)])


def load():
    """Two periods: days, total returns, cash rate, start and end. Training always uses the first."""
    factors = french("F-F_Research_Data_Factors")
    library = (factors.index, (factors["Mkt-RF"] + factors["RF"]).to_numpy(), factors["RF"].to_numpy())
    saved = pd.read_pickle(FOLDER + "funds_spy_1993.pkl")
    return {"1963-1999": (*library, "1963-07-01", "1999-12-31"),
            "2000-2026": (saved.index, saved["SPY"].to_numpy(), saved["cash"].to_numpy(), "2000-01-01", "2026-12-24")}


def download():
    """SPY from its first day in January 1993, so its five-year peak is known by 2000."""
    from datetime import date

    from src.service.alternative import fred_fetcher
    from src.service.market_data import YahooMarketData

    price = YahooMarketData().history(["SPY"], date(1993, 1, 29), date(2026, 12, 24)).adjusted["SPY"].dropna()
    cash = fred_fetcher()("DTB3", "1992-12-01", "2026-12-24").reindex(price.index, method="ffill").shift(1) / 100 / 252
    table = pd.DataFrame({"SPY": price.pct_change(), "cash": cash}).dropna()
    table.to_pickle(FOLDER + "funds_spy_1993.pkl")
    print(len(table), table.index[0].date(), table.index[-1].date())


def train_until(day, charge=None):
    """An agent that has only seen the US market up to `day`."""
    days, returns, cash = load()["1963-1999"][:3]
    n = int((days < pd.Timestamp(day)).sum())
    days, returns, cash = days[:n], returns[:n], cash[:n]
    weeks = week_ends(days, "1927-07-01", day)
    agent = v5.Agent(charge).fit(v5.inputs(returns, cash)[weeks], *v5.outcomes(returns, cash, weeks))
    return agent if charge else agent.calibrate()


def _train(job):
    torch.set_num_threads(1)
    return train_until(*job)


def real():
    days, returns, cash = load()["1963-1999"][:3]
    first = train_until("1963-07-01")
    old = week_ends(days, "1927-07-01", "1963-06-30")
    rule = setting(returns, old)
    print(f"set before July 1963: charge for risk {first.charge:.2f}, simple rule {rule:.5f}, "
          f"trust in return forecasts {first.trust:.2f}")
    dates = [f"{y}-07-01" for y in range(1966, 2027, 3)]
    with ThreadPoolExecutor(6) as pool:
        agents = dict(zip(["1963-07-01", *dates], [first, *pool.map(_train, [(d, first.charge) for d in dates])]))
    print("trust by training date:", {d[:4]: round(a.trust, 2) for d, a in agents.items()})
    joined = {}
    for name, (days, returns, cash, start, end) in load().items():
        weeks = week_ends(days, start, end)
        last = int(np.flatnonzero(days <= pd.Timestamp(end))[-1])
        x = v5.inputs(returns, cash)[weeks]
        gain, risk = (np.zeros((len(weeks), v5.WEEKS)) for _ in range(2))
        each = np.zeros((v5.COPIES, len(weeks), v5.WEEKS, 2))
        for date, agent in agents.items():
            rows = days[weeks] >= pd.Timestamp(date) if date != "1963-07-01" else np.ones(len(weeks), bool)
            gain[rows], risk[rows] = agent.forecast(x[rows])
            with torch.no_grad():
                each[:, rows] = agent.network(agent._scaled(x[rows])).numpy()
        out = {}
        for times in (1, 2):
            cost = times * v5.COST
            chosen = {"MuZero": v5.choose(gain, risk, first.charge, cost),
                      "Without planning": v5.choose(gain, risk, first.charge, cost, weeks=1),
                      "Simple rule": v5.simple_rule(returns, weeks, rule), "Market": np.ones(1)}
            for key, holding in chosen.items():
                r, share = v5.play(returns, cash, weeks[:len(holding)], holding, last, cost)
                out[key, times] = r, share, holding
                if key == "MuZero":
                    level = share.mean()
                    out["Same holding", times] = *v5.play(returns, cash, weeks, np.full(len(weeks), level), last,
                                                          cost), [level]
        dates_held = days[weeks[0] + 1:last + 1]
        rate = cash[weeks[0] + 1:last + 1]
        year = len(rate) / ((dates_held[-1] - dates_held[0]).days / 365.25)
        market = out["Market", 1][0] - rate
        print(f"\n=== {name}: {dates_held[0].date()} to {dates_held[-1].date()}")
        for (key, times), (r, share, holding) in out.items():
            alpha, t = alpha_and_t(r - rate, market) if key != "Market" else (0, 0)
            changes = int((np.diff(holding) != 0).sum()) if len(holding) > 1 else 0
            label = key + (", double costs" if times == 2 else "")
            print(f"{label:32} {np.prod(1 + r) ** (year / len(r)) - 1:6.2%} a year, volatility "
                  f"{r.std() * year ** 0.5:5.1%}, Sharpe {sharpe(r - rate, year):.3f}, worst fall {fall(r):.1%}, "
                  f"holds {share.mean():.0%}, {changes / len(r) * year:.1f} changes a year, "
                  f"alpha {alpha * year / 252:+.1%} (t {t or 0:+.1f})")
        table = pd.DataFrame({k: out[k, 1][0] for k in ("MuZero", "Simple rule", "Same holding", "Market")}, dates_held)
        print((table.groupby(dates_held.year // 10 * 10).apply(lambda t: (1 + t).prod() ** (year / len(t)) - 1) * 100)
              .round(1).to_string())
        for crash, (a, b) in CRASHES.items():
            part = table.loc[a:b]
            if len(part) > 20:
                print(f"   {crash}: " + ", ".join(f"{k} {v:+.1%}" for k, v in ((1 + part).prod() - 1).items()))
        held = out["MuZero", 1][2]
        print("share of weeks at each holding:", {f"{h:.0%}": f"{(held == h).mean():.0%}" for h in v5.HOLDINGS})
        print("average correlation between the copies' risk forecasts:",
              np.corrcoef(each[:, :, 0, 1])[np.triu_indices(v5.COPIES, 1)].mean().round(2))
        excess = {k: r - rate for (k, times), (r, *_) in out.items() if times == 1}
        joined.setdefault("excess", []).append(excess)
        joined["years"] = joined.get("years", 0) + len(rate) / year
        if name.startswith("2000"):
            for key, row in kelly_report({k: excess[k] for k in ("MuZero", "Market")}, rate, 2000, 20, 0).items():
                print(f"Kelly {key}: full {row['full']:.1f}, cautious {row['cautious']:.0%}")
            paths = {k: out[k, 1][0] for k in ("MuZero", "Market")}
            for horizon, rows in monte_carlo(paths, 2000, 20, 0)["horizons"].items():
                print("Monte Carlo", horizon,
                      {k: f"loss {v['p_loss']:.0%}, 20% fall {v['p_drawdown_20']:.0%}" for k, v in rows.items()})
    both = {k: np.concatenate([e[k] for e in joined["excess"]]) for k in joined["excess"][0]}
    year = len(both["Market"]) / joined["years"]
    print("\n=== both periods joined, Sharpe:",
          {k: round(float(sharpe(v, year)), 3) for k, v in both.items()})
    draws = block_bootstrap(both, 5000, 20, 0)
    for other in ("Same holding", "Simple rule", "Market"):
        low, high = interval(draws["MuZero"] - draws[other])
        scale = (year / 252) ** 0.5
        print(f"MuZero minus {other}: 95% interval {low * scale:+.3f} to {high * scale:+.3f}")


def fall(r):
    wealth = np.r_[1.0, np.cumprod(1 + r)]
    return (wealth / np.maximum.accumulate(wealth) - 1).min()


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "data":
        download()
    elif what == "part":
        print(json.dumps([fake_result(int(seed), bool(int(sys.argv[2]))) for seed in sys.argv[3:]]))
    elif what == "real":
        real()
    else:
        seeds = range(1000, 1010) if what == "practice" else range(40)
        fake(seeds, True)
        fake(seeds, False)
