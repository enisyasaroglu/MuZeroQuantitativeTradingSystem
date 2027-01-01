"""
Industry Swing: buy the strongest industries, short sell the weakest, and change over weeks.

Its rules and its historical test are pre-registered in docs/evaluations/industry_swing.md. Checked
on the last session of each week; orders fill at the next close.
"""

from typing import List, NamedTuple, Sequence, Tuple

import numpy as np
import pandas as pd

LOOKBACKS, TREND = (21, 126, 252), 200
PLACES, KEEP = 3, 5
LONG, SHORT = 1 / 3, 1 / 6      # of the money, each place
COST, BORROW = 0.0012, 0.005    # fee 0.10% + slippage 0.02% a trade; a year on what is sold short


class Signals(NamedTuple):
    score: np.ndarray  # days x industries: average percentile of past returns, higher is stronger
    above: np.ndarray  # above its 200-day average


def signals(returns: np.ndarray, lookbacks: Sequence[int] = LOOKBACKS) -> Signals:
    """What is known at each close. Not a number until there is enough history."""
    price = pd.DataFrame(np.cumprod(1 + returns, axis=0))
    start = pd.DataFrame(np.ones((1, returns.shape[1])))
    price = pd.concat([start, price], ignore_index=True)  # so a full look-back includes the first return
    score = sum(price.pct_change(n, fill_method=None).rank(axis=1, pct=True) for n in lookbacks) / len(lookbacks)
    average = price.rolling(TREND).mean()
    return Signals(score.to_numpy()[1:].round(12), (price > average).to_numpy()[1:])


def update(held: List[int], order: Sequence[int], allowed: np.ndarray) -> List[int]:
    """Keep what is allowed and among the first KEEP of `order`; fill the places from the top."""
    kept = [i for i in order[:KEEP] if i in held and allowed[i]][:PLACES]
    new = [i for i in order[:PLACES] if allowed[i] and i not in kept]
    return kept + new[:PLACES - len(kept)]


def decide(s: Signals, checks: Sequence[int], shorts: bool = True) -> List[Tuple[int, List[int], List[int]]]:
    """(check day, industries bought, industries sold short) whenever either changes."""
    long, short, out = [], [], []
    for day in checks:
        order = sorted(range(s.score.shape[1]), key=lambda i: (-s.score[day, i], i))
        new_long = update(long, order, s.above[day])
        new_short = update(short, order[::-1], ~s.above[day]) if shorts else []
        if not out or set(new_long) != set(long) or set(new_short) != set(short):
            out.append((day, new_long, new_short))
        long, short = new_long, new_short
    return out


def simulate(returns: np.ndarray, cash: np.ndarray, orders, last: int, year: float,
             cost: float = COST) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Daily returns from the first fill to day `last`, for many portfolios at once. `orders`: (check day,
    weights as portfolios x industries, negative when sold short), filled at the next close; positions drift
    in between. Own money not in purchases earns `cash`; money from short sales earns nothing. Also the part
    of the return from short sales after costs, and the money traded each day."""
    fills = {day + 1: np.atleast_2d(w) for day, w in orders}
    first = min(fills)
    wealth = np.ones(len(fills[first]))
    held = np.zeros(fills[first].shape)
    total, side, traded = (np.zeros((last + 1 - first, len(wealth))) for _ in range(3))
    for day in range(first, last + 1):
        before = wealth
        gain = np.zeros(len(wealth))
        short_gain = np.zeros(len(wealth))
        if day > first:
            borrowed = -np.minimum(held, 0).sum(axis=1)
            moved = held * returns[day]
            short_gain = np.where(held < 0, moved, 0).sum(axis=1) - borrowed * BORROW / year
            idle = np.maximum(wealth - np.maximum(held, 0).sum(axis=1), 0)
            gain = np.where(held > 0, moved, 0).sum(axis=1) + short_gain + idle * cash[day]
            held = held + moved
            wealth = wealth + gain
        if day in fills:
            new = fills[day] * wealth[:, None]
            bought = np.abs(np.maximum(new, 0) - np.maximum(held, 0)).sum(axis=1)
            sold = np.abs(np.minimum(new, 0) - np.minimum(held, 0)).sum(axis=1)
            traded[day - first] = (bought + sold) / wealth
            wealth = wealth - cost * (bought + sold)
            short_gain = short_gain - cost * sold
            held = new
        total[day - first] = wealth / before - 1
        side[day - first] = short_gain / before
    return total, side, traded
