# Muzero search 2023 2026

2023-11-01 to 2026-11-13 (762 trading days) · assets EEM, EFA, GLD, IEF, SPY, TLT · fees 0.100%, slippage 0.020% · fills: next close · rebalances daily · starting cash 100,000

Code `07d3a4a20571066e8da92c541b38bc1f0e5ddd45` · data SHA-256 `a1cae4c00469e79b…` · created 2026-11-22T18:19:16+00:00 · 7 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 4.33% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| equal_weight | +52.6% | +15.0% | +10.8% | 0.95 (-0.02 to +1.90) | 60% | 1.37 | -8.8% | -1.08 to +0.62 | +0.2% | 1.58 |
| seed 1, search | +29.6% | +9.0% | +12.6% | 0.40 (-0.53 to +1.35) | 24% | 0.60 | -14.0% | -1.76 to +0.22 | +0.2% | 1.73 |
| seed 1, no search | +28.6% | +8.7% | +12.1% | 0.39 (-0.48 to +1.32) | 24% | 0.58 | -14.0% | -1.84 to +0.19 | +0.2% | 1.73 |
| seed 2, search | +36.4% | +10.8% | +8.4% | 0.75 (-0.20 to +1.71) | 47% | 1.07 | -6.3% | -1.36 to +0.50 | +0.5% | 3.77 |
| seed 2, no search | +36.4% | +10.8% | +8.4% | 0.75 (-0.20 to +1.71) | 47% | 1.07 | -6.3% | -1.36 to +0.50 | +0.5% | 3.77 |
| seed 3, search | +10.7% | +3.4% | +5.3% | -0.15 (-1.20 to +0.85) | 5% | -0.22 | -6.9% | -2.88 to +0.16 | +0.0% | 0.34 |
| seed 3, no search | +14.0% | +4.4% | +0.0% | -0.58 (-1.00 to +0.00) | 0% | -0.58 | +0.0% | -2.92 to -0.37 | +0.0% | 0.00 |
| SPY buy and hold | +85.1% | +22.6% | +15.4% | 1.11 (+0.18 to +2.22) | – | 1.64 | -18.8% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 7 strategy configurations tried in this database. The best of 7 strategies with no skill would show a Sharpe of about 0.80 by luck.

## Rolling 6-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| equal_weight | 6 | 83% | 33% | – | -2.5% | +15.1% |
| seed 1, search | 6 | 100% | 17% | 33% | +2.3% | +8.5% |
| seed 1, no search | 6 | 83% | 17% | 33% | -2.0% | +8.5% |
| seed 2, search | 6 | 83% | 17% | 17% | -2.3% | +10.8% |
| seed 2, no search | 6 | 83% | 17% | 17% | -2.3% | +10.8% |
| seed 3, search | 6 | 67% | 17% | 17% | -1.4% | +5.2% |
| seed 3, no search | 6 | 100% | 17% | 17% | +1.8% | +2.6% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (55 days): return / Sharpe | uptrend (707 days): return / Sharpe |
|---|---|---|
| equal_weight | +43.1% / 2.17 | +12.3% / 0.80 |
| seed 1, search | +67.8% / 2.17 | +4.8% / 0.05 |
| seed 1, no search | +69.5% / 2.23 | +4.3% / -0.00 |
| seed 2, search | +21.5% / 1.43 | +9.8% / 0.68 |
| seed 2, no search | +21.5% / 1.43 | +9.8% / 0.68 |
| seed 3, search | +1.5% / -0.36 | +3.7% / -0.13 |
| seed 3, no search | +4.0% / -2.14 | +4.3% / 0.00 |
| SPY | +49.0% / 1.25 | +19.4% / 1.20 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (388 days): return / Sharpe | volatile (374 days): return / Sharpe |
|---|---|---|
| equal_weight | +4.9% / 0.05 | +24.6% / 1.72 |
| seed 1, search | -2.7% / -0.86 | +21.9% / 1.10 |
| seed 1, no search | -2.5% / -0.88 | +21.0% / 1.09 |
| seed 2, search | +2.7% / -0.22 | +18.9% / 1.66 |
| seed 2, no search | +2.7% / -0.22 | +18.9% / 1.66 |
| seed 3, search | +1.4% / -0.60 | +5.7% / 0.24 |
| seed 3, no search | +4.4% / 0.00 | +4.3% / -0.82 |
| SPY | +11.2% / 0.58 | +32.3% / 1.51 |

## Stress periods

| Period | Dates | equal_weight | seed 1, search | seed 1, no search | seed 2, search | seed 2, no search | seed 3, search | seed 3, no search | SPY |
|---|---|---|---|---|---|---|---|---|---|
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -7.1% | -10.8% | -10.8% | -5.3% | -5.3% | -0.5% | +0.1% | -11.5% |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| equal_weight | 1 | +52.6% | 0.95 | 760 |
| seed 1, search | 1 | +29.6% | 0.40 | 722 |
| seed 1, no search | 1 | +28.6% | 0.39 | 732 |
| seed 2, search | 1 | +36.4% | 0.75 | 1,714 |
| seed 2, no search | 1 | +36.4% | 0.75 | 1,714 |
| seed 3, search | 1 | +10.7% | -0.15 | 136 |
| seed 3, no search | 1 | +14.0% | -0.58 | 0 |
