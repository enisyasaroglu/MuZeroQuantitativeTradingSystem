# Feature ablation · test split

Same agent, same seeds and settings, base features versus extended features (base + 5 FRED macro features + 3 regime probabilities). Paired block bootstrap on the seed-averaged daily returns; an interval containing zero means no detectable effect.

| Agent | Sharpe, base | Sharpe, extended | Extended minus base, 95% CI | Total return base → extended |
|---|---|---|---|---|
| MuZero | 1.20 | 0.60 | -2.88 to +0.94 | +37.69% → +9.85% |
| PPO | 1.42 | -0.77 | -5.40 to -0.03 | +39.61% → -6.37% |
