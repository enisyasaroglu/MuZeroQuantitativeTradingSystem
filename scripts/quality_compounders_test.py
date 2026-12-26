"""
The historical test of Quality Compounders (docs/evaluations/quality_compounders.md).

    python -m scripts.quality_compounders_test data   # download, once
    python -m scripts.quality_compounders_test run
"""

import pickle
import sys
from datetime import date

import numpy as np
import pandas as pd

from scripts.muzero_v3_checks import sharpe
from src.service import quality_compounders as qc
from src.service.alternative import fred_fetcher
from src.service.analytics import alpha_and_t
from src.service.evaluation import block_bootstrap, interval, kelly_report, monte_carlo
from src.service.fundamentals import Edgar
from src.service.market_data import YahooMarketData
from src.service.universe import INSTRUMENTS
from src.service.valuation import fetch_facts
from src.service.valuation_backtest import month_ends, scores_on, yield_panel

FACTS, PANEL = "data/raw/buffett/facts.pkl", "data/raw/buffett/panel.pkl"
# Two spin-off days Yahoo adjusts wrongly, and what the shares really returned (Amendment 2).
REPAIRS = {("DHR", "2016-07-05"): 71.276596 / 68.771202, ("VTR", "2015-08-18"): (1 - 0.236) / 0.8757 ** 2}
FIRST, FIRST_REVIEW, END = "2008-01-01", "2013-12-01", "2026-12-24"


def download():
    """Company figures, prices, and the valuation agent's scores and yields at each month-end. The scores
    compare a stock with every peer in the list, as the live agent does; only S&P 500 members are bought."""
    stocks, failed = [i for i in INSTRUMENTS if i.kind == "stock"], []

    def note(line):
        print(line, flush=True)
        if "download failed" in line:
            failed.append(line)
    facts = fetch_facts(Edgar(), stocks, note)
    if len(failed) > 0.02 * len(stocks):  # failed downloads must not pass for a test on fewer stocks
        sys.exit(f"{len(failed)} stocks' SEC downloads failed. Run it again.")
    with open(FACTS, "wb") as handle:
        pickle.dump(facts, handle)
    prices = YahooMarketData().history(sorted(facts) + ["SPY"], date.fromisoformat(FIRST), date.fromisoformat(END))
    days, sectors = prices.close.index, {i.ticker: i.sector for i in stocks}
    dates = [pd.Timestamp(d) for d in month_ends(days)][:-1]  # December 2026 has not ended
    yields = yield_panel(facts, prices.close, prices.splits, sectors, dates)
    scores = {d: scores_on(yields, dates, i, sectors) for i, d in enumerate(dates) if d >= pd.Timestamp(FIRST_REVIEW)}
    cash = fred_fetcher()("DTB3", "1999-01-01", END).reindex(days).ffill().shift(1).bfill() / 100 / 252
    pd.to_pickle({"adjusted": prices.adjusted, "cash": cash, "scores": scores,
                  "yields": {d: yields[d] for d in scores}}, PANEL)
    print(len(days), "days;", len(facts), "stocks;", len(scores), "month-ends")


