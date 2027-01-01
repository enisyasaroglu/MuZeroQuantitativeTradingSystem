# extended · test split · baseline costs

423 trading days, 2024-04-25 to 2025-12-31. Agents: seeds [1, 2, 3], final checkpoints. Sharpe is annualised. Intervals: 95% circular block bootstrap (20-day blocks, 5000 resamples); agent intervals use the seed-averaged daily returns. "vs Buy-and-Hold" is the paired Sharpe difference; an interval containing zero means no detectable difference.

| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI | Sharpe vs Buy-and-Hold, 95% CI | Max drawdown | Most used actions |
|---|---|---|---|---|---|---|
| **MuZero** | +9.94% (-1.06% to +30.88%) | 0.36 (0.00 to 1.02) | -0.76 to +1.78 | -2.88 to +0.94 | -16.48% | Short 34%, Neutral 33%, Long 33% |
| **PPO** | -4.32% (-38.69% to +15.05%) | -0.20 (-1.74 to 0.60) | -2.82 to +0.72 | -5.25 to +0.38 | -22.86% | Neutral 41%, Long 31%, Short 28% |
| Buy-and-Hold | +37.69% | 1.20 | +0.04 to +2.85 | n/a | -18.76% | Long 100% |
| Cash | +0.00% | 0.00 | n/a | n/a | +0.00% | Neutral 100% |
| SMA(50) | +25.20% | 1.34 | -0.13 to +2.75 | -1.08 to +1.33 | -9.40% | Long 80%, Neutral 20% |
| MeanReversion(20,2) (extra) | +9.96% | 0.50 | -0.36 to +1.87 | -1.97 to +0.32 | -10.72% | Neutral 85%, Long 15% |
| Momentum(126,5) (extra) | +18.57% | 0.83 | -0.53 to +2.44 | -1.27 to +0.28 | -16.74% | Long 87%, Neutral 13% |
| Trend(55,20) (extra) | +12.48% | 0.85 | -0.47 to +2.28 | -1.88 to +0.98 | -7.79% | Long 62%, Neutral 38% |

Rows marked (extra) are reference strategies added after pre-registration (docs/preregistration.md).

## Per seed

| Agent | Seed | Total return | Sharpe | Max drawdown | Position changes | Most used actions |
|---|---|---|---|---|---|---|
| MuZero | 1 | -1.06% | 0.05 | -29.21% | 11 | Long 55%, Short 45% |
| MuZero | 2 | +0.00% | 0.00 | +0.00% | 0 | Neutral 100% |
| MuZero | 3 | +30.88% | 1.02 | -20.22% | 1 | Short 56%, Long 44% |
| PPO | 1 | +10.69% | 0.54 | -14.59% | 8 | Neutral 85%, Long 15% |
| PPO | 2 | -38.69% | -1.74 | -39.38% | 76 | Short 69%, Neutral 30%, Long 1% |
| PPO | 3 | +15.05% | 0.60 | -14.61% | 26 | Long 78%, Short 14%, Neutral 9% |
