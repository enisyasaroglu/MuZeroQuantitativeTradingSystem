# extended · test split · high costs

423 trading days, 2024-04-25 to 2025-12-31. Agents: seeds [1, 2, 3], final checkpoints. Sharpe is annualised, in excess of the 3-month T-bill rate. Intervals: 95% circular block bootstrap (20-day blocks, 5000 resamples); agent intervals use the seed-averaged daily returns. "vs Buy-and-Hold" is the paired Sharpe difference; an interval containing zero means no detectable difference.

| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI | Sharpe vs Buy-and-Hold, 95% CI | Max drawdown | Most used actions |
|---|---|---|---|---|---|---|
| **MuZero** | +12.95% (-2.39% to +33.61%) | 0.19 (-0.26 to 0.84) | -1.09 to +1.51 | -2.85 to +0.92 | -16.19% | Short 34%, Neutral 33%, Long 33% |
| **PPO** | -5.13% (-42.69% to +16.48%) | -0.54 (-2.25 to 0.43) | -4.35 to -0.11 | -6.43 to -0.29 | -24.63% | Neutral 41%, Long 31%, Short 28% |
| Buy-and-Hold | +37.49% | 0.94 | -0.20 to +2.52 | n/a | -18.76% | Long 100% |
| Cash | +7.64% | 0.00 | n/a | n/a | +0.00% | Neutral 100% |
| SMA(50) | +23.14% | 0.82 | -0.70 to +2.26 | -1.34 to +1.09 | -10.15% | Long 80%, Neutral 20% |
| MeanReversion(20,2) (extra) | +14.25% | 0.34 | -0.55 to +1.57 | -1.82 to +0.36 | -10.91% | Neutral 85%, Long 15% |
| Momentum(126,5) (extra) | +16.61% | 0.42 | -0.91 to +2.00 | -1.43 to +0.14 | -17.43% | Long 87%, Neutral 13% |
| Trend(55,20) (extra) | +13.78% | 0.42 | -0.88 to +1.83 | -1.99 to +0.81 | -7.45% | Long 62%, Neutral 38% |

Rows marked (extra) are reference strategies added after pre-registration (docs/preregistration.md).

## Per seed

| Agent | Seed | Total return | Sharpe | Max drawdown | Position changes | Most used actions |
|---|---|---|---|---|---|---|
| MuZero | 1 | -2.39% | -0.26 | -30.10% | 11 | Long 55%, Short 45% |
| MuZero | 2 | +7.64% | 0.00 | +0.00% | 0 | Neutral 100% |
| MuZero | 3 | +33.61% | 0.84 | -18.46% | 1 | Short 56%, Long 44% |
| PPO | 1 | +16.48% | 0.43 | -14.59% | 8 | Neutral 85%, Long 15% |
| PPO | 2 | -42.69% | -2.25 | -43.30% | 76 | Short 69%, Neutral 30%, Long 1% |
| PPO | 3 | +10.83% | 0.19 | -16.00% | 26 | Long 78%, Short 14%, Neutral 9% |
