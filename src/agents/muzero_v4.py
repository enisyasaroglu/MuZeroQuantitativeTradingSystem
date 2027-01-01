"""
MuZero version four: buy underpriced stocks in a rising market, short overpriced ones in a falling one.

Rules and checks: docs/evaluations/muzero_v4.md. Three traders share one simulator: the plain rule
(`PlainRule`), the forecaster with its planner (`Agent`, linear or network), and the control, which
times the market the same way but picks no stocks. Decisions are weekly and fill at the next close.
"""

from dataclasses import dataclass

import numpy as np
import torch

from src.agents import muzero_v3 as v3
from src.agents.muzero_v2 import COST, RISK_AVERSION, RISK_DAYS, Model

WEEK, WEEKS, YEAR = 5, 4, 252
SIZE = 30              # stocks bought or shorted
SHORT = 0.5            # at most this share of the money is short
STOP = 0.20            # the plain rule buys a short back this far above its entry
BORROW = 0.02          # a year, on shorted stocks
TILTS = {True: (0.0, 0.5, 1.0), False: (0.0, 0.25, 0.5)}  # the planner's choices, market up and down
EPOCHS = 50
DOUBT = 6.0            # how strongly trust is cut when it may be luck; chosen on practice markets only


@dataclass
class Market:
    returns: np.ndarray  # (days, stocks) daily returns with dividends; NaN when not traded
    score: np.ndarray    # (days, stocks) cheapness at the latest month-end, 0-100; NaN when not scored
    spy: np.ndarray      # (days,) SPY's daily returns
    economy: np.ndarray  # (days, 2) credit spread and expected volatility, levels
    cash: np.ndarray     # (days,) the T-bill's daily return

    def __post_init__(self):
        self.filled = np.nan_to_num(self.returns)
        self.price = np.cumprod(1 + self.filled, axis=0)
        level = np.cumprod(1 + self.spy)
        self.average = v3.rolling_sum(level[:, None], 200)[:, 0] / 200
        self.level, self.up = level, level > self.average
        self.scored = np.isfinite(self.score) & np.isfinite(self.returns)


def percentile(x):
    """Each value's rank among the finite ones, from just above 0 to 1; ties in order."""
    out, ok = np.full(len(x), np.nan), np.isfinite(x)
    out[ok] = (np.argsort(np.argsort(x[ok], kind="stable"), kind="stable") + 1) / max(ok.sum(), 1)
    return out


def trend(market, day):
    """Six-month return leaving out the latest month; NaN for stocks with less history."""
    known = np.isfinite(market.returns[day - 125:day + 1]).all(axis=0)
    return np.where(known, market.price[day - 21] / market.price[day - 126] - 1, np.nan)


def ranks(market, day):
    """(value, trend) percentiles among the stocks that have both."""
    value, moved = np.where(market.scored[day], market.score[day], np.nan), trend(market, day)
    both = np.isfinite(value) & np.isfinite(moved)
    return percentile(np.where(both, value, np.nan)), percentile(np.where(both, moved, np.nan))


# ---------------------------------------------------------------- trading

def play(market, decide, first, last, cost=COST, borrow=BORROW):
    """Daily results of `decide(day, held)`, called at every close and filled at the next one.

    It returns None (no trade) or (weights, filler): one signed weight per stock, NaN to leave a
    holding alone; with `filler`, the rest of the money goes into SPY. Returned: total return above
    cash, the short side's part of it, and the share of the money traded, each per day."""
    r = np.column_stack([market.filled, market.spy])
    held, pending, rows = np.zeros(r.shape[1]), None, []
    for day in range(first, last):
        short = np.minimum(held, 0)
        # The portfolio's own cash earns the T-bill rate; money from short sales earns nothing.
        gain = held @ r[day] + (1 - np.maximum(held, 0).sum()) * market.cash[day] + short.sum() * borrow / YEAR
        side = short @ r[day] + short.sum() * borrow / YEAR
        held = held * (1 + r[day]) / (1 + gain)
        traded = 0.0
        if pending is not None:
            new = fill(*pending, held)
            change = np.abs(new - held)
            traded = change.sum()
            side -= cost * change[(new < 0) | (held < 0)].sum()
            held, pending = new, None
        rows.append(((1 + gain) * (1 - cost * traded) - 1 - market.cash[day], side, traded))
        pending = decide(day, held)
    return np.array(rows).T


def fill(weights, filler, held):
    new = np.where(np.isnan(weights), held[:-1], weights)
    if not filler:
        return np.append(new, 0.0)
    kept = new[np.isnan(weights)].sum()
    bought = new.sum() - kept
    if bought > 0 and kept + bought > 1:  # what was kept has grown: buy less, never borrow
        new = np.where(np.isnan(weights), new, new * max(1 - kept, 0) / bought)
    return np.append(new, max(1 - new.sum(), 0.0))


def control(market, weekly):
    """The same timing without picking: every scored stock equally, or cash."""
    def decide(day, held):
        if day not in weekly:
            return None
        return equal(market.scored[day]) * market.up[day], False
    return decide


