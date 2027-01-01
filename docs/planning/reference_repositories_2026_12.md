# What the 11 reference repositories changed (25 December 2026)

Each repository was compared with the matching part of this project. Something was
changed only where the comparison showed a fault or a real gap. No code was copied, and no
dependency was added. This was a targeted comparison, not a line-by-line review of all 11.

## Changed

| Gap | Idea from | Change |
|---|---|---|
| Sessions missed while the service was off were skipped and their orders cancelled (22 and 23 December: 11 orders) | Lean, NautilusTrader: state is rebuilt before live trading goes on | `daily.missed_sessions`: replayed in order, recorded as `backfill` |
| A wrong price from Yahoo would have been traded on | qlib, `scripts/check_data_health.py` (flags large one-day steps) | `market_data.suspect_prices`: held back until the next session confirms the move |
| Nothing said whether the best of all portfolios could be luck | arch, `SPA`; Machine Learning for Trading, chapter 8 (multiple testing) | `luck.py`, `GET /api/luck-check`, "Skill or luck?" on the Portfolios page |

## Checked, no fault found

| Part | Compared with | Result |
|---|---|---|
| Sharpe, Sortino, volatility, drawdown, CAGR, Calmar, win rate | quantstats, run on SPY 2015-2026 | Equal to rounding error |
| Probability that Sharpe is above zero | quantstats | 0.99644 against 0.99647 (sample or population moments) |
| Hierarchical risk parity, Black-Litterman | PyPortfolioOpt, run on five ETFs | Equal |
| Luck check | arch `SPA`, run on the 36 portfolios | p = 0.697 against 0.698 |
| MuZero: search, value targets, reward alignment, gradient scaling | muzero-general, read side by side | Same method |
| PPO, SAC: advantages, time-limit handling, targets, entropy tuning | The standard method, as in Stable-Baselines3; read, not run against it | No fault found |
| ML Ranker's training data | Look-ahead rules, as in Machine Learning for Trading and qlib | Ends before the month it predicts |

## Considered, not added

- **MuZero reanalyse, prioritised replay, categorical values** (muzero-general) and **DreamerV3**:
  they learn faster from the same data. The agents' problem is too little signal, not slow
  learning, and each needs retraining and a new pre-registered test.
- **Ledoit-Wolf covariance** (PyPortfolioOpt): forecast the next month's covariance about 5%
  better on five ETFs. Worth a test, but it would change the rules of portfolios already running.
  Tested afterwards in a portfolio of its own, where it failed: `docs/evaluations/ledoit_wolf.md`.
- **Moving to Lean, NautilusTrader or qlib**: built for intraday or large-scale trading; this
  service trades once a day.
- **OpenSpiel**: games between players; nothing here to use.
- **Point-in-time stock lists**: still the largest gap in stock backtests. None of the
  repositories supplies free data for US stocks that would close it.
