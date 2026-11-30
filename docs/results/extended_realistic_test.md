# extended · test split · realistic costs

423 trading days, 2024-04-25 to 2025-12-31. Agents: seeds [1, 2, 3], final checkpoints. Sharpe is annualised, in excess of the 3-month T-bill rate. Intervals: 95% circular block bootstrap (20-day blocks, 5000 resamples); agent intervals use the seed-averaged daily returns. "vs Buy-and-Hold" is the paired Sharpe difference; an interval containing zero means no detectable difference.

| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI | Sharpe vs Buy-and-Hold, 95% CI | Max drawdown | Most used actions |
|---|---|---|---|---|---|---|
| **MuZero** | +15.14% (+1.73% to +36.04%) | 0.26 (-0.11 to 0.90) | -0.93 to +1.61 | -2.71 to +1.00 | -14.92% | Short 34%, Neutral 33%, Long 33% |
| **PPO** | -0.56% (-35.47% to +17.70%) | -0.33 (-1.82 to 0.48) | -3.38 to +0.41 | -5.48 to +0.25 | -21.79% | Neutral 41%, Long 31%, Short 28% |
| Buy-and-Hold | +37.67% | 0.94 | -0.20 to +2.53 | n/a | -18.76% | Long 100% |
| Cash | +7.64% | 0.00 | n/a | n/a | +0.00% | Neutral 100% |
| SMA(50) | +26.55% | 0.98 | -0.47 to +2.36 | -1.12 to +1.18 | -9.33% | Long 80%, Neutral 20% |
| MeanReversion(20,2) (extra) | +16.65% | 0.43 | -0.44 to +1.77 | -1.71 to +0.50 | -10.57% | Neutral 85%, Long 15% |
| Momentum(126,5) (extra) | +19.22% | 0.52 | -0.80 to +2.08 | -1.32 to +0.24 | -16.35% | Long 87%, Neutral 13% |
| Trend(55,20) (extra) | +15.42% | 0.52 | -0.76 to +1.90 | -1.88 to +0.87 | -6.97% | Long 62%, Neutral 38% |

Rows marked (extra) are reference strategies added after pre-registration (docs/preregistration.md).

## Per seed

| Agent | Seed | Total return | Sharpe | Max drawdown | Position changes | Most used actions |
|---|---|---|---|---|---|---|
| MuZero | 1 | +1.73% | -0.11 | -27.26% | 11 | Long 55%, Short 45% |
| MuZero | 2 | +7.64% | 0.00 | +0.00% | 0 | Neutral 100% |
| MuZero | 3 | +36.04% | 0.90 | -17.49% | 1 | Short 56%, Long 44% |
| PPO | 1 | +17.70% | 0.48 | -14.59% | 8 | Neutral 85%, Long 15% |
| PPO | 2 | -35.47% | -1.82 | -36.41% | 76 | Short 69%, Neutral 30%, Long 1% |
| PPO | 3 | +16.09% | 0.36 | -14.38% | 26 | Long 78%, Short 14%, Neutral 9% |
