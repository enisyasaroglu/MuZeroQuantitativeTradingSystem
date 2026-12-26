"""
The historical test of Four Factor (docs/evaluations/four_factor.md).

    python -m scripts.four_factor_test data   # download, once; needs quality_compounders_test's company figures
    python -m scripts.four_factor_test run
"""

import pickle
import sys
from datetime import date

import numpy as np
import pandas as pd

from scripts.muzero_v3_checks import sharpe
from scripts.quality_compounders_test import FACTS
from src.service import four_factor as ff
from src.service.alternative import fred_fetcher
from src.service.analytics import alpha_and_t
from src.service.evaluation import block_bootstrap, interval, kelly_report, monte_carlo
from src.service.market_data import YahooMarketData
from src.service.quality_compounders import TRADE_COST, simulate
from src.service.universe import INSTRUMENTS
from src.service.valuation_backtest import month_ends, yield_panel

PANEL = "data/raw/four_factor/panel.pkl"
FIRST, FIRST_REVIEW, END = "2010-06-01", "2011-12-01", "2026-12-24"
SPY, FUNDS = "SPY", {"GSLC": "Goldman Sachs", "JPUS": "JP Morgan", "LRGF": "BlackRock"}


def download():
    """Prices, and each company's figures at each review from filings public by then."""
    with open(FACTS, "rb") as handle:
        facts = pickle.load(handle)
    sectors = {i.ticker: i.sector for i in INSTRUMENTS
               if i.kind == "stock" and i.group == "S&P 500" and i.ticker in facts}
    prices = YahooMarketData().history([*sorted(sectors), SPY, *FUNDS], date.fromisoformat(FIRST),
                                       date.fromisoformat(END))
    missing = [t for t in prices.close if prices.close[t].isna().all()]
    if missing:  # a failed download must not pass for a test on fewer companies
        sys.exit(f"Yahoo returned no prices for {missing}. Run it again.")
    days = prices.close.index
    reviews = [d for d in map(pd.Timestamp, month_ends(days)) if d.month % 3 == 0
               and pd.Timestamp(FIRST_REVIEW) < d < pd.Timestamp("2026-12-01")]  # December 2026 has not ended
    figures = yield_panel({t: facts[t] for t in sectors}, prices.close, prices.splits, sectors, reviews)
    cash = fred_fetcher()("DTB3", "1999-01-01", END).reindex(days).ffill().shift(1).bfill() / 100 / 252
    pd.to_pickle({"adjusted": prices.adjusted, "cash": cash, "figures": figures, "sectors": sectors}, PANEL)
    print(len(days), "days;", len(sectors), "companies;", len(reviews), "reviews")


