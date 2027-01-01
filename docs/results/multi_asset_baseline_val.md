# multi_asset · val split · baseline costs

542 trading days, 2021-09-03 to 2023-10-30. Agents: seeds [1, 2, 3], final checkpoints. Sharpe is annualised. Intervals: 95% circular block bootstrap (20-day blocks, 5000 resamples); agent intervals use the seed-averaged daily returns. "vs Equal weight" is the paired Sharpe difference; an interval containing zero means no detectable difference.

| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI | Sharpe vs Equal weight, 95% CI | Max drawdown | Most used actions |
|---|---|---|---|---|---|---|
| **MuZero** | -12.19% (-15.79% to -9.11%) | -0.52 (-0.74 to -0.17) | -2.01 to +0.92 | -0.23 to +0.53 | -21.22% | Optimizer 33%, All-EFA 27%, All-IEF 24% |
| **PPO** | -10.17% (-14.32% to -7.47%) | -0.35 (-0.69 to -0.11) | -1.67 to +1.03 | -0.24 to +0.93 | -23.13% | All-SPY 27%, Optimizer 25%, Cash 18% |
| Equal weight | -16.57% | -0.69 | -2.09 to +0.74 | n/a | -23.92% | EqualWeight 100% |
| Cash | +0.00% | 0.00 | n/a | n/a | +0.00% | Cash 100% |
| All SPY | -5.24% | -0.03 | -1.19 to +1.22 | -0.20 to +1.50 | -24.50% | All-SPY 100% |
| Risk parity | -15.79% | -0.74 | -2.16 to +0.72 | -0.26 to +0.14 | -23.47% | Optimizer 100% |
| Mean-variance | -15.82% | -0.70 | -2.13 to +0.77 | -0.75 to +0.69 | -22.66% | Optimizer 100% |
| HRP | -14.47% | -0.73 | -2.16 to +0.70 | -0.48 to +0.38 | -21.58% | Optimizer 100% |
| Min CVaR | -13.59% | -0.70 | -2.12 to +0.69 | -0.74 to +0.71 | -20.26% | Optimizer 100% |
| PSO | -16.36% | -0.47 | -1.77 to +0.95 | -0.64 to +1.28 | -30.66% | Optimizer 100% |

Rows marked (extra) are reference strategies added after pre-registration (docs/preregistration.md).

## Per seed

| Agent | Seed | Total return | Sharpe | Max drawdown | Position changes | Most used actions |
|---|---|---|---|---|---|---|
| MuZero | 1 | -9.11% | -0.17 | -27.06% | 1 | All-EFA 80%, Cash 20% |
| MuZero | 2 | -15.79% | -0.74 | -23.47% | 0 | Optimizer 100% |
| MuZero | 3 | -11.66% | -0.64 | -13.13% | 1 | All-IEF 73%, Cash 27% |
| PPO | 1 | -7.47% | -0.11 | -20.36% | 35 | All-SPY 73%, Optimizer 8%, All-IEF 8% |
| PPO | 2 | -8.73% | -0.24 | -28.61% | 57 | All-GLD 26%, Cash 25%, Optimizer 20% |
| PPO | 3 | -14.32% | -0.69 | -20.43% | 58 | Optimizer 46%, EqualWeight 26%, Cash 24% |
