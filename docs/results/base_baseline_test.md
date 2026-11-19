# base · test split · baseline costs

423 trading days, 2024-04-25 to 2025-12-31. Agents: seeds [1, 2, 3], final checkpoints. Sharpe is annualised. Intervals: 95% circular block bootstrap (20-day blocks, 5000 resamples); agent intervals use the seed-averaged daily returns. "vs Buy-and-Hold" is the paired Sharpe difference; an interval containing zero means no detectable difference.

| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI | Sharpe vs Buy-and-Hold, 95% CI | Max drawdown | Most used actions |
|---|---|---|---|---|---|---|
| **MuZero** | +37.69% (+37.69% to +37.69%) | 1.20 (1.20 to 1.20) | +0.04 to +2.85 | +0.00 to +0.00 | -18.76% | Long 100% |
| **PPO** | +39.29% (+34.41% to +44.93%) | 1.35 (1.22 to 1.44) | +0.35 to +2.91 | -0.20 to +0.60 | -15.85% | Long 83%, Neutral 16%, Short 1% |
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
| MuZero | 1 | +37.69% | 1.20 | -18.76% | 0 | Long 100% |
| MuZero | 2 | +37.69% | 1.20 | -18.76% | 0 | Long 100% |
| MuZero | 3 | +37.69% | 1.20 | -18.76% | 0 | Long 100% |
| PPO | 1 | +38.54% | 1.22 | -18.76% | 2 | Long 99%, Neutral 1% |
| PPO | 2 | +44.93% | 1.38 | -18.76% | 2 | Long 98%, Short 2% |
| PPO | 3 | +34.41% | 1.44 | -10.04% | 13 | Long 52%, Neutral 48% |