def equal(who):
    return who / max(who.sum(), 1)


class PlainRule:
    """The if-then rule, checked on the days in `weekly`; short stops are checked daily."""

    def __init__(self, market, weekly):
        self.market, self.weekly = market, weekly
        self.opened, self.blocked, self.up, self.week = {}, {}, None, 0

    def __call__(self, day, held):
        m = self.market
        stopped = [s for s, (_, at) in self.opened.items() if not self.up and day > at
                   and m.price[day, s] / m.price[at, s] - 1 >= STOP]
        for s in stopped:
            del self.opened[s]
            self.blocked[s] = self.week + WEEKS + 1  # the first check at least four weeks on
        if day not in self.weekly:
            if not stopped:
                return None
            weights = np.full(m.returns.shape[1], np.nan)
            weights[stopped] = 0.0
            return weights, False
        self.week += 1
        up = bool(m.up[day])
        if up != self.up:
            self.opened, self.up = {}, up
        value, moved = ranks(m, day)
        score = (value + moved) / 2 * (1 if up else -1)
        fits = (value > 0.5) & (moved > 0.5) if up else (value <= 0.5) & (moved <= 0.5)
        order = [s for s in np.argsort(-np.where(fits, score, -np.inf), kind="stable") if fits[s]]
        best = set(order[:SIZE])
        kept = {s: o for s, o in self.opened.items() if fits[s] and self.week - o[0] < WEEKS}
        again = [s for s, o in self.opened.items() if fits[s] and s not in kept and s in best]
        free = [s for s in order if s not in self.opened and self.blocked.get(s, 0) <= self.week]
        fresh = again + free[:SIZE - len(kept) - len(again)]
        weights = np.zeros(m.returns.shape[1])
        weights[list(kept)] = np.nan
        weights[fresh] = 1 / SIZE if up else -SHORT / SIZE
        self.opened = {**kept, **{s: (self.week, day + 1) for s in fresh}}
        return weights, up


# ---------------------------------------------------------------- forecasting

class Linear(v3.Linear):
    steps, weight_decay = WEEKS, 80


class Network(Model):
    steps, weight_decay = WEEKS, 30  # chosen on practice markets only


def inputs(market, days):
    """(days, stocks, 13) known at each close; NaN for a stock without a year of history or a score.

    Nine of the stock's own, against the average stock: cheapness and its change over three months,
    returns over 1 week to 12 months in units of its volatility, its volatility trend, and its distance
    from its 200-day average. Four of the market: SPY's distance from its average, its volatility,
    the credit spread and expected volatility, each of the last three against its one-year average."""
    r = np.log1p(market.filled)
    known = v3.rolling_sum(np.isfinite(market.returns).astype(float), YEAR)[days] > YEAR - 0.5
    vol = v3.rolling_std(r, 63)
    before = np.concatenate([np.full((63, r.shape[1]), np.nan), market.score[:-63]])
    own = [market.score[days] / 25, (market.score - before)[days] / 25]
    own += [np.clip((v3.rolling_sum(r, n) / (vol * np.sqrt(n)))[days], -4, 4) for n in (5, 21, 63, 126, 252)]
    own.append(np.log(vol / v3.rolling_std(r, YEAR))[days])
    own.append(np.clip(((market.price / (v3.rolling_sum(market.price, 200) / 200) - 1) / vol)[days] / 14, -4, 4))
    own = np.stack(own, axis=2)
    known &= market.scored[days] & np.isfinite(own).all(axis=2)
    own = np.where(known[..., None], own, np.nan)
    own -= np.nansum(own, axis=1, keepdims=True) / np.maximum(known.sum(axis=1), 1)[:, None, None]
    spy_vol = v3.rolling_std(np.log1p(market.spy)[:, None], 63)
    levels = np.column_stack([np.log(spy_vol), v3.later(market.economy)])
    context = [market.level / market.average - 1]
    for x in levels.T[..., None]:
        fine = np.nan_to_num(x)
        whole = v3.rolling_sum(np.isfinite(x).astype(float), YEAR) > YEAR - 0.5
        context.append(np.where(whole, (fine - v3.rolling_sum(fine, YEAR) / YEAR) / v3.rolling_std(fine, YEAR),
                                np.nan)[:, 0])
    context = np.clip(np.stack(context, axis=1)[days] * [20, 1, 1, 1], -4, 4)
    everyone = np.repeat(context[:, None], r.shape[1], axis=1)
    return np.concatenate([own, np.where(known[..., None], everyone, np.nan)], axis=2)


