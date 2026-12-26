"""
Quality Compounders: very good businesses at a fair price, held for years.

A Buffett and Munger style strategy. Its rules and its historical test are pre-registered in
docs/evaluations/quality_compounders.md. Companies are judged on their last five annual reports,
as first filed and only after the filing date. Reviews are quarterly and fill at the next close.
"""

from datetime import date
from typing import Callable, Dict, List, Optional

import numpy as np

from src.service.fundamentals import FLOWS, INSTANTS, Facts
from src.service.valuation import FINANCIALS, TAX_RATE

SIZE, PER_SECTOR, WEIGHT = 20, 5, 0.05
TRIM_ABOVE, TRIM_TO = 0.15, 0.10
YEARS, MAX_AGE_DAYS = 5, 500  # reports needed, and how old the newest may be
AVERAGE_RETURN, LOWEST_RETURN = 0.15, 0.08       # on capital
AVERAGE_EQUITY_RETURN, LOWEST_EQUITY_RETURN = 0.12, 0.06  # banks and insurers, on equity
MAX_DEBT, SELL_DEBT = 2.0, 4.0                   # net debt / operating profit, to buy and to sell
MARGIN_KEPT = 0.8
FAIR, EXTREME = 30.0, 10.0                       # valuation scores: buy above, sell at or below
MISSED_REVIEWS = 2
TRADE_COST = 0.0012                              # fee 0.10% + slippage 0.02%, per trade
EXCLUDED = {"BRK-B"}                             # Berkshire itself
SPY = "SPY"


# ---------------------------------------------------------------- the companies

def annual_reports(facts: Facts, on: date) -> List[dict]:
    """The last five years' annual figures filed by `on`, newest first; fewer if a year is missing,
    none if the newest is too old. Annual figures only: twelve-month sums of quarters break where a
    company renames an item, as most did with revenue in 2018."""
    flows = {}
    for item in ("net_income", "revenue", "operating_income", "cfo", "capex"):
        flows[item] = {}
        for name in FLOWS[item]:
            for f in facts.items.get(name, []):
                if f.start is not None and 350 <= f.days <= 380 and f.filed <= on:
                    flows[item].setdefault(f.end, f.value)

    def balance(names, end):
        for name in names:
            for f in facts.items.get(name, []):
                if f.start is None and f.end == end and f.filed <= on:
                    return f.value
        return None

    ends = sorted(flows["net_income"], reverse=True)
    if not ends or (on - ends[0]).days > MAX_AGE_DAYS:
        return []
    kept = ends[:1]
    for end in ends[1:]:
        gap = (kept[-1] - end).days
        if 350 <= gap <= 380 and len(kept) < YEARS:
            kept.append(end)
        elif gap > 380:
            break
    out = []
    for end in kept:
        debt = balance(["LongTermDebt"], end)
        if debt is None:
            debt = (balance(["LongTermDebtNoncurrent"], end) or 0.0) + (balance(INSTANTS["current_debt"], end) or 0.0)
        out.append({"year_end": end, **{item: values.get(end) for item, values in flows.items()},
                    "equity": balance(INSTANTS["equity"], end),
                    "cash": (balance(INSTANTS["cash"], end) or 0.0)
                    + (balance(INSTANTS["short_investments"], end) or 0.0),
                    "debt": debt + (balance(INSTANTS["short_borrowings"], end) or 0.0)})
    return out


def complete(report: dict, financial: bool) -> bool:
    """Has the figures it is judged on."""
    needed = ("net_income", "equity") if financial else ("net_income", "equity", "operating_income", "cfo", "revenue")
    return all(report[k] is not None for k in needed) and (financial or report["revenue"] > 0)


def judgeable(reports: List[dict], financial: bool) -> bool:
    return len(reports) == YEARS and all(complete(r, financial) for r in reports)


def business_return(report: dict, financial: bool) -> float:
    """After-tax return on capital, at most 100%; for banks and insurers, return on equity."""
    if financial:
        return report["net_income"] / report["equity"] if report["equity"] > 0 else -1.0
    capital = report["debt"] + report["equity"] - report["cash"]
    if capital <= 0:  # more cash than debt and equity together
        return 1.0 if report["operating_income"] > 0 else -1.0
    return min(report["operating_income"] * (1 - TAX_RATE) / capital, 1.0)


def is_quality(reports: List[dict], financial: bool) -> bool:
    """The five tests; `reports` must be judgeable."""
    returns = [business_return(r, financial) for r in reports]
    now, then = reports[0], reports[-1]
    if financial:
        return (np.mean(returns) >= AVERAGE_EQUITY_RETURN and min(returns) >= LOWEST_EQUITY_RETURN
                and all(r["net_income"] > 0 for r in reports) and now["net_income"] > then["net_income"])
    margins = [r["operating_income"] / r["revenue"] for r in reports]
    return (np.mean(returns) >= AVERAGE_RETURN and min(returns) >= LOWEST_RETURN
            and now["operating_income"] > 0 and now["debt"] - now["cash"] <= MAX_DEBT * now["operating_income"]
            and all(r["net_income"] > 0 and r["cfo"] - (r["capex"] or 0.0) > 0 for r in reports)
            and margins[0] >= MARGIN_KEPT * np.mean(margins) and now["operating_income"] > then["operating_income"])