class Market:
    """Everything known at each review, and prices to trade at."""

    def __init__(self, facts, panel, barred=(), without_sector=None):
        members = {i.ticker: i.sector for i in INSTRUMENTS if i.kind == "stock" and i.group == "S&P 500"}
        prices = panel["adjusted"].ffill()
        for (ticker, day), growth in REPAIRS.items():
            at = prices.index.get_loc(day)
            path = prices[ticker].to_numpy().copy()
            path[:at] *= path[at] / path[at - 1] / growth
            prices[ticker] = path
        self.days, self.prices = prices.index, prices.to_numpy()
        self.column = {t: k for k, t in enumerate(prices.columns)}
        self.sectors = {t: s for t, s in members.items() if t in facts and t in self.column and t not in barred
                        and t not in qc.EXCLUDED and s != without_sector}
        self.dates = [d for d in panel["scores"] if d.month % 3 == 0]
        self.reviews = [self.days.get_loc(d) for d in self.dates]
        self.scores, self.yields = ([panel[k][d] for d in self.dates] for k in ("scores", "yields"))
        self.reports = [{t: qc.annual_reports(facts[t], d.date()) for t in self.sectors
                         if np.isfinite(self.prices[day, self.column[t]])} for d, day in zip(self.dates, self.reviews)]
        self.judged = [[t for t, r in reports.items() if qc.judgeable(r, self.sectors[t] == qc.FINANCIALS)]
                       for reports in self.reports]

    def simulate(self, decide, cost=qc.TRADE_COST):
        return qc.simulate(self.prices, self.column, self.reviews, decide, cost)

    def orders(self):
        """The strategy's (sold, bought) at each review. They do not depend on weights or costs."""
        book, held, out = qc.Portfolio(self.sectors), [], []
        for k in range(len(self.reviews)):
            sold, bought = book.review(held, self.reports[k], self.scores[k], self.yields[k])
            held = [t for t in held if t not in sold] + bought
            out.append((sold, bought))
        return out

    def control(self, k, then, now):
        return dict.fromkeys(self.judged[k], 1 / len(self.judged[k]))

    def random_orders(self, orders, rng):
        """The same orders with each company bought swapped for a random judged one from its sector."""
        stand_in, out = {}, []
        for k, (sold, bought) in enumerate(orders):
            gone = [stand_in.pop(t) for t in sold]
            for t in bought:
                pool = [x for x in self.judged[k] if self.sectors[x] == self.sectors[t]
                        and x not in stand_in.values() and x not in gone]
                stand_in[t] = pool[rng.integers(len(pool))]
            out.append((gone, [stand_in[t] for t in bought]))
        return out


def follow(orders):
    return lambda k, then, now: qc.resize(then, now, *orders[k])


