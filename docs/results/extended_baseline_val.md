# extended · val split · baseline costs

542 trading days, 2021-09-03 to 2023-10-30. Agents: seeds [1, 2, 3], final checkpoints. Sharpe is annualised. Intervals: 95% circular block bootstrap (20-day blocks, 5000 resamples); agent intervals use the seed-averaged daily returns. "vs Buy-and-Hold" is the paired Sharpe difference; an interval containing zero means no detectable difference.

| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI | Sharpe vs Buy-and-Hold, 95% CI | Max drawdown | Most used actions |
|---|---|---|---|---|---|---|
| **MuZero** | -1.00% (-1.69% to +0.00%) | 0.04 (0.00 to 0.06) | -1.03 to +1.30 | -0.75 to +0.95 | -15.84% | Long 49%, Neutral 33%, Short 18% |
| **PPO** | -7.41% (-21.98% to +6.29%) | -0.13 (-0.52 to 0.25) | -1.24 to +1.13 | -1.21 to +0.90 | -24.61% | Long 53%, Short 24%, Neutral 23% |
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
| MuZero | 1 | -1.31% | 0.06 | -23.01% | 13 | Long 65%, Short 35% |
| MuZero | 2 | +0.00% | 0.00 | +0.00% | 0 | Neutral 100% |
| MuZero | 3 | -1.69% | 0.06 | -24.50% | 1 | Long 81%, Short 19% |
| PPO | 1 | -6.54% | -0.12 | -21.32% | 13 | Neutral 52%, Long 48% |
| PPO | 2 | -21.98% | -0.52 | -31.98% | 28 | Short 51%, Long 40%, Neutral 8% |
| PPO | 3 | +6.29% | 0.25 | -20.52% | 49 | Long 72%, Short 19%, Neutral 9% |
