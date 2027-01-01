"""
Does a piece of information help tell which funds will do better next month?
The rules and pass marks are fixed in docs/evaluations/signal_test.md.

    python -m scripts.signal_test check                 # the tool's own test, on made-up signals
    python -m scripts.signal_test check planted         # one part of it: grouped, separate or planted
    python -m scripts.signal_test run card.json         # one real signal, once

A card is a JSON file with name, idea, formula, direction (1 if a high value should mean higher
returns, -1 if lower), source, and data: a CSV of fund, public (the date the value was really
public) and value. Returns are in excess of cash.
"""

import json
import sys
from copy import copy
from pathlib import Path

import numpy as np
import pandas as pd

DATA = "data/raw/muzero_v3/panel.pkl"
RESULTS = Path("docs/evaluations/signals")
START, MIN_MONTHS, MOST_SIGNALS = "2001-01-01", 180, 10
YEAR, RECENT = 252, 63        # days of history a fund needs; days behind its volatility
DOUBLE_COST = 0.0024          # twice the usual 0.10% fee and 0.02% slippage
MOST_TRADED = 10              # times the money a year, above what holding every fund equally trades
CARD = {"name", "idea", "formula", "direction", "source", "data"}


class Months:
    """Each month's decision day, the funds it may choose from, and what they earned next.

    Decided on the first session, bought at the next close, held until the next month's purchase."""

    def __init__(self, returns):
        days, r = returns.index, returns.to_numpy()
        first = [i for i in range(YEAR, len(days))
                 if days[i].month != days[i - 1].month and days[i] >= pd.Timestamp(START)]
        pairs = [(i, j) for i, j in zip(first, first[1:]) if j + 2 <= len(days)]
        self.funds, self.rows = list(returns.columns), [i for i, _ in pairs]
        self.days = days[self.rows]
        self.known = np.array([np.isfinite(r[i - YEAR + 1:i + 1]).all(axis=0) for i in self.rows])
        shape = self.known.shape
        self.earned, self.scaled, self.momentum, self.risk = (np.full(shape, np.nan) for _ in range(4))
        for m, (i, j) in enumerate(pairs):
            ok = self.known[m]
            held = r[i + 2:j + 2, ok].sum(axis=0)
            if not np.isfinite(held).all():
                raise ValueError(f"A fund has a missing return in the month after {days[i].date()}")
            self.risk[m, ok] = r[i - RECENT + 1:i + 1, ok].std(axis=0)
            self.momentum[m, ok] = r[i - YEAR + 1:i + 1, ok].sum(axis=0)
            self.earned[m, ok] = np.expm1(held)
            self.scaled[m, ok] = held / self.risk[m, ok]

    def since(self, first):
        """The same months from number `first` on."""
        part = copy(self)
        for name in ("rows", "days", "known", "earned", "scaled", "momentum", "risk"):
            setattr(part, name, getattr(self, name)[first:])
        return part


def as_known(table, months):
    """(months, funds) the latest value of each fund that was public BEFORE each decision day."""
    table = table.assign(public=pd.to_datetime(table["public"])).dropna(subset=["public", "value"])
    unknown = set(table["fund"]) - set(months.funds)
    if unknown:
        raise ValueError(f"Not among the funds: {sorted(unknown)}")
    if table.duplicated(["fund", "public"]).any():
        raise ValueError("A fund has two values for the same date")
    wide = table.pivot(index="public", columns="fund", values="value").sort_index().ffill()
    row = wide.index.searchsorted(months.days, side="left") - 1
    values = wide.reindex(columns=months.funds).to_numpy(dtype=float)
    return np.where((row >= 0)[:, None], values[np.maximum(row, 0)], np.nan)


def _ranks(x):
    ranks = pd.DataFrame(x).rank(axis=1).to_numpy()
    return ranks - np.nanmean(ranks, axis=1, keepdims=True)


def scores(signal, outcome):
    """Each month's correlation between the two rankings; 0 if the signal says nothing that month."""
    both = np.isfinite(signal) & np.isfinite(outcome)
    a, b = _ranks(np.where(both, signal, np.nan)), _ranks(np.where(both, outcome, np.nan))
    size = np.sqrt(np.nansum(a * a, axis=1) * np.nansum(b * b, axis=1))
    return np.divide(np.nansum(a * b, axis=1), size, out=np.zeros(len(a)), where=size > 0)


