# base · test split · realistic costs

423 trading days, 2024-04-25 to 2025-12-31. Agents: seeds [1, 2, 3], final checkpoints. Sharpe is annualised, in excess of the 3-month T-bill rate. Intervals: 95% circular block bootstrap (20-day blocks, 5000 resamples); agent intervals use the seed-averaged daily returns. "vs Buy-and-Hold" is the paired Sharpe difference; an interval containing zero means no detectable difference.

| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI | Sharpe vs Buy-and-Hold, 95% CI | Max drawdown | Most used actions |
|---|---|---|---|---|---|---|
| **MuZero** | +37.67% (+37.67% to +37.67%) | 0.94 (0.94 to 0.94) | -0.20 to +2.53 | +0.00 to +0.00 | -18.76% | Long 100% |
| **PPO** | +40.96% (+38.55% to +45.05%) | 1.12 (0.96 to 1.26) | +0.11 to +2.58 | -0.19 to +0.61 | -15.85% | Long 83%, Neutral 16%, Short 1% |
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
| MuZero | 1 | +37.67% | 0.94 | -18.76% | 0 | Long 100% |
| MuZero | 2 | +37.67% | 0.94 | -18.76% | 0 | Long 100% |
| MuZero | 3 | +37.67% | 0.94 | -18.76% | 0 | Long 100% |
| PPO | 1 | +38.55% | 0.96 | -18.76% | 2 | Long 99%, Neutral 1% |
| PPO | 2 | +45.05% | 1.12 | -18.76% | 2 | Long 98%, Short 2% |
| PPO | 3 | +39.26% | 1.26 | -10.04% | 13 | Long 52%, Neutral 48% |
