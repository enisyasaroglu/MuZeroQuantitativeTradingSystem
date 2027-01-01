# Cost sensitivity · test split

baseline: 0.1% per unit traded. realistic: + 2 bp slippage, 0.5%/yr short borrow, cash earns the lagged 3-month T-bill rate. high: 0.2% fee, 5 bp slippage, 2%/yr borrow, cash interest. Sharpe is in excess of the T-bill rate whenever cash earns it. Agents: seed means.

## base

| Strategy | baseline | realistic | high |
|---|---|---|---|
| MuZero | +37.69% / 1.20 | +37.67% / 0.94 | +37.49% / 0.94 |
| PPO | +39.29% / 1.35 | +40.96% / 1.12 | +39.66% / 1.08 |
| Buy-and-Hold | +37.69% / 1.20 | +37.67% / 0.94 | +37.49% / 0.94 |
| Cash | +0.00% / 0.00 | +7.64% / 0.00 | +7.64% / 0.00 |
| SMA(50) | +25.20% / 1.34 | +26.55% / 0.98 | +23.14% / 0.82 |

## extended

| Strategy | baseline | realistic | high |
|---|---|---|---|
| MuZero | +9.94% / 0.36 | +15.14% / 0.26 | +12.95% / 0.19 |
| PPO | -4.32% / -0.20 | -0.56% / -0.33 | -5.13% / -0.54 |
| Buy-and-Hold | +37.69% / 1.20 | +37.67% / 0.94 | +37.49% / 0.94 |
| Cash | +0.00% / 0.00 | +7.64% / 0.00 | +7.64% / 0.00 |
| SMA(50) | +25.20% / 1.34 | +26.55% / 0.98 | +23.14% / 0.82 |

## multi_asset

| Strategy | baseline | realistic | high |
|---|---|---|---|
| MuZero | +14.36% / 0.93 | +16.84% / 0.52 | +16.40% / 0.49 |
| PPO | +28.17% / 1.32 | +29.18% / 0.96 | +23.62% / 0.71 |
| Equal weight | +34.51% / 1.86 | +34.43% / 1.41 | +33.89% / 1.38 |
| Cash | +0.00% / 0.00 | +7.64% / 0.00 | +7.64% / 0.00 |
| All SPY | +37.69% / 1.20 | +37.67% / 0.94 | +37.49% / 0.94 |
| Risk parity | +26.45% / 1.73 | +26.32% / 1.19 | +25.44% / 1.14 |
| Mean-variance | +14.23% / 1.16 | +13.91% / 0.51 | +11.85% / 0.36 |
| HRP | +19.36% / 1.55 | +19.21% / 0.91 | +18.24% / 0.84 |
| Min CVaR | +19.79% / 1.79 | +19.58% / 1.06 | +18.21% / 0.94 |
| PSO | +22.19% / 1.10 | +21.72% / 0.70 | +18.65% / 0.56 |

