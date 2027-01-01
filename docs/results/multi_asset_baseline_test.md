# multi_asset · test split · baseline costs

423 trading days, 2024-04-25 to 2025-12-31. Agents: seeds [1, 2, 3], final checkpoints. Sharpe is annualised. Intervals: 95% circular block bootstrap (20-day blocks, 5000 resamples); agent intervals use the seed-averaged daily returns. "vs Equal weight" is the paired Sharpe difference; an interval containing zero means no detectable difference.

| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI | Sharpe vs Equal weight, 95% CI | Max drawdown | Most used actions |
|---|---|---|---|---|---|---|
| **MuZero** | +14.36% (+2.38% to +26.45%) | 0.93 (0.41 to 1.73) | -0.06 to +2.65 | -1.18 to -0.20 | -7.85% | Optimizer 33%, Cash 32%, All-EFA 20% |
| **PPO** | +28.17% (+17.72% to +38.57%) | 1.32 (1.00 to 1.57) | +0.62 to +2.92 | -0.89 to +0.42 | -8.81% | Optimizer 31%, All-SPY 27%, Cash 20% |
| Equal weight | +34.51% | 1.86 | +0.68 to +3.31 | n/a | -7.73% | EqualWeight 100% |
| Cash | +0.00% | 0.00 | n/a | n/a | +0.00% | Cash 100% |
| All SPY | +37.69% | 1.20 | +0.04 to +2.85 | -1.66 to +0.55 | -18.76% | All-SPY 100% |
| Risk parity | +26.45% | 1.73 | +0.55 to +3.06 | -0.56 to +0.20 | -6.17% | Optimizer 100% |
| Mean-variance | +14.23% | 1.16 | -0.04 to +2.43 | -1.79 to +0.31 | -6.19% | Optimizer 100% |
| HRP | +19.36% | 1.55 | +0.35 to +2.79 | -1.16 to +0.37 | -6.24% | Optimizer 100% |
| Min CVaR | +19.79% | 1.79 | +0.49 to +2.99 | -1.27 to +1.05 | -6.08% | Optimizer 100% |
| PSO | +22.19% | 1.10 | +0.12 to +2.14 | -1.94 to +0.28 | -5.90% | Optimizer 100% |

Rows marked (extra) are reference strategies added after pre-registration (docs/preregistration.md).

## Per seed

| Agent | Seed | Total return | Sharpe | Max drawdown | Position changes | Most used actions |
|---|---|---|---|---|---|---|
| MuZero | 1 | +14.25% | 0.65 | -14.05% | 1 | All-EFA 61%, Cash 39% |
| MuZero | 2 | +26.45% | 1.73 | -6.17% | 0 | Optimizer 100% |
| MuZero | 3 | +2.38% | 0.41 | -3.31% | 1 | Cash 56%, All-IEF 44% |
| PPO | 1 | +28.22% | 1.00 | -14.59% | 17 | All-SPY 78%, Optimizer 18%, All-IEF 4% |
| PPO | 2 | +38.57% | 1.57 | -6.41% | 31 | All-GLD 48%, Cash 37%, Optimizer 8% |
| PPO | 3 | +17.72% | 1.38 | -5.43% | 35 | Optimizer 66%, Cash 22%, EqualWeight 10% |
