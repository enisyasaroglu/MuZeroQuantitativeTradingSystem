"""
Could luck alone explain the best portfolio?

Try enough strategies and one of them beats SPY by chance. Hansen's test
of superior predictive ability (SPA, 2005; White's reality check, 2000,
made less sensitive to hopeless strategies) asks how often the best of
ALL the portfolios tried would look at least this good if none of them
were truly better than SPY.

Each portfolio is scaled to SPY's volatility first, so the test compares
return per unit of risk (Sharpe), not who took the most risk. Paused
portfolios count: they were tried too. It cannot correct for assets
chosen with hindsight.
"""

from typing import Dict, Optional

import numpy as np
import pandas as pd

from src.service.evaluation import sharpe

MIN_DAYS = 252
SAME_AS_BENCHMARK = 0.005  # yearly tracking error below this: it is SPY, not an attempt to beat it


def spa_test(diff: np.ndarray, samples: int = 2000, block: int = 20, seed: int = 0) -> float:
    """Hansen's consistent p-value for "no column of `diff` has a mean above zero".

    `diff`: days x strategies, daily performance minus the benchmark's. Days are
    resampled in circular blocks, the same days for every strategy."""
    rng = np.random.default_rng(seed)
    n, k = diff.shape
    mean = diff.mean(axis=0)
    blocks = int(np.ceil(n / block))
    # Sum of each circular block, so a resampled mean is a sum over blocks, not days.
    wrapped = np.vstack([np.zeros((1, k)), np.cumsum(np.vstack([diff, diff[:block]]), axis=0)])
    sums = wrapped[block:block + n] - wrapped[:n]
    draws = np.stack([sums[rng.integers(0, n, blocks)].sum(axis=0) for _ in range(samples)]) / (blocks * block)
    scale = draws.std(axis=0, ddof=1)  # standard error of each mean
    # Strategies clearly worse than the benchmark keep their bad mean, so they cannot raise the bar.
    centre = np.where(mean >= -scale * np.sqrt(2 * np.log(np.log(n))), mean, 0.0)
    luck = np.maximum(((draws - centre) / scale).max(axis=1), 0.0)
    return float((luck >= max((mean / scale).max(), 0.0)).mean())


def luck_check(equity: Dict[str, pd.Series], benchmark: pd.Series, risk_free: pd.Series) -> Optional[dict]:
    """The SPA test over portfolios' equity curves; None if there is not a year of shared history.

    `risk_free`: daily rate. Portfolios that started later than half of the others are left out,
    so that one new portfolio doesn't shorten the period for all."""
    old = {k: v for k, v in equity.items() if len(v) > MIN_DAYS}
    if not old:
        return None
    firsts = sorted(v.index[0] for v in old.values())
    start = firsts[(len(firsts) - 1) // 2]
    frame = pd.DataFrame({k: v for k, v in old.items() if v.index[0] <= start})
    frame = frame.assign(**{"": benchmark}).dropna().pct_change().dropna()
    if len(frame) < MIN_DAYS:
        return None
    excess = frame.sub(risk_free.reindex(frame.index).fillna(0.0), axis=0)
    bench = excess.pop("")
    tracking = excess.sub(bench, axis=0).std() * np.sqrt(252)
    excess = excess.loc[:, (tracking > SAME_AS_BENCHMARK) & (excess.std() > 1e-6)]
    if excess.empty:
        return None
    diff = (excess / excess.std() * bench.std()).sub(bench, axis=0)
    best = diff.mean().idxmax()
    return {"tested": int(diff.shape[1]), "start": frame.index[0].date().isoformat(),
            "end": frame.index[-1].date().isoformat(), "best": best,
            "best_sharpe": sharpe(excess[best]), "benchmark_sharpe": sharpe(bench),
            "p_value": spa_test(diff.to_numpy())}
