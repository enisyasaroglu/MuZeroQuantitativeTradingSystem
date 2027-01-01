# base · test split · high costs

423 trading days, 2024-04-25 to 2025-12-31. Agents: seeds [1, 2, 3], final checkpoints. Sharpe is annualised, in excess of the 3-month T-bill rate. Intervals: 95% circular block bootstrap (20-day blocks, 5000 resamples); agent intervals use the seed-averaged daily returns. "vs Buy-and-Hold" is the paired Sharpe difference; an interval containing zero means no detectable difference.

| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI | Sharpe vs Buy-and-Hold, 95% CI | Max drawdown | Most used actions |
|---|---|---|---|---|---|---|
| **MuZero** | +37.49% (+37.49% to +37.49%) | 0.94 (0.94 to 0.94) | -0.20 to +2.52 | +0.00 to +0.00 | -18.76% | Long 100% |
| **PPO** | +39.66% (+36.93% to +44.03%) | 1.08 (0.95 to 1.19) | +0.07 to +2.54 | -0.21 to +0.56 | -15.85% | Long 83%, Neutral 16%, Short 1% |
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
| MuZero | 1 | +37.49% | 0.94 | -18.76% | 0 | Long 100% |
| MuZero | 2 | +37.49% | 0.94 | -18.76% | 0 | Long 100% |
| MuZero | 3 | +37.49% | 0.94 | -18.76% | 0 | Long 100% |
| PPO | 1 | +38.01% | 0.95 | -18.76% | 2 | Long 99%, Neutral 1% |
| PPO | 2 | +44.03% | 1.10 | -18.76% | 2 | Long 98%, Short 2% |
| PPO | 3 | +36.93% | 1.19 | -10.04% | 13 | Long 52%, Neutral 48% |
