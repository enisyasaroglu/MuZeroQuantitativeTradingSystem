# multi_asset · test split · high costs

423 trading days, 2024-04-25 to 2025-12-31. Agents: seeds [1, 2, 3], final checkpoints. Sharpe is annualised, in excess of the 3-month T-bill rate. Intervals: 95% circular block bootstrap (20-day blocks, 5000 resamples); agent intervals use the seed-averaged daily returns. "vs Equal weight" is the paired Sharpe difference; an interval containing zero means no detectable difference.

| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI | Sharpe vs Equal weight, 95% CI | Max drawdown | Most used actions |
|---|---|---|---|---|---|---|
| **MuZero** | +16.40% (+6.82% to +25.44%) | 0.49 (-0.11 to 1.14) | -0.48 to +2.09 | -1.17 to -0.19 | -7.92% | Optimizer 33%, Cash 32%, All-EFA 20% |
| **PPO** | +23.62% (+14.01% to +34.31%) | 0.71 (0.50 to 1.08) | -0.04 to +2.08 | -1.11 to +0.17 | -9.21% | Optimizer 31%, All-SPY 27%, Cash 20% |
| Equal weight | +33.89% | 1.38 | +0.24 to +2.76 | n/a | -7.75% | EqualWeight 100% |
| Cash | +7.64% | 0.00 | n/a | n/a | +0.00% | Cash 100% |
| All SPY | +37.49% | 0.94 | -0.20 to +2.52 | -1.44 to +0.75 | -18.76% | All-SPY 100% |
| Risk parity | +25.44% | 1.14 | -0.02 to +2.42 | -0.67 to +0.08 | -6.25% | Optimizer 100% |
| Mean-variance | +11.85% | 0.36 | -0.79 to +1.56 | -2.07 to -0.06 | -6.43% | Optimizer 100% |
| HRP | +18.24% | 0.84 | -0.36 to +2.05 | -1.35 to +0.11 | -6.34% | Optimizer 100% |
| Min CVaR | +18.21% | 0.94 | -0.34 to +2.11 | -1.60 to +0.63 | -6.21% | Optimizer 100% |
| PSO | +18.65% | 0.56 | -0.41 to +1.58 | -1.95 to +0.18 | -6.00% | Optimizer 100% |

Rows marked (extra) are reference strategies added after pre-registration (docs/preregistration.md).

## Per seed

| Agent | Seed | Total return | Sharpe | Max drawdown | Position changes | Most used actions |
|---|---|---|---|---|---|---|
| MuZero | 1 | +16.94% | 0.43 | -14.05% | 1 | All-EFA 61%, Cash 39% |
| MuZero | 2 | +25.44% | 1.14 | -6.25% | 0 | Optimizer 100% |
| MuZero | 3 | +6.82% | -0.11 | -3.46% | 1 | Cash 56%, All-IEF 44% |
| PPO | 1 | +22.54% | 0.56 | -14.67% | 17 | All-SPY 78%, Optimizer 18%, All-IEF 4% |
| PPO | 2 | +34.31% | 1.08 | -6.69% | 31 | All-GLD 48%, Cash 37%, Optimizer 8% |
| PPO | 3 | +14.01% | 0.50 | -6.29% | 35 | Optimizer 66%, Cash 22%, EqualWeight 10% |
