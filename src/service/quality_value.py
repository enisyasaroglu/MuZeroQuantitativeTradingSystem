"""
Quality Value: the cheapest S&P 500 stocks that are also good businesses.

`pick` is the rule, shared by the live strategy (strategies.QualityValue, on
the valuation agent's ledger) and the historical test here (`run`), which is
pre-registered in docs/evaluations/four_strategies_2026_12.md.

The test forms the portfolio at every month-end from SEC figures filed by
that day and prices up to that day, buys at the next session's close, and
compares it with an equal share of every S&P 500 stock scored that month:
the same survivorship bias and weighting, so the difference is the picks.
"""

from datetime import date
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from src.service.valuation import FINANCIALS, HISTORY_YEARS, _quality
from src.service.valuation_backtest import month_ends, scores_on, stats, yield_panel

SIZE, PER_SECTOR = 20, 5
MIN_RETURN, MAX_DEBT, MIN_MOMENTUM = 0.10, 3.0, -0.10
TRADE_COST = 0.0012  # commission 0.10% + slippage 0.02%, per trade


def qualifies(m: dict, sector: str) -> bool:
    """Profitable, not overloaded with debt, not collapsing. A missing figure fails."""
    momentum = m.get("momentum_12_1")
    if momentum is None or not np.isfinite(momentum) or momentum < MIN_MOMENTUM:
        return False
    if sector == FINANCIALS:  # debt is their business; judged on return on equity
        income, equity = m.get("net_income"), m.get("equity")
        return income is not None and equity is not None and equity > 0 and income / equity >= MIN_RETURN
    returns, debt = m.get("return_on_capital"), m.get("net_debt_to_ebit")
    return returns is not None and returns >= MIN_RETURN and debt is not None and debt <= MAX_DEBT


def pick(scores: Dict[str, float], metrics: Dict[str, dict], sectors: Dict[str, str]) -> List[str]:
    """The highest cheapness scores that qualify, at most PER_SECTOR from one sector."""
    chosen, used = [], {}
    for ticker in sorted(scores, key=lambda t: (-scores[t], t)):
        sector = sectors.get(ticker, "")
        if used.get(sector, 0) < PER_SECTOR and qualifies(metrics[ticker], sector):
            chosen.append(ticker)
            used[sector] = used.get(sector, 0) + 1
            if len(chosen) == SIZE:
                break
    return chosen


def run(facts, close: pd.DataFrame, adjusted: pd.DataFrame, splits: Optional[pd.DataFrame], sectors: Dict[str, str],
        members, start: date, end: date, benchmark: str = "SPY") -> pd.DataFrame:
    """One row per month: the picks' return, the control's and SPY's, after costs. Scores compare a
    stock with every peer in `facts`, as the live agent does; only `members` can be bought."""
    days = adjusted.index[adjusted.index <= pd.Timestamp(end)]
    first = pd.Timestamp(start) - pd.DateOffset(years=HISTORY_YEARS)
    dates = [pd.Timestamp(d) for d in month_ends(days) if pd.Timestamp(d) >= first]
    panel = yield_panel(facts, close, splits, sectors, dates)
    rows, before, before_all = [], {}, {}
    for i, formed in enumerate(dates[:-1]):
        entry, exit_ = (days[days > d][:1] for d in (formed, dates[i + 1]))
        if formed < pd.Timestamp(start) or not len(entry) or not len(exit_):
            continue
        entry, exit_ = entry[0], exit_[0]
        scores = {t: s for t, s in scores_on(panel, dates, i, sectors).items() if t in members}
        at = days.get_loc(formed)
        trend = adjusted.iloc[at - 21] / adjusted.iloc[at - 252] - 1  # the past year without the last month
        metrics = {t: {**panel[formed][t], **_quality(panel[formed][t]), "momentum_12_1": trend.get(t)}
                   for t in scores}
        names = pick(scores, metrics, sectors)
        ret = adjusted.loc[exit_] / adjusted.loc[entry] - 1
        everyone = [t for t in scores if np.isfinite(ret[t])]
        held = {t: 1 / SIZE for t in names}
        held_all = {t: 1 / len(everyone) for t in everyone}

        def traded(new, old):
            return sum(abs(new.get(t, 0) - old.get(t, 0)) for t in set(new) | set(old))
        turnover = traded(held, before)
        rows.append({"formed": formed.date(), "entry": entry.date(), "exit": exit_.date(), "scored": len(scores),
                     "qualified": sum(qualifies(metrics[t], sectors.get(t, "")) for t in scores), "held": len(names),
                     "turnover": turnover / 2,
                     "strategy": sum(ret[t] / SIZE for t in names if np.isfinite(ret[t])) - turnover * TRADE_COST,
                     "control": float(ret[everyone].mean()) - traded(held_all, before_all) * TRADE_COST,
                     "spy": float(ret[benchmark]), "names": " ".join(names)})
        before, before_all = held, held_all
    return pd.DataFrame(rows).set_index("formed")


def report(months: pd.DataFrame) -> dict:
    over = months["strategy"] - months["control"]
    t = float(over.mean() / (over.std() / np.sqrt(len(over))))
    years = months.groupby(pd.to_datetime(months.index).year)
    return {"period": [str(months["entry"].iloc[0]), str(months["exit"].iloc[-1])],
            "verdict": "passes" if over.mean() > 0 and t >= 2 else "fails",
            "over_control": {"annual_mean": float(over.mean() * 12), "t_stat": t},
            "strategy": stats(months["strategy"]), "control": stats(months["control"]), "spy": stats(months["spy"]),
            "by_year": {int(y): {k: float((1 + g[k]).prod() - 1) for k in ("strategy", "control", "spy")}
                        for y, g in years},
            "average": {k: float(months[k].mean()) for k in ("scored", "qualified", "held", "turnover")},
            "latest": months["names"].iloc[-1]}


def markdown(rep: dict) -> str:
    lines = ["# Quality Value: historical test", "",
             "Pre-registered in `four_strategies_2026_12.md`. Research output, not investment advice.", "",
             f"Period: {rep['period'][0]} to {rep['period'][1]}. Verdict: **{rep['verdict']}** (needs a positive "
             f"return over the control with a t-statistic of at least 2). Over the control: "
             f"{rep['over_control']['annual_mean']:+.1%} a year, t {rep['over_control']['t_stat']:.2f}.", "",
             "| Series | Annual return | Volatility | Sharpe (over 0%) | Worst fall (monthly) |",
             "|---|---:|---:|---:|---:|"]
    for name, key in (("Quality Value", "strategy"), ("Control: every scored S&P 500 stock", "control"),
                      ("SPY", "spy")):
        s = rep[key]
        lines.append(f"| {name} | {s['annual_return']:+.1%} | {s['annual_volatility']:.1%} | {s['sharpe']:.2f} | "
                     f"{s['max_drawdown']:.1%} |")
    lines += ["", "| Year | Quality Value | Control | SPY |", "|---|---:|---:|---:|"]
    lines += [f"| {y} | {v['strategy']:+.1%} | {v['control']:+.1%} | {v['spy']:+.1%} |"
              for y, v in rep["by_year"].items()]
    a = rep["average"]
    lines += ["", f"On average {a['scored']:.0f} stocks scored, {a['qualified']:.0f} qualified and {a['held']:.1f} "
              f"were held; {a['turnover']:.0%} of the portfolio changed a month.", "",
              "Known bias: only today's S&P 500 members, so failed and removed companies are missing."]
    return "\n".join(lines) + "\n"
