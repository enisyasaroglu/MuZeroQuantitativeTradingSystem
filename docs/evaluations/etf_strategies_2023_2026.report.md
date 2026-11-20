# Etf strategies 2023 2026

2023-11-01 to 2026-11-13 (762 trading days) · assets EEM, EFA, GLD, IEF, SPY, TLT · fees 0.100%, slippage 0.020% · fills: next close · starting cash 100,000

Code `5925e5dd8441be8182ba57d558c7255238e8df16` · data SHA-256 `4f745c6d65c451b4…` · created 2026-11-20T02:24:34+00:00 · 54 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 4.33% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| muzero | +16.4% | +5.2% | +12.8% | 0.12 (-0.87 to +1.07) | 3% | 0.17 | -14.0% | -2.12 to -0.04 | +0.2% | 1.70 |
| equal_weight | +41.7% | +12.2% | +10.8% | 0.72 (-0.25 to +1.65) | 20% | 1.03 | -9.0% | -1.34 to +0.38 | +0.2% | 1.59 |
| risk_parity (window 60) | +25.6% | +7.8% | +8.4% | 0.42 (-0.54 to +1.37) | 8% | 0.59 | -7.7% | -1.71 to +0.17 | +0.5% | 3.78 |
| inverse_volatility (window 60) | +27.7% | +8.4% | +8.6% | 0.48 (-0.47 to +1.42) | 10% | 0.68 | -7.2% | -1.63 to +0.21 | +0.4% | 3.07 |
| momentum (k 3, window 126) | +62.6% | +17.4% | +14.0% | 0.91 (+0.02 to +1.78) | 30% | 1.28 | -12.9% | -1.22 to +0.69 | +1.6% | 13.23 |
| trend_filter (window 200) | +25.3% | +7.7% | +8.8% | 0.40 (-0.60 to +1.35) | 8% | 0.54 | -8.8% | -1.69 to +0.09 | +1.0% | 8.09 |
| ma_crossover (fast 50, slow 200) | +29.7% | +9.0% | +9.7% | 0.49 (-0.42 to +1.38) | 10% | 0.69 | -10.7% | -1.55 to +0.15 | +0.3% | 2.13 |
| SPY buy and hold | +85.1% | +22.6% | +15.4% | 1.11 (+0.18 to +2.22) | – | 1.64 | -18.8% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 33 strategy configurations tried in this database. The best of 33 strategies with no skill would show a Sharpe of about 1.21 by luck.

## Rolling 6-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| muzero | 6 | 100% | 17% | – | +0.3% | +7.0% |
| equal_weight | 6 | 83% | 33% | 67% | -3.7% | +13.7% |
| risk_parity (window 60) | 6 | 83% | 17% | 50% | -3.8% | +9.3% |
| inverse_volatility (window 60) | 6 | 83% | 17% | 67% | -3.4% | +9.4% |
| momentum (k 3, window 126) | 6 | 83% | 33% | 67% | -2.9% | +16.8% |
| trend_filter (window 200) | 6 | 67% | 0% | 67% | -2.5% | +12.1% |
| ma_crossover (fast 50, slow 200) | 6 | 67% | 33% | 67% | -1.9% | +11.4% |

## Walk-forward

Settings chosen each window by Sharpe over the previous 12 months. Switching settings is not charged a rebalancing cost.

| Strategy | Test period from | Walk-forward return / Sharpe | Fixed settings return / Sharpe | SPY return / Sharpe |
|---|---|---|---|---|
| risk_parity (window 60) | 2024-11-01 | +7.5% / 0.01 | +10.5% / 0.17 | +36.0% / 0.78 |
| inverse_volatility (window 60) | 2024-11-01 | +11.0% / 0.20 | +11.0% / 0.20 | +36.0% / 0.78 |
| momentum (k 3, window 126) | 2024-11-01 | +21.6% / 0.44 | +33.6% / 0.77 | +36.0% / 0.78 |
| trend_filter (window 200) | 2024-11-01 | +7.2% / 0.00 | +13.6% / 0.32 | +36.0% / 0.78 |
| ma_crossover (fast 50, slow 200) | 2024-11-01 | +21.0% / 0.57 | +15.3% / 0.36 | +36.0% / 0.78 |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (55 days): return / Sharpe | uptrend (707 days): return / Sharpe |
|---|---|---|
| muzero | +67.5% / 2.16 | +1.0% / -0.32 |
| equal_weight | +41.2% / 2.07 | +9.9% / 0.55 |
| risk_parity (window 60) | +18.7% / 1.19 | +7.0% / 0.33 |
| inverse_volatility (window 60) | +22.5% / 1.40 | +7.4% / 0.37 |
| momentum (k 3, window 126) | +58.7% / 3.28 | +13.8% / 0.69 |
| trend_filter (window 200) | +17.8% / 1.30 | +7.1% / 0.31 |
| ma_crossover (fast 50, slow 200) | +36.2% / 1.85 | +7.0% / 0.29 |
| SPY | +49.0% / 1.25 | +19.4% / 1.20 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (388 days): return / Sharpe | volatile (374 days): return / Sharpe |
|---|---|---|
| muzero | -7.3% / -1.37 | +19.5% / 0.95 |
| equal_weight | +1.8% / -0.27 | +22.9% / 1.57 |
| risk_parity (window 60) | -0.5% / -0.61 | +16.6% / 1.39 |
| inverse_volatility (window 60) | -0.4% / -0.60 | +17.6% / 1.46 |
| momentum (k 3, window 126) | +9.0% / 0.34 | +25.5% / 1.45 |
| trend_filter (window 200) | +0.9% / -0.41 | +15.1% / 1.19 |
| ma_crossover (fast 50, slow 200) | +0.1% / -0.51 | +18.4% / 1.30 |
| SPY | +11.2% / 0.58 | +32.3% / 1.51 |

