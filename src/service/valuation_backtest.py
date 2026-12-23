"""
Historical test of the valuation score: long the cheapest, short the most expensive.

Pre-registered in docs/evaluations/valuation_long_short.md. Every month-end
from the start, each stock is scored with the live agent's own scoring
(valuation.score_yields) from SEC figures filed by that day and prices up to
that day. The 30 highest scores are bought and the 30 lowest shorted, equal
weight and dollar-neutral, at the close of the next session; the books are
rebuilt a month later. Costs: commission and slippage on the names that
change, and a borrowing fee on the short side.

Also: five buckets from cheapest to most expensive (no costs), the long side
alone against SPY, and the result by year.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from src.service.fundamentals import Facts
from src.service.valuation import FINANCIALS, HISTORY_YEARS, MODEL_VERSION, score_yields, yields_on


@dataclass(frozen=True)
class Rules:
    size: int = 30                 # stocks on each side
    trade_cost: float = 0.0012     # commission 0.10% + slippage 0.02%, per trade
    borrow_rate: float = 0.005     # a year, on the short side
    buckets: int = 5


@dataclass
class Result:
    months: pd.DataFrame           # per month: long, short, long_short, spy, quintiles q1..q5, turnover
    holdings: List[dict] = field(default_factory=list)  # per month: formation date, long and short tickers
    rules: Rules = Rules()


def month_ends(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return index.to_series().groupby(index.to_period("M")).last().values


def yield_panel(facts: Dict[str, Facts], close: pd.DataFrame, splits: Optional[pd.DataFrame],
                sectors: Dict[str, str], dates) -> Dict[pd.Timestamp, Dict[str, dict]]:
    """Every stock's valuation yields at every date, from what was known on that date."""
    panel: Dict[pd.Timestamp, Dict[str, dict]] = {pd.Timestamp(d): {} for d in dates}
    for ticker, f in facts.items():
        if ticker not in close:
            continue
        series = close[ticker]
        sp = None if splits is None or ticker not in splits else splits[ticker].fillna(0.0)
        financial = sectors.get(ticker) == FINANCIALS
        for d in panel:
            price = series.get(d)
            if price is None or not np.isfinite(price):
                continue
            try:
                found = yields_on(f, d.date(), float(price), sp, financial)
            except Exception:  # one odd filing must not stop the test
                found = {}
            if found:
                panel[d][ticker] = found
    return panel


def scores_on(panel, dates: List[pd.Timestamp], i: int, sectors: Dict[str, str]) -> Dict[str, float]:
    """Cheapness scores at dates[i]: own history = the earlier month-ends within ten years."""
    d = dates[i]
    earliest = d - pd.DateOffset(years=HISTORY_YEARS)
    past = [panel[x] for x in dates[:i] if x >= earliest]
    today = panel[d]
    scores = {}
    for ticker, now in today.items():
        sector = sectors.get(ticker, "")
        peers = [y for t, y in today.items() if t != ticker and sectors.get(t) == sector]
        own = [p[ticker] for p in past if ticker in p]
        _, score, _ = score_yields(now, own, peers)
        if score is not None:
            scores[ticker] = score
    return scores


def run(facts: Dict[str, Facts], close: pd.DataFrame, adjusted: pd.DataFrame, splits: Optional[pd.DataFrame],
        sectors: Dict[str, str], start: date, end: date, rules: Rules = Rules(), benchmark: str = "SPY") -> Result:
    days = adjusted.index[adjusted.index <= pd.Timestamp(end)]
    ends = [pd.Timestamp(x) for x in month_ends(days)]
    first_history = pd.Timestamp(start) - pd.DateOffset(years=HISTORY_YEARS)
    panel_dates = [d for d in ends if d >= first_history]
    panel = yield_panel(facts, close, splits, sectors, panel_dates)
    formations = [i for i, d in enumerate(panel_dates) if d >= pd.Timestamp(start) and i + 1 < len(panel_dates)]

    def next_session(d):
        later = days[days > d]
        return later[0] if len(later) else None

    rows, holdings, previous = [], [], {"long": set(), "short": set()}
    for i in formations:
        formed, until = panel_dates[i], panel_dates[i + 1]
        entry, exit_ = next_session(formed), next_session(until)
        if entry is None or exit_ is None:
            continue
        scores = pd.Series(scores_on(panel, panel_dates, i, sectors)).sort_values()
        if len(scores) < 2 * rules.size:
            continue
        ret = (adjusted.loc[exit_] / adjusted.loc[entry] - 1).reindex(scores.index)
        long_names, short_names = list(scores.index[-rules.size:]), list(scores.index[:rules.size])
        long_r, short_r = float(ret[long_names].mean()), float(ret[short_names].mean())
        turnover = {side: 1 - len(previous[side] & set(names)) / rules.size
                    for side, names in (("long", long_names), ("short", short_names))}
        cost = rules.trade_cost * 2 * (turnover["long"] + turnover["short"])  # sell the old, buy the new
        borrow = rules.borrow_rate * (exit_ - entry).days / 365.25
        row = {"formed": formed.date(), "entry": entry.date(), "exit": exit_.date(), "stocks": len(scores),
               "long": long_r, "short": short_r, "long_short": long_r - short_r - cost - borrow,
               "costs": cost + borrow, "turnover": (turnover["long"] + turnover["short"]) / 2,
               "spy": float(adjusted.loc[exit_, benchmark] / adjusted.loc[entry, benchmark] - 1)
               if benchmark in adjusted else np.nan}
        for q, bucket in enumerate(np.array_split(scores.index, rules.buckets), 1):  # q1 most expensive
            row[f"q{q}"] = float(ret[list(bucket)].mean())
        rows.append(row)
        holdings.append({"formed": formed.date().isoformat(), "long": long_names, "short": short_names})
        previous = {"long": set(long_names), "short": set(short_names)}
    return Result(pd.DataFrame(rows).set_index("formed"), holdings, rules)