class Lessons:
    """Every weekly decision's inputs and what followed, computed once and shared by the yearly models."""

    def __init__(self, market, days):
        self.days = np.asarray(days)
        self.x = inputs(market, self.days)
        self.ready = np.isfinite(self.x).all(axis=2)
        self.vol = v3.rolling_std(market.filled, RISK_DAYS)[self.days] * np.sqrt(WEEK)
        n = market.returns.shape[1]
        self.earned = np.full((len(self.days), WEEKS, n), np.nan)
        for i, day in enumerate(self.days):
            for week in range(WEEKS):  # a decision at `day` is filled at the next close
                start = day + 2 + week * WEEK
                if start + WEEK <= len(market.returns):
                    self.earned[i, week] = market.price[start + WEEK - 1] / market.price[start - 1] - 1


def trust(said, happened):
    """The slope of what happened on what was said about left-out years, cut by how unsure it is."""
    right, size = ((a.sum(dim=(1, 2)).double().numpy()) for a in (said * happened, said ** 2))
    slope = right.sum() / max(size.sum(), 1e-12)
    # Decisions less than four weeks apart share days, so the error is measured on four-week groups.
    errors = np.add.reduceat(right - slope * size, np.arange(0, len(right), WEEKS))
    t = slope * size.sum() / max(np.sqrt((errors ** 2).sum()), 1e-12)
    return float(slope * max(1 - DOUBT / t ** 2, 0)) if slope > 0 else 0.0


class Agent:
    """Ten copies of a forecaster, averaged and trusted as far as they were right on left-out years."""

    def __init__(self, model):
        self.model = model

    def fit(self, lessons, last_day):
        """Learn from decisions whose four weeks all end by `last_day`."""
        rows = np.flatnonzero((lessons.days + 1 + WEEKS * WEEK <= last_day) & (lessons.ready.sum(axis=1) >= 2 * SIZE))
        x, ready, vol, earned = (a[rows] for a in (lessons.x, lessons.ready, lessons.vol, lessons.earned))
        self.mean, self.std = x[ready].mean(axis=0), x[ready].std(axis=0) + 1e-8
        earned = np.where(ready[:, None], earned, 0.0)
        average = earned.sum(axis=2, keepdims=True) / ready.sum(axis=1)[:, None, None]
        self.average = float(average.mean())  # of every stock alike, a week: what a short pays on average
        target = np.where(ready[:, None], (earned - average) / vol[:, None], 0.0)
        x = np.where(ready[..., None], (x - self.mean) / self.std, 0.0)
        self.copies, said, happened = v3.train(self.model, x, target, ready, WEEKS + 1, EPOCHS,
                                                self.model.weight_decay)
        self.trust = trust(said, happened)
        return self

    def expected(self, lessons, i):
        """(weeks, stocks) expected returns above the average stock's; 0 for stocks without inputs."""
        ready = lessons.ready[i]
        out = np.zeros((WEEKS, len(ready)))
        if ready.any():
            x = torch.tensor((lessons.x[i, ready] - self.mean) / self.std, dtype=torch.float32)[None]
            with torch.no_grad():
                guess = np.mean([model(x)[0].numpy() for model in self.copies], axis=0)
            out[:, ready] = self.trust * (guess - guess.mean(axis=1, keepdims=True)) * lessons.vol[i, ready]
        return out


def plan(expected, ready, scored, up, held, recent, average, cost=COST, borrow=BORROW):
    """The first step of the best path through the three choices over the four weeks: expected return
    minus costs minus a charge for risk. Market up: from every scored stock equally to the best 30
    forecasts; the risk is that of differing from equal. Market down: from cash to half short in the
    worst 30; the risk is the whole short's."""
    tilts, base = np.array(TILTS[up]), equal(scored) * up
    total = np.where(ready, expected.sum(axis=0), -np.inf if up else np.inf)
    picks = np.zeros(len(ready))
    if ready.sum() >= SIZE:
        picks[np.argsort(-total if up else total, kind="stable")[:SIZE]] = 1 / SIZE
        away = picks - base if up else -picks
    else:
        away = picks  # too few forecasts to choose from
    each = expected @ away + (0 if up else average * away.sum() - borrow * WEEK / YEAR * np.abs(away).sum())
    risk = RISK_AVERSION / 2 * ((recent @ away) ** 2).mean() * WEEK
    worth = tilts * each[:, None] - tilts ** 2 * risk
    switching = cost * np.abs(tilts[:, None] - tilts) * np.abs(away).sum()
    ahead = np.zeros(len(tilts))
    for week in range(len(expected) - 1, 0, -1):
        ahead = (worth[week] + ahead - switching).max(axis=1)
    menu = base + tilts[:, None] * away
    return menu[int(np.argmax(worth[0] + ahead - cost * np.abs(menu - held).sum(axis=1)))]


def planner(market, lessons, forecast, cost=COST, borrow=BORROW):
    """Trades `forecast(day, i)`: (expected, average stock's weekly return), i being the decision's row."""
    row = {int(day): i for i, day in enumerate(lessons.days)}

    def decide(day, held):
        if day not in row:
            return None
        i = row[day]
        expected, average = forecast(day, i)
        return plan(expected, lessons.ready[i], market.scored[day], bool(market.up[day]), held[:-1],
                    market.filled[day - RISK_DAYS + 1:day + 1], average, cost, borrow), False
    return decide
