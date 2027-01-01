# base · val split · baseline costs

542 trading days, 2021-09-03 to 2023-10-30. Agents: seeds [1, 2, 3], final checkpoints. Sharpe is annualised. Intervals: 95% circular block bootstrap (20-day blocks, 5000 resamples); agent intervals use the seed-averaged daily returns. "vs Buy-and-Hold" is the paired Sharpe difference; an interval containing zero means no detectable difference.

| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI | Sharpe vs Buy-and-Hold, 95% CI | Max drawdown | Most used actions |
|---|---|---|---|---|---|---|
| **MuZero** | -5.24% (-5.24% to -5.24%) | -0.03 (-0.03 to -0.03) | -1.19 to +1.22 | +0.00 to +0.00 | -24.50% | Long 100% |
| **PPO** | -2.22% (-9.60% to +5.24%) | 0.04 (-0.15 to 0.23) | -1.06 to +1.20 | -0.36 to +0.44 | -21.50% | Long 81%, Neutral 15%, Short 4% |
| Buy-and-Hold | -5.24% | -0.03 | -1.19 to +1.22 | n/a | -24.50% | Long 100% |
| Cash | +0.00% | 0.00 | n/a | n/a | +0.00% | Neutral 100% |
| SMA(50) | -16.83% | -0.70 | -2.04 to +0.73 | -1.77 to +0.37 | -22.45% | Long 54%, Neutral 46% |
| MeanReversion(20,2) (extra) | +17.25% | 0.66 | -0.15 to +1.56 | -0.59 to +1.97 | -9.24% | Neutral 72%, Long 28% |
| Momentum(126,5) (extra) | +0.58% | 0.08 | -1.06 to +1.32 | -0.88 to +1.10 | -12.36% | Long 63%, Neutral 37% |
| Trend(55,20) (extra) | -10.50% | -0.62 | -1.83 to +0.80 | -1.84 to +0.69 | -18.88% | Neutral 68%, Long 32% |

Rows marked (extra) are reference strategies added after pre-registration (docs/preregistration.md).

## Per seed

| Agent | Seed | Total return | Sharpe | Max drawdown | Position changes | Most used actions |
|---|---|---|---|---|---|---|
| MuZero | 1 | -5.24% | -0.03 | -24.50% | 0 | Long 100% |
| MuZero | 2 | -5.24% | -0.03 | -24.50% | 0 | Long 100% |
| MuZero | 3 | -5.24% | -0.03 | -24.50% | 0 | Long 100% |
| PPO | 1 | -2.29% | 0.04 | -24.50% | 5 | Long 92%, Short 6%, Neutral 2% |
| PPO | 2 | -9.60% | -0.15 | -24.50% | 2 | Long 94%, Short 6% |
| PPO | 3 | +5.24% | 0.23 | -15.49% | 29 | Long 58%, Neutral 42% |
