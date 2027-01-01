"""
Four Factor: the companies that score best on value, momentum, quality and low risk together.

Modelled on the published index rules of Goldman Sachs and JP Morgan. Its rules and its historical
test are pre-registered in docs/evaluations/four_factor.md. Companies are compared only with others
in their own sector. Reviews are quarterly and fill at the next close.
"""

from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from src.service.valuation import FINANCIALS, TAX_RATE

FACTORS = ("value", "momentum", "quality", "low_risk")
SHARE, KEEP = 5, 2  # hold the best fifth of a sector; keep what is in its best two fifths
YEAR, MONTH = 252, 21


def business_return(m: dict, financial: bool) -> Optional[float]:
    """After-tax return on capital over twelve months, from -100% to 100%; for banks and insurers,
    return on equity."""
    equity = m.get("equity")
    if equity is None:
        return None
    if financial:
        return m["net_income"] / equity if m.get("net_income") is not None and equity > 0 else None
    profit = m.get("operating_income")
    if profit is None:
        return None
    capital = (m.get("debt") or 0.0) + equity - (m.get("cash") or 0.0)
    if capital <= 0:  # more cash than debt and equity together
        return 1.0 if profit > 0 else -1.0
    return max(min(profit * (1 - TAX_RATE) / capital, 1.0), -1.0)


def measures(figures: Dict[str, dict], prices: pd.DataFrame, sectors: Dict[str, str]) -> pd.DataFrame:
    """Each company's raw measures, higher is better. `figures`: from its filings and market value;
    `prices`: with dividends, up to the review day. A company missing any measure is left out."""
    window = prices.iloc[-YEAR - 1:]
    risk = window.pct_change(fill_method=None).iloc[1:].std(skipna=False)
    rise = window.iloc[-1 - MONTH] / window.iloc[0] - 1
    rows = {}
    for t, m in figures.items():
        financial = sectors[t] == FINANCIALS
        back = business_return(m, financial)
        value = {"earnings": m.get("earnings_yield"), "cash_flow": m.get("fcf_yield"),
                 "book": None if m.get("equity") is None else m["equity"] / m["market_value"]}
        if financial:
            del value["cash_flow"]
        if back is None or None in value.values() or not np.isfinite(rise[t]) or not risk[t] > 0:
            continue
        rows[t] = {**value, "momentum": rise[t] / risk[t], "quality": back, "low_risk": -risk[t]}
    return pd.DataFrame.from_dict(rows, orient="index",
                                  columns=["earnings", "cash_flow", "book", "momentum", "quality", "low_risk"])


def factor_ranks(raw: pd.DataFrame, sectors: Dict[str, str]) -> pd.DataFrame:
    """Each company's percentile in its sector on each of the four factors."""
    sector = pd.Series({t: sectors[t] for t in raw.index})
    ranks = raw.astype(float).groupby(sector).rank(pct=True)
    # Rounded, so that companies with the same average tie instead of being split by rounding noise.
    ranks["value"] = ranks[["earnings", "cash_flow", "book"]].mean(axis=1).round(12)
    return ranks[list(FACTORS)].groupby(sector).rank(pct=True)


def choose(ranks: pd.DataFrame, held: Sequence[str], sectors: Dict[str, str],
           factors: Sequence[str] = FACTORS) -> List[str]:
    """The best fifth of each sector on the average of `factors`, keeping what is held and still in
    the best two fifths."""
    score, chosen = ranks[list(factors)].mean(axis=1).round(12), []
    by_sector: Dict[str, List[str]] = {}
    for t in sorted(score.index, key=lambda t: (-score[t], t)):
        by_sector.setdefault(sectors[t], []).append(t)
    for sector in sorted(by_sector):
        best = by_sector[sector]
        places = max(round(len(best) / SHARE), 1)
        kept = [t for t in best[:KEEP * places] if t in held][:places]
        chosen += kept + [t for t in best if t not in kept][:places - len(kept)]
    return chosen
