# Feature ablation · val split

Same agent, same seeds and settings, base features versus extended features (base + 5 FRED macro features + 3 regime probabilities). Paired block bootstrap on the seed-averaged daily returns; an interval containing zero means no detectable effect.

| Agent | Sharpe, base | Sharpe, extended | Extended minus base, 95% CI | Total return base → extended |
|---|---|---|---|---|
| MuZero | -0.03 | 0.06 | -0.75 to +0.95 | -5.24% → +0.08% |
| PPO | 0.03 | -0.18 | -1.24 to +0.85 | -2.09% → -6.79% |
