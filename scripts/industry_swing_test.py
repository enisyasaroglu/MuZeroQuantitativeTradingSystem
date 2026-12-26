"""
The historical test of Industry Swing (docs/evaluations/industry_swing.md).

    python -m scripts.industry_swing_test data   # sector funds and bill rate; French's two files are downloaded by hand
    python -m scripts.industry_swing_test run
"""

import sys
import zipfile
from datetime import date
from io import StringIO

import numpy as np
import pandas as pd

from src.service import industry_swing as swing
from src.service.alternative import fred_fetcher
from src.service.analytics import alpha_and_t
from src.service.evaluation import block_bootstrap, interval, kelly_report, monte_carlo
from src.service.market_data import YahooMarketData

FOLDER = "data/raw/industry_swing/"
FUNDS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
END = "2026-12-24"
CRASHES = {"Sep 1929 to Jun 1932": ("1929-09", "1932-06"), "rebound, Jul 1932 to Dec 1933": ("1932-07", "1933-12"),
           "1937": ("1937", "1937"), "1973 to 1974": ("1973", "1974"), "1987": ("1987", "1987"),
           "2000 to 2002": ("2000", "2002"), "2008": ("2008", "2008"), "rebound, 2009": ("2009", "2009"),
           "2020": ("2020", "2020"), "2022": ("2022", "2022")}


def download():
    prices = YahooMarketData().history([*FUNDS, "SPY"], date(1998, 12, 1), date.fromisoformat(END)).adjusted
    if prices[FUNDS].loc["1998-12-22":].isna().any().any():
        sys.exit("Yahoo returned gaps. Run it again.")
    bills = fred_fetcher()("DTB3", "1998-01-01", END).reindex(prices.index).ffill().shift(1).bfill() / 100 / 252
    pd.to_pickle({"prices": prices, "cash": bills}, FOLDER + "funds.pkl")
    print(prices.shape, prices.index[0].date(), prices.index[-1].date())


def french(name):
    """The first table of one of French's daily files, as fractions."""
    with zipfile.ZipFile(f"{FOLDER}french/{name}_daily_CSV.zip") as archive:
        lines = archive.read(archive.namelist()[0]).decode("latin1").splitlines()
    head = next(i for i, line in enumerate(lines) if line.startswith(","))
    end = next(i for i in range(head + 1, len(lines)) if not lines[i][:8].isdigit())
    table = pd.read_csv(StringIO("\n".join(lines[head:end])), index_col=0)
    table.index = pd.to_datetime(table.index.astype(str))
    if (table <= -99).any().any():
        raise ValueError("missing data")
    return table / 100


def load():
    """Each period: returns by industry, the market's, the bill rate, and the first and last day."""
    industries, factors = french("12_Industry_Portfolios"), french("F-F_Research_Data_Factors")
    if not industries.index.equals(factors.index):
        raise ValueError("the two files cover different days")
    library = (industries, factors["Mkt-RF"] + factors["RF"], factors["RF"])
    saved = pd.read_pickle(FOLDER + "funds.pkl")
    moves = saved["prices"].pct_change(fill_method=None).loc["1998-12-23":]
    funds = (moves[FUNDS], moves["SPY"], saved["cash"].reindex(moves.index))
    return {"1927-1963": (*library, "1927-07-01", "1963-06-30"), "1963-1998": (*library, "1963-07-01", "1998-12-31"),
            "2000-2026": (*funds, "2000-01-01", END), "2000-2026, 12 industries": (*library, "2000-01-01", END)}


def last_sessions(days, start, end, frequency):
    """The last session of each week or month, from the last one before `start`."""
    group = days.to_period(frequency)
    ends = [i for i in range(len(days) - 1) if group[i] != group[i + 1] and days[i] <= pd.Timestamp(end)]
    before = [i for i in ends if days[i] < pd.Timestamp(start)][-1]
    return [i for i in ends if i >= before]