def stats(monthly: pd.Series) -> dict:
    r = monthly.dropna()
    if len(r) < 2:
        return {}
    growth = (1 + r).cumprod()
    return {"months": len(r), "annual_return": float(growth.iloc[-1] ** (12 / len(r)) - 1),
            "annual_volatility": float(r.std() * np.sqrt(12)),
            "sharpe": float(r.mean() / r.std() * np.sqrt(12)) if r.std() > 0 else None,
            "t_stat": float(r.mean() / (r.std() / np.sqrt(len(r)))) if r.std() > 0 else None,
            "hit_rate": float((r > 0).mean()), "max_drawdown": float((growth / growth.cummax() - 1).min()),
            "total_return": float(growth.iloc[-1] - 1)}


def report(result: Result) -> dict:
    m = result.months
    years = m.groupby(pd.to_datetime(m.index).year)
    ls = stats(m["long_short"])
    verdict = ("passes" if ls and ls["annual_return"] > 0 and (ls["t_stat"] or 0) >= 2 else "fails")
    return {
        "model_version": MODEL_VERSION, "rules": result.rules.__dict__,
        "period": [str(m.index[0]), str(m["exit"].iloc[-1])] if len(m) else None,
        "verdict": verdict,
        "long_short": ls, "long": stats(m["long"]), "short": stats(m["short"]), "spy": stats(m["spy"]),
        "quintiles": {f"q{q}": stats(m[f"q{q}"]) for q in range(1, result.rules.buckets + 1)},
        "before_2021": stats(m.loc[[d.year < 2021 for d in m.index], "long_short"]),
        "from_2021": stats(m.loc[[d.year >= 2021 for d in m.index], "long_short"]),
        "by_year": {int(y): {"long_short": float((1 + g["long_short"]).prod() - 1),
                             "long": float((1 + g["long"]).prod() - 1), "spy": float((1 + g["spy"]).prod() - 1)}
                    for y, g in years},
        "average_stocks_scored": float(m["stocks"].mean()) if len(m) else None,
        "average_turnover": float(m["turnover"].mean()) if len(m) else None,
        "average_monthly_costs": float(m["costs"].mean()) if len(m) else None,
        "latest_holdings": result.holdings[-1] if result.holdings else None,
    }


def markdown(rep: dict) -> str:
    pct = lambda x: "–" if x is None else f"{x:+.1%}"  # noqa: E731
    num = lambda x: "–" if x is None else f"{x:.2f}"  # noqa: E731

    def row(name, s):
        if not s:
            return f"| {name} | – | – | – | – | – |"
        return (f"| {name} | {pct(s['annual_return'])} | {pct(s['annual_volatility'])} | {num(s['sharpe'])} | "
                f"{num(s['t_stat'])} | {pct(s['max_drawdown'])} |")

    lines = [f"# Valuation long-short: historical test ({rep['model_version']})", "",
             "Pre-registered in `valuation_long_short.md`. Research output, not investment advice.", "",
             f"Period: {rep['period'][0]} to {rep['period'][1]}. Verdict on the primary test: "
             f"**{rep['verdict']}** (needs a positive return with a t-statistic of at least 2).", "",
             "| Series | Annual return | Volatility | Sharpe | t-stat | Worst fall |", "|---|---:|---:|---:|---:|---:|",
             row("Long-short, after costs", rep["long_short"]), row("Long basket (cheapest 30)", rep["long"]),
             row("Short basket (most expensive 30)", rep["short"]), row("SPY", rep["spy"]),
             row("Long-short before 2021", rep["before_2021"]), row("Long-short from 2021", rep["from_2021"]),
             "", "Quintiles, equal weight, no costs (q1 most expensive, q5 cheapest):", "",
             "| Quintile | Annual return | Volatility | Sharpe | t-stat | Worst fall |",
             "|---|---:|---:|---:|---:|---:|"]
    lines += [row(q, s) for q, s in rep["quintiles"].items()]
    lines += ["", "| Year | Long-short | Long | SPY |", "|---|---:|---:|---:|"]
    lines += [f"| {y} | {pct(v['long_short'])} | {pct(v['long'])} | {pct(v['spy'])} |"
              for y, v in rep["by_year"].items()]
    lines += ["", f"Stocks scored per month on average: {rep['average_stocks_scored']:.0f}. Average monthly turnover: "
              f"{rep['average_turnover']:.0%}. Average monthly costs: {rep['average_monthly_costs']:.2%}.", "",
              "Known biases (see the pre-registration): today's index members only (survivorship), a flat 0.5% "
              "borrow fee, and short own-histories before 2015."]
    return "\n".join(lines) + "\n"
