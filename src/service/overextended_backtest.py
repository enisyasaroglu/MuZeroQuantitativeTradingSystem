"""
Historical test: short the most overextended, expensive US stocks, hedged with SPY.

Pre-registered in docs/evaluations/short_overextended.md. Every month-end each
stock gets two measures from data up to that day: its stretch (price over its
200-day average, minus one) and its expensiveness (the valuation agent's
cheapness score, reversed, computed as in valuation_backtest). The 30 stocks
with the highest average percentile on the two, among those above their 200-day
average, are shorted at the next session's close and held a month. SPY is held
long against them, in proportion to the basket's beta over the previous year.

A short that closes 30% above its entry is bought back at the next close and its
slot sits in cash until the rebalance. Costs: commission and slippage on every
trade (shorts, covers, stop-outs and hedge changes), and a borrowing fee.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from src.service.valuation import HISTORY_YEARS
from src.service.valuation_backtest import month_ends, scores_on, stats, yield_panel

SMA_DAYS = 200
BETA_DAYS = 252


@dataclass(frozen=True)
class Rules:
    size: int = 30                  # stocks shorted
    signal: str = "combined"        # combined, stretch or expensive
    hedge: str = "beta"             # beta or dollar
    beta_bounds: tuple = (0.5, 2.0)
    stop: Optional[float] = 0.30    # cover when a short closes this far above entry; None: no stop
    trade_cost: float = 0.0012      # commission 0.10% + slippage 0.02%, per trade
    borrow_rate: float = 0.02       # a year, on the short side
    buckets: int = 5


@dataclass
class Formation:
    formed: pd.Timestamp
    entry: pd.Timestamp
    exit: pd.Timestamp
    cheapness: Dict[str, float]     # valuation score (high = cheap) of every scored stock


@dataclass
class Result:
    months: pd.DataFrame
    holdings: List[dict] = field(default_factory=list)
    rules: Rules = Rules()


def formations(facts, close: pd.DataFrame, adjusted: pd.DataFrame, splits, sectors: Dict[str, str],
               start: date, end: date, history_years: int = HISTORY_YEARS) -> List[Formation]:
    """The month-end scores, computed once and shared by every variant of the test."""
    days = adjusted.index[adjusted.index <= pd.Timestamp(end)]
    ends = [pd.Timestamp(x) for x in month_ends(days)]
    first_history = pd.Timestamp(start) - pd.DateOffset(years=history_years)
    panel_dates = [d for d in ends if d >= first_history]
    panel = yield_panel(facts, close, splits, sectors, panel_dates)

    def next_session(d):
        later = days[days > d]
        return later[0] if len(later) else None

    out = []
    for i, formed in enumerate(panel_dates):
        if formed < pd.Timestamp(start) or i + 1 >= len(panel_dates):
            continue
        entry, exit_ = next_session(formed), next_session(panel_dates[i + 1])
        if entry is None or exit_ is None:
            continue
        out.append(Formation(formed, entry, exit_, scores_on(panel, panel_dates, i, sectors)))
    return out


def stretch_on(adjusted: pd.DataFrame, day: pd.Timestamp) -> pd.Series:
    """Price over its 200-day average, minus one, from closes up to `day`; stocks with less history left out."""
    window = adjusted.loc[:day].tail(SMA_DAYS)
    full = window.notna().sum() == SMA_DAYS
    return (window.iloc[-1] / window.mean() - 1)[full].dropna()


def overpricing(cheapness: Dict[str, float], stretch: pd.Series, signal: str) -> pd.Series:
    """Higher = more overpriced. Ranks are among every stock with both measures."""
    both = pd.DataFrame({"cheap": pd.Series(cheapness, dtype=float), "stretch": stretch}).dropna()
    expensive = (-both["cheap"]).rank(pct=True)
    stretched = both["stretch"].rank(pct=True)
    return {"combined": (expensive + stretched) / 2, "stretch": stretched, "expensive": expensive}[signal]


def basket_beta(adjusted: pd.DataFrame, names: List[str], day: pd.Timestamp, benchmark: str) -> float:
    """Beta of the equal-weight basket against the benchmark, on the year of daily returns up to `day`."""
    returns = adjusted.loc[:day, names + [benchmark]].tail(BETA_DAYS + 1).pct_change().iloc[1:]
    basket, market = returns[names].mean(axis=1), returns[benchmark]
    ok = basket.notna() & market.notna()
    if ok.sum() < 60 or market[ok].var() == 0:
        return 1.0
    return float(np.cov(basket[ok], market[ok])[0, 1] / market[ok].var())


def short_leg(adjusted: pd.DataFrame, names: List[str], entry, exit_, stop: Optional[float]):
    """Each short's price return from entry to its cover (the exit, or the close after a stop),
    and which were stopped out."""
    path = adjusted.loc[entry:exit_, names].ffill()
    start = path.iloc[0]
    rel = path / start - 1
    returns, stopped = {}, []
    for name in names:
        r = rel[name]
        hit = r[r >= stop].index if stop is not None else []
        if len(hit) and hit[0] < path.index[-1]:
            cover_at = path.index[path.index.get_loc(hit[0]) + 1]  # bought back at the next close
            returns[name] = float(r.loc[cover_at])
            stopped.append(name)
        else:
            returns[name] = float(r.iloc[-1])
    return pd.Series(returns), stopped


def run(forms: List[Formation], adjusted: pd.DataFrame, rules: Rules = Rules(), benchmark: str = "SPY") -> Result:
    rows, holdings = [], []
    held, previous_beta = set(), 0.0
    for f in forms:
        stretch = stretch_on(adjusted.drop(columns=[benchmark], errors="ignore"), f.formed)
        score = overpricing(f.cheapness, stretch, rules.signal)
        eligible = score[stretch.reindex(score.index) > 0].sort_values()
        if len(eligible) < rules.size:
            continue
        names = list(eligible.index[-rules.size:])
        beta = float(np.clip(basket_beta(adjusted, names, f.formed, benchmark), *rules.beta_bounds))
        hedge = beta if rules.hedge == "beta" else 1.0
        stock_r, stopped = short_leg(adjusted, names, f.entry, f.exit, rules.stop)
        basket_r = float(stock_r.mean())
        spy_r = float(adjusted.loc[f.exit, benchmark] / adjusted.loc[f.entry, benchmark] - 1)
        # Trades: covering last month's names not kept, shorting new ones, stop-outs, and the hedge change.
        new = set(names)
        trades = (len(held - new) + len(new - held) + len(stopped)) / rules.size + abs(hedge - previous_beta)
        cost = rules.trade_cost * trades
        borrow = rules.borrow_rate * (f.exit - f.entry).days / 365.25
        # Quintiles of the score among all stocks with both measures, entry to exit, no stop or costs.
        everything = score.sort_values()
        whole = (adjusted.loc[f.exit, everything.index] / adjusted.loc[f.entry, everything.index] - 1)
        row = {"formed": f.formed.date(), "entry": f.entry.date(), "exit": f.exit.date(),
               "stocks": len(everything), "eligible": len(eligible), "beta": beta, "hedge": hedge,
               "basket": basket_r, "spy": spy_r, "hedged": hedge * spy_r - basket_r - cost - borrow,
               "costs": cost + borrow, "stops": len(stopped), "worst_stock": float(stock_r.max()),
               "turnover": len(new - held) / rules.size}
        for q, bucket in enumerate(np.array_split(everything.index, rules.buckets), 1):  # q5 most overpriced
            row[f"q{q}"] = float(whole[list(bucket)].mean())
        rows.append(row)
        holdings.append({"formed": f.formed.date().isoformat(), "short": names, "stopped": stopped,
                         "beta": round(beta, 2)})
        held, previous_beta = new - set(stopped), hedge
    return Result(pd.DataFrame(rows).set_index("formed"), holdings, rules)


VARIANTS = {
    "Primary: combined, beta hedge, stop, 2% borrow": Rules(),
    "Dollar-neutral hedge": Rules(hedge="dollar"),
    "Stretch only": Rules(signal="stretch"),
    "Expensiveness only": Rules(signal="expensive"),
    "No squeeze stop": Rules(stop=None),
    "Borrow 0.5% a year": Rules(borrow_rate=0.005),
    "Borrow 5% a year": Rules(borrow_rate=0.05),
}


def report(forms: List[Formation], adjusted: pd.DataFrame, benchmark: str = "SPY") -> dict:
    results = {name: run(forms, adjusted, rules, benchmark) for name, rules in VARIANTS.items()}
    primary = results[next(iter(VARIANTS))]
    m = primary.months
    main = stats(m["hedged"])
    verdict = "passes" if main and main["annual_return"] > 0 and (main["t_stat"] or 0) >= 2 else "fails"
    years = m.groupby(pd.to_datetime(m.index).year)
    return {
        "rules": {k: v for k, v in primary.rules.__dict__.items()},
        "period": [str(m.index[0]), str(m["exit"].iloc[-1])] if len(m) else None,
        "verdict": verdict,
        "variants": {name: stats(r.months["hedged"]) for name, r in results.items()},
        "basket": stats(m["basket"]), "spy": stats(m["spy"]),
        "quintiles": {f"q{q}": stats(m[f"q{q}"]) for q in range(1, primary.rules.buckets + 1)},
        "before_2021": stats(m.loc[[d.year < 2021 for d in m.index], "hedged"]),
        "from_2021": stats(m.loc[[d.year >= 2021 for d in m.index], "hedged"]),
        "by_year": {int(y): {"hedged": float((1 + g["hedged"]).prod() - 1),
                             "basket": float((1 + g["basket"]).prod() - 1), "spy": float((1 + g["spy"]).prod() - 1),
                             "stops": int(g["stops"].sum())} for y, g in years},
        "worst_month": {"formed": str(m["hedged"].idxmin()), "return": float(m["hedged"].min())} if len(m) else None,
        "stops": int(m["stops"].sum()), "months_with_stops": int((m["stops"] > 0).sum()),
        "largest_stock_loss": float(m["worst_stock"].max()) if len(m) else None,
        "average_beta": float(m["beta"].mean()) if len(m) else None,
        "average_eligible": float(m["eligible"].mean()) if len(m) else None,
        "average_turnover": float(m["turnover"].mean()) if len(m) else None,
        "average_monthly_costs": float(m["costs"].mean()) if len(m) else None,
        "latest_holdings": primary.holdings[-1] if primary.holdings else None,
    }, primary


def markdown(rep: dict) -> str:
    pct = lambda x: "–" if x is None else f"{x:+.1%}"  # noqa: E731
    num = lambda x: "–" if x is None else f"{x:.2f}"  # noqa: E731

    def row(name, s):
        if not s:
            return f"| {name} | – | – | – | – | – |"
        return (f"| {name} | {pct(s['annual_return'])} | {pct(s['annual_volatility'])} | {num(s['sharpe'])} | "
                f"{num(s['t_stat'])} | {pct(s['max_drawdown'])} |")

    head = ["| Series | Annual return | Volatility | Sharpe | t-stat | Worst fall |", "|---|---:|---:|---:|---:|---:|"]
    lines = ["# Short the overextended, hedged with SPY: historical test", "",
             "Pre-registered in `short_overextended.md`. Research output, not investment advice.", "",
             f"Period: {rep['period'][0]} to {rep['period'][1]}. Verdict on the primary test: **{rep['verdict']}** "
             "(needs a positive hedged return after costs with a t-statistic of at least 2).", "",
             "Hedged return = SPY hedge − short basket − costs − borrowing. Positive means the shorts did worse "
             "than their market risk explains.", "", *head]
    lines += [row(name, s) for name, s in rep["variants"].items()]
    lines += [row("Short basket itself (as held, before costs)", rep["basket"]), row("SPY", rep["spy"]),
              row("Primary before 2021", rep["before_2021"]), row("Primary from 2021", rep["from_2021"]),
              "", "Five buckets of the overpricing score among all stocks with both measures, entry to exit, "
              "no stop or costs (q1 least overpriced, q5 most). For a short seller, q5 should be lowest:", "", *head]
    lines += [row(q, s) for q, s in rep["quintiles"].items()]
    lines += ["", "| Year | Hedged | Short basket | SPY | Stops |", "|---|---:|---:|---:|---:|"]
    lines += [f"| {y} | {pct(v['hedged'])} | {pct(v['basket'])} | {pct(v['spy'])} | {v['stops']} |"
              for y, v in rep["by_year"].items()]
    worst = rep["worst_month"]
    lines += ["", f"Worst month: formed {worst['formed']}, {pct(worst['return'])}. Squeeze stops hit: {rep['stops']} "
              f"times, in {rep['months_with_stops']} months. Largest single-stock rise against a short: "
              f"{pct(rep['largest_stock_loss'])}.",
              f"Average basket beta: {num(rep['average_beta'])}. Stocks eligible per month (above their 200-day "
              f"average, both measures): {rep['average_eligible']:.0f}. Average monthly turnover: "
              f"{rep['average_turnover']:.0%}. Average monthly costs including borrowing: "
              f"{rep['average_monthly_costs']:.2%}.", "",
              "Known biases (see the pre-registration): today's index members only, which here works against "
              "the shorts; a flat borrowing fee; stops checked on closes only."]
    return "\n".join(lines) + "\n"