class Period:
    def __init__(self, returns, market, cash, start, end):
        self.names, self.days = list(returns.columns), returns.index
        self.returns, self.cash = returns.to_numpy(), cash.to_numpy()
        self.last = int(np.flatnonzero(self.days <= pd.Timestamp(end))[-1])
        self.weeks, self.months = (last_sessions(self.days[:self.last + 1], start, end, f) for f in ("W", "M"))
        self.first = self.weeks[0] + 1
        self.dates = self.days[self.first:self.last + 1]
        self.year = len(self.dates) / ((self.dates[-1] - self.dates[0]).days / 365.25)
        self.signals = swing.signals(self.returns)
        if np.isnan(self.signals.score[self.weeks]).any():
            raise ValueError("not enough history before the first check")
        self.rate = self.cash[self.first:self.last + 1]
        self.market = market.to_numpy()[self.first:self.last + 1].copy()
        self.market[0] = -swing.COST  # bought at the first close

    def simulate(self, orders, cost=swing.COST):
        return swing.simulate(self.returns, self.cash, orders, self.last, self.year, cost)

    def weights(self, long, short):
        w = np.zeros(len(self.names))
        w[long], w[short] = swing.LONG, -swing.SHORT
        return w

    def strategy(self, shorts, lookbacks=swing.LOOKBACKS):
        s = self.signals if lookbacks == swing.LOOKBACKS else swing.signals(self.returns, lookbacks)
        return swing.decide(s, self.weeks, shorts)

    def orders(self, decisions):
        return [(day, self.weights(long, short)) for day, long, short in decisions]

    def everything(self):
        n = len(self.names)
        checks = [self.weeks[0], *(m for m in self.months if m > self.weeks[0])]
        return [(day, np.full(n, 1 / n)) for day in checks]

    def timing(self):
        out, held = [], None
        for day in self.weeks:
            above = self.signals.above[day]
            if held is None or (above != held).any():
                out.append((day, above / len(self.names)))
            held = above
        return out

    def random(self, decisions, copies, seed):
        """Each industry bought (or sold short) swapped for a random one on the same side of its average."""
        rng, tables = np.random.default_rng(seed), [np.zeros((copies, len(self.names))) for _ in decisions]
        for c in range(copies):
            now = ({}, {})
            for k, (day, *sides) in enumerate(decisions):
                above = self.signals.above[day]
                for stand_in, names, allowed, size in zip(now, sides, (above, ~above), (swing.LONG, -swing.SHORT)):
                    for i in [i for i in stand_in if i not in names]:
                        del stand_in[i]
                    for i in names:
                        if i not in stand_in:
                            taken = {*now[0].values(), *now[1].values()}
                            pool = [x for x in np.flatnonzero(allowed) if x not in taken]
                            if not pool:  # every one is taken, on the other side: keep the real one's place empty
                                continue
                            stand_in[i] = pool[rng.integers(len(pool))]
                    tables[k][c, list(stand_in.values())] = size
        return [(day, w) for (day, *_), w in zip(decisions, tables)]


def sharpe(excess, year):
    return excess.mean(axis=0) / excess.std(axis=0, ddof=1) * year ** 0.5


def yearly(r, year):
    return np.prod(1 + r, axis=0) ** (year / len(r)) - 1


def fall(r):
    wealth = np.concatenate([[1.0], np.cumprod(1 + r)])
    return (wealth / np.maximum.accumulate(wealth) - 1).min()


def monthly_t(side, dates):
    months = pd.Series(side, dates).groupby(dates.to_period("M")).sum()
    return months.mean() / months.std() * len(months) ** 0.5