## Stress periods

| Period | Dates | muzero | equal_weight | risk_parity (window 60) | inverse_volatility (window 60) | momentum (k 3, window 126) | trend_filter (window 200) | ma_crossover (fast 50, slow 200) | SPY |
|---|---|---|---|---|---|---|---|---|---|
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -10.8% | -7.1% | -5.3% | -5.7% | -1.7% | -4.4% | -6.6% | -11.5% |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| muzero | 0 | +17.1% | 0.13 | 0 |
| muzero | 1 | +16.4% | 0.12 | 667 |
| muzero | 2 | +15.7% | 0.10 | 1,329 |
| muzero | 4 | +14.3% | 0.07 | 2,644 |
| equal_weight | 0 | +42.6% | 0.74 | 0 |
| equal_weight | 1 | +41.7% | 0.72 | 732 |
| equal_weight | 2 | +40.8% | 0.70 | 1,458 |
| equal_weight | 4 | +39.1% | 0.66 | 2,890 |
| risk_parity (window 60) | 0 | +27.3% | 0.48 | 0 |
| risk_parity (window 60) | 1 | +25.6% | 0.42 | 1,647 |
| risk_parity (window 60) | 2 | +23.8% | 0.37 | 3,266 |
| risk_parity (window 60) | 4 | +20.4% | 0.26 | 6,420 |
| inverse_volatility (window 60) | 0 | +29.2% | 0.52 | 0 |
| inverse_volatility (window 60) | 1 | +27.7% | 0.48 | 1,349 |
| inverse_volatility (window 60) | 2 | +26.2% | 0.44 | 2,677 |
| inverse_volatility (window 60) | 4 | +23.3% | 0.35 | 5,276 |
| momentum (k 3, window 126) | 0 | +71.2% | 1.03 | 0 |
| momentum (k 3, window 126) | 1 | +62.6% | 0.91 | 6,498 |
| momentum (k 3, window 126) | 2 | +54.4% | 0.79 | 12,635 |
| momentum (k 3, window 126) | 4 | +39.3% | 0.55 | 23,905 |
| trend_filter (window 200) | 0 | +29.1% | 0.51 | 0 |
| trend_filter (window 200) | 1 | +25.3% | 0.40 | 3,348 |
| trend_filter (window 200) | 2 | +21.6% | 0.29 | 6,587 |
| trend_filter (window 200) | 4 | +14.5% | 0.06 | 12,748 |
| ma_crossover (fast 50, slow 200) | 0 | +30.7% | 0.51 | 0 |
| ma_crossover (fast 50, slow 200) | 1 | +29.7% | 0.49 | 905 |
| ma_crossover (fast 50, slow 200) | 2 | +28.6% | 0.46 | 1,801 |
| ma_crossover (fast 50, slow 200) | 4 | +26.5% | 0.41 | 3,564 |

## Sensitivity to settings

| Strategy | Setting | Values: Sharpe |
|---|---|---|
| risk_parity (window 60) | window | 30: 0.27, 45: 0.39, 60*: 0.42, 75: 0.43, 90: 0.46 |
| inverse_volatility (window 60) | window | 30: 0.42, 45: 0.46, 60*: 0.48, 75: 0.49, 90: 0.50 |
| momentum (k 3, window 126) | k | 2: 0.87, 3*: 0.91, 4: 0.69 |
| momentum (k 3, window 126) | window | 63: 0.27, 94: 0.55, 126*: 0.91, 158: 0.76, 189: 0.66 |
| trend_filter (window 200) | window | 100: 0.44, 150: 0.35, 200*: 0.40, 250: 0.24, 300: 0.30 |
| ma_crossover (fast 50, slow 200) | fast | 25: 0.58, 38: 0.58, 50*: 0.49, 62: 0.54, 75: 0.52 |
| ma_crossover (fast 50, slow 200) | slow | 100: 0.56, 150: 0.52, 200*: 0.49, 250: 0.66, 300: 0.71 |

\* the chosen value