def run(panel_path=PANEL, copies=1000):
    panel = pd.read_pickle(panel_path)
    sectors, prices = panel["sectors"], panel["adjusted"].ffill()
    days, column = prices.index, {t: k for k, t in enumerate(prices.columns)}
    table, dates = prices.to_numpy(), list(panel["figures"])
    reviews = [days.get_loc(d) for d in dates]
    ranks = []
    for d in dates:
        figures = {t: m for t, m in panel["figures"][d].items() if m and m.get("market_value")}
        ranks.append(ff.factor_ranks(ff.measures(figures, prices.loc[:d], sectors), sectors))

    def picks(factors=ff.FACTORS):
        out = []
        for r in ranks:
            out.append(ff.choose(r, out[-1] if out else [], sectors, factors))
        return out

    def follow(held, times=1):
        return simulate(table, column, reviews, lambda k, then, now: dict.fromkeys(held[k], 1 / len(held[k])),
                        times * TRADE_COST)

    def stand_ins(held, rng):
        """The same portfolio with each company bought swapped for a random ranked one from its sector."""
        now, out = {}, []
        for k, names in enumerate(held):
            gone = [now.pop(t) for t in list(now) if t not in names]
            for t in names:
                if t not in now:
                    pool = [x for x in ranks[k].index if sectors[x] == sectors[t] and x not in now.values()]
                    pool = [x for x in pool if x not in gone] or pool
                    now[t] = pool[rng.integers(len(pool))]
            out.append(list(now.values()))
        return out

    held, everyone = picks(), [list(r.index) for r in ranks]
    first = reviews[0] + 1
    when, cash = days[first:], panel["cash"].to_numpy()[first:]
    early = np.asarray(when <= "2019-06-30")
    path = table[first - 1:, column[SPY]]
    spy = path[1:] / path[:-1] - 1
    spy[0] = -TRADE_COST  # bought at the first close
    returns, _, traded = follow(held)
    control, _, control_traded = follow(everyone)
    series = {"strategy": returns, "control": control, "SPY": spy}

    def yearly(r):
        return np.prod(1 + r) ** (252 / len(r)) - 1

    def fall(r):
        wealth = np.cumprod(1 + r)
        return (wealth / np.maximum.accumulate(wealth) - 1).min()

    def line(name, r):
        excess, market = r - cash, spy - cash
        alpha, t = alpha_and_t(excess, market)
        beta = np.cov(excess, market)[0, 1] / market.var(ddof=1)
        print(f"{name}: Sharpe {sharpe(excess):.3f} | halves {sharpe(excess[early]):.3f} {sharpe(excess[~early]):.3f} "
              f"| {yearly(r):.1%} a year, volatility {r.std() * 252 ** 0.5:.1%}, worst fall {fall(r):.1%} | "
              f"alpha {alpha:+.1%} (t {t or 0:+.1f}) beta {beta:.2f}")

    print(when[0].date(), "to", when[-1].date(), "|", len(reviews), "reviews | ranked", len(everyone[0]), "to",
          len(everyone[-1]), "| held", min(map(len, held)), "to", max(map(len, held)))
    for name, r in series.items():
        line(name, r)
    line("strategy, double costs", follow(held, 2)[0])
    line("control, double costs", follow(everyone, 2)[0])
    years = len(returns) / 252
    print(f"traded a year: strategy {sum(traded[1:]) / years:.0%}, control {sum(control_traded[1:]) / years:.0%}; "
          f"companies replaced a review {np.mean([len(set(b) - set(a)) / len(b) for a, b in zip(held, held[1:])]):.0%}")
    rng = np.random.default_rng(0)
    others = [follow(stand_ins(held, rng))[0] for _ in range(copies)]
    luck, rich = np.array([sharpe(r - cash) for r in others]), np.array([yearly(r) for r in others])
    print(f"random portfolios: beats {(sharpe(returns - cash) > luck).mean():.1%} on Sharpe (median "
          f"{np.median(luck):.3f}, 95th {np.quantile(luck, 0.95):.3f}); {(yearly(returns) > rich).mean():.1%} on "
          f"return (median {np.median(rich):.1%})")

    excess = {k: r - cash for k, r in series.items()}
    draws = block_bootstrap(excess, 5000, 20, 0)
    active = returns - control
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
    by_year = pd.DataFrame(series, index=when)
    print((by_year.groupby(by_year.index.year).apply(lambda y: (1 + y).prod() - 1) * 100).round(1).to_string())

    print("each factor alone:")
    for factor in ff.FACTORS:
        line("  " + factor, follow(picks([factor]))[0])
    print("the real funds, since each began:")
    for ticker, bank in FUNDS.items():
        own = panel["adjusted"][ticker].dropna()
        fund = own.pct_change(fill_method=None).iloc[1:]
        market = prices[SPY].pct_change(fill_method=None).reindex(fund.index)
        rate = panel["cash"].reindex(fund.index)
        print(f"  {bank} {ticker} from {own.index[0].date()}: {yearly(fund):.1%} a year, Sharpe "
              f"{sharpe((fund - rate).to_numpy()):.2f}, worst fall {fall(fund):.1%} | SPY {yearly(market):.1%}, "
              f"{sharpe((market - rate).to_numpy()):.2f}, {fall(market):.1%}")
    print("held now:", " ".join(sorted(held[-1])))
    return {"dates": when, "series": series, "held": held, "reviews": dates, "luck": luck}


if __name__ == "__main__":
    if sys.argv[1] == "data":
        download()
    else:
        pd.to_pickle(run(), "data/raw/four_factor/result.pkl")