def t_stat(x):
    mean, spread = np.mean(x), np.std(x, ddof=1)
    if spread < 1e-12:  # the same every month
        return 0.0 if abs(mean) < 1e-12 else float(np.copysign(np.inf, mean))
    return float(mean / spread * np.sqrt(len(x)))


def without_known(signal, months):
    """The signal's ranking with whatever 12-month momentum and volatility explain taken out."""
    ok = np.isfinite(signal)
    ranks = [_ranks(np.where(ok, x, np.nan)) for x in (signal, months.momentum, months.risk)]
    left = np.full(signal.shape, np.nan)
    for m, use in enumerate(ok):
        y, x = ranks[0][m, use], np.column_stack([r[m, use] for r in ranks[1:]])
        rest = y - x @ np.linalg.lstsq(x, y, rcond=None)[0]
        left[m, use] = np.where(np.abs(rest) > 1e-9, rest, 0.0)  # rounding must not look like a ranking
    return left


def _trade(weights, earned):
    """(average monthly return before costs, average traded each month), starting from cash."""
    held, gains, traded = np.zeros(weights.shape[1]), [], []
    for w, r in zip(weights, earned):
        traded.append(np.abs(w - held).sum())
        gains.append(w @ r)
        held = w * (1 + r) / (1 + w @ r)
    return np.mean(gains), np.mean(traded)


def best_third(signal, months):
    """Gain a year over holding every fund equally before costs, and the extra traded a year."""
    ok, earned = np.isfinite(signal), np.nan_to_num(months.earned)
    cut = [np.sort(row[use])[-int(np.ceil(use.sum() / 3))] for row, use in zip(signal, ok)]
    best = np.where(ok, signal, -np.inf) >= np.array(cut)[:, None]  # funds level with the last one all count
    (gain, traded), (all_gain, all_traded) = (
        _trade(w / w.sum(axis=1, keepdims=True), earned) for w in (best.astype(float), ok.astype(float)))
    return 12 * (gain - all_gain), 12 * (traded - all_traded)


def prepare(signal, months, direction=1):
    """The signal turned so that high is good, and its months, from the first that covers six funds."""
    signal = np.where(months.known, np.asarray(signal, dtype=float) * direction, np.nan)
    use = np.isfinite(signal).sum(axis=1) >= 6
    if not use.any():
        raise ValueError("The signal never covers six funds")
    first = int(np.argmax(use))
    if not use[first:].all():
        raise ValueError(f"The signal covers fewer than six funds in {months.days[first:][~use[first:]][0].date()}")
    if len(use) - first < MIN_MONTHS:
        raise ValueError(f"The signal covers {len(use) - first} months; the rules need {MIN_MONTHS}")
    return signal[first:], months.since(first)


def too_fast(signal, months, direction=1):
    """The extra traded a year if it is over the limit, else None. Says nothing about how well it did."""
    traded = best_third(*prepare(signal, months, direction))[1]
    return traded if traded > MOST_TRADED else None


def judge(signal, months, direction=1):
    """The four marks. `signal` is (months, funds), with nan where nothing was known."""
    signal, part = prepare(signal, months, direction)
    score = scores(signal, part.scaled)
    half, years = len(score) // 2, pd.Series(score).groupby(part.days.year).mean()
    gain, traded = best_third(signal, part)
    result = {
        "months": len(score), "from": str(part.days[0].date()), "to": str(part.days[-1].date()),
        "score": float(score.mean()), "t": t_stat(score),
        "halves": [float(score[:half].mean()), float(score[half:].mean())],
        "good_years": float((years > 0).mean()),
        "gain_before_costs": float(gain), "extra_traded_a_year": float(traded),
        "gain_double_costs": float(gain - DOUBLE_COST * traded),
        "t_new": t_stat(scores(without_known(signal, part), part.scaled)),
    }
    result["marks"] = {
        "real": result["t"] >= 3, "steady": min(result["halves"]) > 0 and result["good_years"] >= 0.6,
        "worth trading": result["gain_double_costs"] > 0, "new": result["t_new"] >= 2}
    result["passes"] = all(result["marks"].values())
    return result, signal, part, years


def report(signal, months, direction=1):
    """The marks, and what the rules report without judging."""
    result, signal, part, years = judge(signal, months, direction)
    result["by_year"] = {int(y): round(float(s), 3) for y, s in years.items()}
    result["score_in_month"] = {k: float(scores(signal[:len(signal) - k + 1], part.scaled[k - 1:]).mean())
                                for k in (1, 2, 3, 6)}
    traded = result["extra_traded_a_year"]
    result["break_even_cost"] = result["gain_before_costs"] / traded if traded > 0 else None
    return result


