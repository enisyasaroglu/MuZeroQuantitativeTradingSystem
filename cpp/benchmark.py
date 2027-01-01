"""
How much faster the C++ engine is than the Python loop, on made-up prices.

    python -m cpp.benchmark
"""

from time import perf_counter

import numpy as np

from cpp import backtest_engine
from src.service import industry_swing

DAYS, ASSETS = 252 * 30, 12


def best_of(times, run):
    results = []
    for _ in range(times):
        start = perf_counter()
        answer = run()
        results.append(perf_counter() - start)
    return min(results), answer


def main():
    rng = np.random.default_rng(0)
    returns, cash = rng.normal(0.0004, 0.01, (DAYS, ASSETS)), np.full(DAYS, 0.0001)
    print(f"{DAYS:,} days, {ASSETS} assets, orders every week, best of 5 runs")
    for copies in (1, 10, 100, 1000):
        orders = [(day, rng.choice([-1 / 6, 0, 0, 1 / 3], (copies, ASSETS))) for day in range(0, DAYS - 1, 5)]
        python, expected = best_of(5, lambda: industry_swing.simulate(returns, cash, orders, DAYS - 1, 252))
        cpp, answer = best_of(5, lambda: backtest_engine.simulate(returns, cash, orders, DAYS - 1, 252))
        gap = max(np.abs(a - b).max() for a, b in zip(answer, expected))
        print(f"{copies:>5} portfolios: Python {python * 1000:8.1f} ms, C++ {cpp * 1000:7.2f} ms, "
              f"{python / cpp:5.1f}x faster, largest difference {gap:.0e}")


if __name__ == "__main__":
    main()
