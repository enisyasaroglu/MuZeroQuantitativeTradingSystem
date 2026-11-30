# multi_asset · test split · realistic costs

423 trading days, 2024-04-25 to 2025-12-31. Agents: seeds [1, 2, 3], final checkpoints. Sharpe is annualised, in excess of the 3-month T-bill rate. Intervals: 95% circular block bootstrap (20-day blocks, 5000 resamples); agent intervals use the seed-averaged daily returns. "vs Equal weight" is the paired Sharpe difference; an interval containing zero means no detectable difference.

| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI | Sharpe vs Equal weight, 95% CI | Max drawdown | Most used actions |
|---|---|---|---|---|---|---|
| **MuZero** | +16.84% (+6.96% to +26.32%) | 0.52 (-0.09 to 1.19) | -0.45 to +2.13 | -1.17 to -0.18 | -7.86% | Optimizer 33%, Cash 32%, All-EFA 20% |
| **PPO** | +29.18% (+18.89% to +41.21%) | 0.96 (0.71 to 1.32) | +0.22 to +2.41 | -0.84 to +0.45 | -8.70% | Optimizer 31%, All-SPY 27%, Cash 20% |
| Equal weight | +34.43% | 1.41 | +0.26 to +2.79 | n/a | -7.73% | EqualWeight 100% |
| Cash | +7.64% | 0.00 | n/a | n/a | +0.00% | Cash 100% |
| All SPY | +37.67% | 0.94 | -0.20 to +2.53 | -1.46 to +0.73 | -18.76% | All-SPY 100% |
| Risk parity | +26.32% | 1.19 | +0.03 to +2.48 | -0.64 to +0.11 | -6.18% | Optimizer 100% |
| Mean-variance | +13.91% | 0.51 | -0.65 to +1.74 | -1.94 to +0.06 | -6.22% | Optimizer 100% |
| HRP | +19.21% | 0.91 | -0.30 to +2.13 | -1.31 to +0.16 | -6.25% | Optimizer 100% |
| Min CVaR | +19.58% | 1.06 | -0.24 to +2.24 | -1.51 to +0.72 | -6.09% | Optimizer 100% |
| PSO | +21.72% | 0.70 | -0.28 to +1.72 | -1.83 to +0.29 | -5.92% | Optimizer 100% |

Rows marked (extra) are reference strategies added after pre-registration (docs/preregistration.md).

## Per seed

| Agent | Seed | Total return | Sharpe | Max drawdown | Position changes | Most used actions |
|---|---|---|---|---|---|---|
| MuZero | 1 | +17.25% | 0.44 | -14.05% | 1 | All-EFA 61%, Cash 39% |
| MuZero | 2 | +26.32% | 1.19 | -6.18% | 0 | Optimizer 100% |
| MuZero | 3 | +6.96% | -0.09 | -3.33% | 1 | Cash 56%, All-IEF 44% |
| PPO | 1 | +27.45% | 0.71 | -14.59% | 17 | All-SPY 78%, Optimizer 18%, All-IEF 4% |
| PPO | 2 | +41.21% | 1.32 | -6.44% | 31 | All-GLD 48%, Cash 37%, Optimizer 8% |
| PPO | 3 | +18.89% | 0.85 | -5.05% | 35 | Optimizer 66%, Cash 22%, EqualWeight 10% |