def run(facts_path=FACTS, panel_path=PANEL, copies=1000):
    with open(facts_path, "rb") as handle:
        facts = pickle.load(handle)
    panel = pd.read_pickle(panel_path)
    market = Market(facts, panel)
    first = market.reviews[0] + 1
    dates, cash = market.days[first:], panel["cash"].to_numpy()[first:]
    early = np.asarray(dates <= "2020-06-30")
    orders = market.orders()

    def buy_and_hold(ticker):
        path = market.prices[first - 1:, market.column[ticker]]
        r = path[1:] / path[:-1] - 1
        r[0] = -qc.TRADE_COST  # bought at the first close
        return r

    returns, profit, traded = market.simulate(follow(orders))
    series = {"strategy": returns, "control": market.simulate(market.control)[0], "SPY": buy_and_hold(qc.SPY),
              "Berkshire": buy_and_hold("BRK-B")}
    twice = {"strategy": market.simulate(follow(orders), 2 * qc.TRADE_COST)[0],
             "control": market.simulate(market.control, 2 * qc.TRADE_COST)[0]}

    def yearly(r):
        return np.prod(1 + r) ** (252 / len(r)) - 1

    def fall(r):
        wealth = np.cumprod(1 + r)
        return (wealth / np.maximum.accumulate(wealth) - 1).min()

    def line(name, r):
        excess = r - cash
        alpha, t = alpha_and_t(excess, series["SPY"] - cash)
        beta = np.cov(excess, series["SPY"] - cash)[0, 1] / (series["SPY"] - cash).var(ddof=1)
        print(f"{name}: Sharpe {sharpe(excess):.3f} | halves {sharpe(excess[early]):.3f} {sharpe(excess[~early]):.3f} "
              f"| {yearly(r):.1%} a year, volatility {r.std() * 252 ** 0.5:.1%}, worst fall {fall(r):.1%} | "
              f"alpha {alpha:+.1%} (t {t or 0:+.1f}) beta {beta:.2f}")

    print(dates[0].date(), "to", dates[-1].date(), "|", len(orders), "reviews | judged",
          len(market.judged[0]), "to", len(market.judged[-1]))
    for name, r in series.items():
        line(name, r)
    for name, r in twice.items():
        line(name + ", double costs", r)
    rng = np.random.default_rng(0)
    others = [market.simulate(follow(market.random_orders(orders, rng)))[0] for _ in range(copies)]
    luck = np.array([sharpe(r - cash) for r in others])
    mine = sharpe(returns - cash)
    print(f"random portfolios: beats {(mine > luck).mean():.1%} on Sharpe (median {np.median(luck):.3f}, 95th "
          f"{np.quantile(luck, 0.95):.3f}); {(yearly(returns) > np.array([yearly(r) for r in others])).mean():.1%} on "
          f"return (median {np.median([yearly(r) for r in others]):.1%})")

    excess = {k: r - cash for k, r in series.items()}
    draws = block_bootstrap(excess, 5000, 20, 0)
    active = returns - series["control"]
    print("Sharpe minus control: 95% interval", np.round(interval(draws["strategy"] - draws["control"]), 3),
          f"| tracking {active.std() * 252 ** 0.5:.1%}, a year {active.mean() * 252:+.1%}, "
          f"t {active.mean() / active.std() * len(active) ** 0.5:.2f}")
    print("Sharpe minus SPY: 95% interval", np.round(interval(draws["strategy"] - draws["SPY"]), 3))
    for key, row in kelly_report(excess, cash, 2000, 20, 0).items():
        print(f"Kelly {key}: full {row['full']:.1f} ({row['ci'][0]:.1f} to {row['ci'][1]:.1f}), "
              f"cautious {row['cautious']:.0%}")
    for horizon, rows in monte_carlo(series, 2000, 20, 0)["horizons"].items():
        print("Monte Carlo", horizon,
              {k: f"loss {v['p_loss']:.0%}, 20% fall {v['p_drawdown_20']:.0%}" for k, v in rows.items()})
    by_year = pd.DataFrame(series, index=dates)
    print((by_year.groupby(by_year.index.year).apply(lambda y: (1 + y).prod() - 1) * 100).round(1).to_string())

    no_tech = Market(facts, panel, without_sector="Information Technology")
    line("without technology", no_tech.simulate(follow(no_tech.orders()))[0])
    line("control without technology", no_tech.simulate(no_tech.control)[0])
    best = sorted((t for t in profit if t != qc.SPY), key=lambda t: -profit[t])[:5]
    line("without " + " ".join(best), (lambda m: m.simulate(follow(m.orders()))[0])(Market(facts, panel, barred=best)))
    total = sum(profit.values())
    print("share of profit:", {t: f"{profit[t] / total:.0%}" for t in [*best, qc.SPY]})

    opened, spells = {}, []
    for k, (sold, bought) in enumerate(orders):
        spells += [(t, opened.pop(t), market.dates[k]) for t in sold]
        opened.update(dict.fromkeys(bought, market.dates[k]))
    spells += [(t, start, None) for t, start in opened.items()]
    years = len(returns) / 252
    print(f"sold {sum(len(s) for s, _ in orders) / years:.1f} a year; held on average "
          f"{np.mean([((e or dates[-1]) - s).days / 365.25 for _, s, e in spells]):.1f} years; "
          f"traded {sum(traded[1:]) / years:.0%} of the portfolio a year; companies held "
          f"{min(np.cumsum([len(b) - len(s) for s, b in orders]))} at the fewest")
    for t, start, end in sorted(spells, key=lambda s: (s[1], s[0])):
        print(f"  {t:6} {market.sectors[t]:24} {start:%b %Y} to {f'{end:%b %Y}' if end else 'now'}"
              f"  {profit.get(t, 0) / total:+.1%} of the profit")
    pd.to_pickle({"dates": dates, "cash": cash, "series": series, "orders": orders, "luck": luck,
                  "review_dates": market.dates}, "data/raw/buffett/result.pkl")


if __name__ == "__main__":
    {"data": download, "run": run}[sys.argv[1]]()