def run(path):
    """Test one real signal. The rules allow one run each, and ten signals in all."""
    card = json.loads(Path(path).read_text())
    if set(card) != CARD or card["direction"] not in (1, -1):
        raise SystemExit(f"A card needs exactly {sorted(CARD)}, with direction 1 or -1")
    out, done = RESULTS / f"{card['name']}.json", list(RESULTS.glob("*.json"))
    if out.exists():
        raise SystemExit(f"{card['name']} has had its one run: {out}")
    if len(done) >= MOST_SIGNALS:
        raise SystemExit(f"{MOST_SIGNALS} signals have been tested. The rules end the search here")
    months = Months(pd.read_pickle(DATA)["returns"])
    signal = as_known(pd.read_csv(card["data"]), months)
    if traded := too_fast(signal, months, card["direction"]):
        raise SystemExit(f"Refused, and not counted as a run: it trades {traded:.1f} times the money a year more than "
                         f"holding every fund; the rules allow {MOST_TRADED}")
    result = report(signal, months, card["direction"])
    RESULTS.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"card": card, "test": len(done) + 1, "result": result}, indent=2) + "\n")
    print(json.dumps(result, indent=2))


def made_up(months, returns, rng, back, strength):
    """A signal that knows nothing, plus `strength` of what really happens next.

    With `back`: how the funds ranked by their returns over that many days, at least three years away
    from the month it is used in, either way up, so funds move together as real signals do. The fewer
    days, the faster it changes. Without: each fund drifts alone."""
    count, funds = months.known.shape
    if back:
        total = np.vstack([np.zeros(funds), np.cumsum(np.nan_to_num(returns.to_numpy()), axis=0)])
        rows = np.array(months.rows)
        past = (total[rows + 1] - total[rows + 1 - back])[months.known.all(axis=1)]
        gap = count - len(past)
        noise = rng.choice([-1, 1]) * past[(np.arange(count) - gap + rng.integers(36, len(past) - 36)) % len(past)]
    else:
        noise = np.empty((count, funds))
        noise[0] = rng.standard_normal(funds)
        for m in range(1, count):
            noise[m] = 0.8 * noise[m - 1] + 0.6 * rng.standard_normal(funds)
    noise, truth = (np.where(months.known, x, np.nan) for x in (noise, months.scaled))
    noise, truth = ((x - np.nanmean(x, axis=1, keepdims=True)) / np.nanstd(x, axis=1, keepdims=True)
                    for x in (noise, truth))
    return strength * truth + np.sqrt(1 - strength ** 2) * noise


SPEEDS = (21, 63, 126, 252)
# How fast the signals change, how much truth is planted (0.075 gives an average score of about 0.07), and how many.
# Those over the trading limit are then refused, about one in four of the 1,336.
PARTS = {"grouped": (SPEEDS, 0.0, 1336), "separate": ((None,), 0.0, 1000), "planted": (SPEEDS, 0.075, 1336)}


def check(parts):
    """The tool's own test. No real signal is used."""
    returns = pd.read_pickle(DATA)["returns"]
    months = Months(returns)
    print(f"{len(months.days)} months, {months.days[0].date()} to {months.days[-1].date()}")
    for part in parts or PARTS:
        speeds, strength, count = PARTS[part]
        results, refused = {speed: [] for speed in speeds}, 0
        for seed in range(count):
            speed = speeds[seed % len(speeds)]
            rng = np.random.default_rng([list(PARTS).index(part), 2, seed])
            signal = made_up(months, returns, rng, speed, strength)
            if too_fast(signal, months):
                refused += 1
            else:
                results[speed].append(judge(signal, months)[0])
        used = sum(results.values(), [])
        marks = {name: f"{np.mean([r['marks'][name] for r in used]):.1%}" for name in used[0]["marks"]}
        print(f"{part}: {refused} refused as too fast; average score {np.mean([r['score'] for r in used]):+.3f}, "
              f"passes {sum(r['passes'] for r in used)} of {len(used)}; each mark {marks}")
        for speed, same in results.items():
            if speed and same:
                print(f"  from {speed}-day returns: passes {np.mean([r['passes'] for r in same]):.1%} of {len(same)}, "
                      f"trades {np.mean([r['extra_traded_a_year'] for r in same]):.1f} times a year")


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "run":
        run(sys.argv[2])
    elif len(sys.argv) > 1 and sys.argv[1] == "check" and set(sys.argv[2:]) <= set(PARTS):
        check(sys.argv[2:])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