def got_worse(reports: List[dict], financial: bool) -> Optional[bool]:
    """Whether the latest annual report is a reason to sell; None if it cannot be judged."""
    if not reports or not complete(reports[0], financial):
        return None
    now = reports[0]
    lowest = LOWEST_EQUITY_RETURN if financial else LOWEST_RETURN
    if now["net_income"] < 0 or business_return(now, financial) < lowest:
        return True
    return not financial and now["debt"] - now["cash"] > SELL_DEBT * now["operating_income"]


# ---------------------------------------------------------------- choosing

def ranked(reports: Dict[str, List[dict]], scores: Dict[str, float], yields: Dict[str, dict],
           sectors: Dict[str, str]) -> List[str]:
    """Quality companies at a fair price, best first: the average percentile of five-year return
    (banks and insurers among themselves) and free-cash-flow yield (for them, earnings yield)."""
    rows = {}
    for t, years in reports.items():
        financial = sectors.get(t) == FINANCIALS
        price = yields.get(t, {}).get("earnings_yield" if financial else "fcf_yield")
        if (t in EXCLUDED or price is None or (scores.get(t) or 0.0) <= FAIR or not judgeable(years, financial)
                or not is_quality(years, financial)):
            continue
        rows[t] = (financial, float(np.mean([business_return(r, financial) for r in years])), price)

    def share_below(value, others):
        return sum(x <= value for x in others) / len(others)
    points = {t: share_below(back, [r[1] for r in rows.values() if r[0] == financial])
              + share_below(price, [r[2] for r in rows.values()]) for t, (financial, back, price) in rows.items()}
    return sorted(points, key=lambda t: (-points[t], t))


class Portfolio:
    """The strategy's decisions, review by review."""

    def __init__(self, sectors: Dict[str, str]):
        self.sectors, self.missed = sectors, {}

    def review(self, held, reports, scores, yields):
        """(sold, bought) for the companies `held` now; `bought` in order of rank."""
        sold = []
        for t in sorted(held):
            worse = got_worse(reports.get(t, []), self.sectors.get(t) == FINANCIALS)
            self.missed[t] = self.missed.get(t, 0) + 1 if worse is None else 0
            score = scores.get(t)
            if worse or self.missed[t] >= MISSED_REVIEWS or (score is not None and score <= EXTREME):
                sold.append(t)
                del self.missed[t]
        kept, bought = [t for t in held if t not in sold], []
        for t in ranked(reports, scores, yields, self.sectors):
            if len(kept) + len(bought) >= SIZE:
                break
            same = sum(self.sectors.get(x) == self.sectors.get(t) for x in kept + bought)
            if t not in held and same < PER_SECTOR:
                bought.append(t)
        return sold, bought


# ---------------------------------------------------------------- trading

def resize(at_review: Dict[str, float], at_fill: Dict[str, float], sold, bought) -> Dict[str, float]:
    """New weights at the fill: winners above 15% cut to 10%, each new company 5% or an equal share of
    what is free, the rest in SPY."""
    new = {t: TRIM_TO if at_review[t] > TRIM_ABOVE else w for t, w in at_fill.items() if t != SPY and t not in sold}
    free = 1.0 - sum(new.values())
    for t in bought:
        new[t] = min(WEIGHT, free / len(bought))
    new[SPY] = max(1.0 - sum(new.values()), 0.0)
    return new


def simulate(prices: np.ndarray, column: Dict[str, int], reviews: List[int],
             decide: Callable[[int, Dict[str, float], Dict[str, float]], Dict[str, float]], cost: float = TRADE_COST):
    """Daily returns from the first fill to the last day. `prices`: dividends reinvested. At each review
    (a row number) `decide(k, weights then, weights at the next close)` gives the new weights.
    Also each holding's part of the profit, and the share of the money traded at each review."""
    weights: Dict[str, float] = {}
    wealth, last, curve, profit, traded = 1.0, None, [], {}, []

    def grown(day):
        names = list(weights)
        value = np.array([weights[t] for t in names]) * prices[day, [column[t] for t in names]] \
            / prices[last, [column[t] for t in names]]
        return dict(zip(names, value / value.sum())) if names else {}

    def hold_until(day):
        nonlocal wealth
        names = list(weights)
        at = [column[t] for t in names]
        path = np.array([weights[t] for t in names]) * prices[last + 1:day + 1, at] / prices[last, at]
        for t, value in zip(names, path[-1]):
            profit[t] = profit.get(t, 0.0) + wealth * (value - weights[t])
        curve.extend(wealth * path.sum(axis=1))
        wealth = curve[-1]

    for k, day in enumerate(reviews):
        then, now = (grown(day), grown(day + 1)) if weights else ({}, {})
        if weights:
            hold_until(day + 1)
        new = decide(k, then, now)
        change = sum(abs(new.get(t, 0.0) - now.get(t, 0.0)) for t in {*new, *now})
        traded.append(change)
        wealth *= 1 - cost * change
        if curve:
            curve[-1] = wealth
        else:
            curve.append(wealth)
        weights, last = {t: w for t, w in new.items() if w > 0}, day + 1
    if last < len(prices) - 1:
        hold_until(len(prices) - 1)
    return np.diff(np.array([1.0, *curve])) / np.array([1.0, *curve[:-1]]), profit, traded
