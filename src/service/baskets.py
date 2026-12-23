"""
Forward baskets: the valuation agent's long-short call, tracked as it actually plays out.

Formed from one day's verdicts in the ledger (pre-registered in
docs/evaluations/valuation_long_short.md): the `size` highest cheapness scores
are the long basket, the `size` lowest the short basket, equal weight,
dollar-neutral. They enter at the close of the first session after the
verdicts and are held unchanged. Nothing is traded: the result is worked out
from prices, with the same costs as the historical test (a trade on each
side at entry, and the short side's borrowing fee).
"""

from datetime import date
from typing import List, Optional

import pandas as pd

from src.service.valuation_backtest import Rules

CHECKPOINT_MONTHS = (1, 3, 6)


def form(store, size: int = 30, name: Optional[str] = None) -> dict:
    """A basket from the ledger's latest verdicts."""
    scored = [r for r in store.latest_assessments() if r["value_score"] is not None]
    if len(scored) < 2 * size:
        raise ValueError(f"only {len(scored)} scored stocks in the ledger; {2 * size} needed")
    ranked = sorted(scored, key=lambda r: r["value_score"])
    members = ([{"ticker": r["ticker"], "side": "long", "score": r["value_score"]} for r in ranked[-size:]]
               + [{"ticker": r["ticker"], "side": "short", "score": r["value_score"]} for r in ranked[:size]])
    as_of = scored[0]["as_of"]
    return store.create_basket(name or f"Cheap vs expensive, {as_of}", as_of, scored[0]["model_version"], size,
                               Rules().__dict__, members)


def performance(basket: dict, adjusted: pd.DataFrame, benchmark: str = "SPY") -> dict:
    """Daily value of the long side, the short side, long minus short after costs, and the benchmark,
    each starting at 1 at entry. `adjusted`: dividend-adjusted closes."""
    rules = Rules(**basket["rules"])
    later = adjusted.index[adjusted.index > pd.Timestamp(basket["formed_on"])]
    if not len(later):
        return {"status": "waiting", "detail": "enters at the close of the first session after "
                                               f"{basket['formed_on']}.", "curve": [], "checkpoints": []}
    prices = adjusted.loc[later[0]:]
    entry = prices.index[0]
    side = {m["ticker"]: m["side"] for m in basket["members"]}
    growth = prices[list(side)] / prices.loc[entry, list(side)]
    long_v = growth[[t for t, s in side.items() if s == "long"]].mean(axis=1)
    short_v = growth[[t for t, s in side.items() if s == "short"]].mean(axis=1)
    days = (prices.index - entry).days
    costs = rules.trade_cost * 2 + rules.borrow_rate * days / 365.25  # buying and shorting at entry, then borrow
    ls = 1 + (long_v - 1) - (short_v - 1) - costs
    spy = prices[benchmark] / prices.loc[entry, benchmark] if benchmark in prices else None
    curve = [{"date": d.date().isoformat(), "long": float(long_v[d]), "short": float(short_v[d]),
              "long_short": float(ls[d]), "spy": None if spy is None else float(spy[d])} for d in prices.index]
    checkpoints = []
    for months in CHECKPOINT_MONTHS:
        due = (entry + pd.DateOffset(months=months)).date()
        reached = prices.index[prices.index >= pd.Timestamp(due)]
        if len(reached):
            d = reached[0]
            checkpoints.append({"months": months, "date": d.date().isoformat(), "reached": True,
                                "long": float(long_v[d] - 1), "short": float(short_v[d] - 1),
                                "long_short": float(ls[d] - 1), "spy": None if spy is None else float(spy[d] - 1)})
        else:
            checkpoints.append({"months": months, "date": due.isoformat(), "reached": False})
    last = prices.index[-1]
    members = [{**m, "return": float(growth.loc[last, m["ticker"]] - 1)
                if pd.notna(growth.loc[last, m["ticker"]]) else None} for m in basket["members"]]
    return {"status": "tracking", "entry": entry.date().isoformat(), "last": last.date().isoformat(),
            "curve": curve, "checkpoints": checkpoints, "members": members}


def tickers(basket: dict, benchmark: str = "SPY") -> List[str]:
    return sorted({m["ticker"] for m in basket["members"]} | {benchmark})


def window(basket: dict, today: date) -> tuple:
    start = date.fromisoformat(basket["formed_on"])
    return start, max(start, today)