def run(copies=1000, periods=None):
    periods = {name: Period(*parts) for name, parts in (periods or load()).items()}
    judged = [name for name in periods if "12 industries" not in name]
    joined = {}
    for number, (name, p) in enumerate(periods.items()):
        plans = {"Long": p.strategy(False), "Long and short": p.strategy(True)}
        benchmark = "SPY" if name.startswith("2000") and name in judged else "US market"
        print(f"\n=== {name}: {p.dates[0].date()} to {p.dates[-1].date()}, {p.year:.0f} sessions a year")
        series, sides = {}, {}
        for label, times in (("", 1), (", double costs", 2)):
            books = {**{k: p.orders(v) for k, v in plans.items()}, "All industries": p.everything(),
                     "Same timing": p.timing()}
            for key, orders in books.items():
                r, side, traded = (x[:, 0] for x in p.simulate(orders, times * swing.COST))
                series[key + label], sides[key + label] = r, side
                excess, market = r - p.rate, p.market - p.rate
                alpha, t = alpha_and_t(excess, market)
                text = f"{key + label}: Sharpe {sharpe(excess, p.year):.3f}"
                if times == 1:
                    text += (f" | {yearly(r, p.year):.1%} a year, volatility {r.std() * p.year ** 0.5:.1%}, worst fall "
                             f"{fall(r):.1%} | alpha {alpha * p.year / 252:+.1%} (t {t or 0:+.1f}) beta "
                             f"{np.cov(excess, market)[0, 1] / market.var(ddof=1):.2f} | traded "
                             f"{traded[1:].sum() / len(r) * p.year:.1f}x a year")
                print(text)
        print(f"{benchmark}: Sharpe {sharpe(p.market - p.rate, p.year):.3f} | {yearly(p.market, p.year):.1%} a year, "
              f"worst fall {fall(p.market):.1%}")
        short = sides["Long and short"]
        print(f"short side: {short.mean() * p.year:+.2%} a year, t {monthly_t(short, p.dates):.2f}")
        for crash, (a, b) in CRASHES.items():
            part = pd.Series(short, p.dates).loc[a:b]
            if len(part):
                print(f"   {crash}: {part.sum():+.1%}", end="")
        print()
        for lookback in swing.LOOKBACKS:
            r = p.simulate(p.orders(p.strategy(False, (lookback,))))[0][:, 0]
            print(f"   Long on {lookback} days alone: Sharpe {sharpe(r - p.rate, p.year):.3f}, {yearly(r, p.year):.1%}")
        by_decade = pd.DataFrame({k: series[k] for k in books} | {benchmark: p.market}, index=p.dates)
        print(by_decade.groupby(p.dates.year // 10 * 10).apply(
            lambda x: ((1 + x).prod() ** (p.year / len(x)) - 1) * 100).round(1).to_string())
        if name in judged:
            for key, decisions in plans.items():
                luck = p.simulate(p.random(decisions, copies, number))[0] - p.rate[:, None]
                own = series[key] - p.rate
                print(f"{key}: beats {(sharpe(own, p.year) > sharpe(luck, p.year)).mean():.1%} of random portfolios "
                      f"(median {np.median(sharpe(luck, p.year)):.3f})")
                joined.setdefault(key, []).append((own, luck))
            joined.setdefault("short", []).append(pd.Series(short, p.dates))
            joined.setdefault("excess", []).append({k: series[k] - p.rate for k in books})
        if benchmark == "SPY":
            excess = {k: series[k] - p.rate for k in books} | {"SPY": p.market - p.rate}
            for key, row in kelly_report(excess, p.rate, 2000, 20, 0).items():
                print(f"Kelly {key}: full {row['full']:.1f} ({row['ci'][0]:.1f} to {row['ci'][1]:.1f}), "
                      f"cautious {row['cautious']:.0%}")
            paths = {k: series[k] for k in books} | {"SPY": p.market}
            for horizon, rows in monte_carlo(paths, 2000, 20, 0)["horizons"].items():
                print("Monte Carlo", horizon,
                      {k: f"loss {v['p_loss']:.0%}, 20% fall {v['p_drawdown_20']:.0%}" for k, v in rows.items()})

    print("\n=== the three periods joined")
    years = sum((periods[n].dates[-1] - periods[n].dates[0]).days / 365.25 for n in judged)
    excess = {k: np.concatenate([e[k] for e in joined["excess"]]) for k in joined["excess"][0]}
    year = len(excess["Long"]) / years
    draws = block_bootstrap(excess, 5000, 20, 0)
    for key in ("Long", "Long and short"):
        own, luck = (np.concatenate([pair[i] for pair in joined[key]]) for i in (0, 1))
        chances = sharpe(luck, year)
        print(f"{key}: Sharpe {sharpe(own, year):.3f}, beats {(sharpe(own, year) > chances).mean():.1%} of random "
              f"portfolios (median {np.median(chances):.3f}, 95th {np.quantile(chances, 0.95):.3f})")
        for control in ("All industries", "Same timing"):
            print(f"   minus {control} ({sharpe(excess[control], year):.3f}): 95% interval "
                  f"{np.round(np.array(interval(draws[key] - draws[control])) * (year / 252) ** 0.5, 3)}")
    short = pd.concat(joined["short"])
    print(f"short side: {short.sum() / years:+.2%} a year, t {monthly_t(short.to_numpy(), short.index):.2f}")
    return periods


if __name__ == "__main__":
    if sys.argv[1] == "data":
        download()
    else:
        run()
