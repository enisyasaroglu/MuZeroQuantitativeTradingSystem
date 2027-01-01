# Etf strategies 2023 2026

2023-11-01 to 2026-11-13 (762 trading days) · assets EEM, EFA, GLD, IEF, SPY, TLT · fees 0.100%, slippage 0.020% · fills: next close · rebalances daily · starting cash 100,000

Code `7f159f2c4f90d9bb0d3443ef8a49c1d20f3a6c22` · data SHA-256 `cdd230fe8dcb9b87…` · created 2026-11-21T11:23:16+00:00 · 54 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 4.33% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| muzero | +29.6% | +9.0% | +12.6% | 0.40 (-0.53 to +1.35) | 8% | 0.60 | -14.0% | -1.76 to +0.22 | +0.2% | 1.73 |
| equal_weight | +52.6% | +15.0% | +10.8% | 0.95 (-0.02 to +1.90) | 32% | 1.37 | -8.8% | -1.08 to +0.62 | +0.2% | 1.58 |
| risk_parity (window 60) | +36.5% | +10.8% | +8.4% | 0.75 (-0.20 to +1.71) | 21% | 1.07 | -6.3% | -1.36 to +0.50 | +0.5% | 3.77 |
| inverse_volatility (window 60) | +39.0% | +11.5% | +8.5% | 0.81 (-0.15 to +1.77) | 24% | 1.17 | -6.5% | -1.29 to +0.54 | +0.4% | 3.06 |
| momentum (k 3, window 126) | +71.3% | +19.5% | +13.9% | 1.04 (+0.14 to +1.91) | 38% | 1.46 | -12.9% | -1.09 to +0.81 | +1.6% | 13.15 |
| trend_filter (window 200) | +35.7% | +10.6% | +8.8% | 0.70 (-0.32 to +1.65) | 19% | 0.97 | -8.6% | -1.39 to +0.40 | +1.0% | 8.06 |
| ma_crossover (fast 50, slow 200) | +40.2% | +11.8% | +9.7% | 0.75 (-0.16 to +1.66) | 21% | 1.08 | -9.3% | -1.26 to +0.38 | +0.3% | 2.12 |
| SPY buy and hold | +85.1% | +22.6% | +15.4% | 1.11 (+0.18 to +2.22) | – | 1.64 | -18.8% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 33 strategy configurations tried in this database. The best of 33 strategies with no skill would show a Sharpe of about 1.21 by luck.

## Rolling 6-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| muzero | 6 | 100% | 17% | – | +2.3% | +8.5% |
| equal_weight | 6 | 83% | 33% | 67% | -2.5% | +15.1% |
| risk_parity (window 60) | 6 | 83% | 17% | 67% | -2.3% | +10.8% |
| inverse_volatility (window 60) | 6 | 83% | 17% | 67% | -1.9% | +11.0% |
| momentum (k 3, window 126) | 6 | 83% | 33% | 67% | -2.0% | +18.1% |
| trend_filter (window 200) | 6 | 83% | 33% | 67% | -1.1% | +13.5% |
| ma_crossover (fast 50, slow 200) | 6 | 83% | 33% | 67% | -0.6% | +12.8% |

## Walk-forward

Settings chosen each window by Sharpe over the previous 12 months. Switching settings is not charged a rebalancing cost.

| Strategy | Test period from | Walk-forward return / Sharpe | Fixed settings return / Sharpe | SPY return / Sharpe |
|---|---|---|---|---|
| risk_parity (window 60) | 2024-11-01 | +13.5% / 0.32 | +17.1% / 0.52 | +36.0% / 0.78 |
| inverse_volatility (window 60) | 2024-11-01 | +17.8% / 0.55 | +17.8% / 0.55 | +36.0% / 0.78 |
| momentum (k 3, window 126) | 2024-11-01 | +25.5% / 0.54 | +38.4% / 0.89 | +36.0% / 0.78 |
| trend_filter (window 200) | 2024-11-01 | +12.7% / 0.26 | +19.8% / 0.61 | +36.0% / 0.78 |
| ma_crossover (fast 50, slow 200) | 2024-11-01 | +25.8% / 0.76 | +21.7% / 0.62 | +36.0% / 0.78 |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (55 days): return / Sharpe | uptrend (707 days): return / Sharpe |
|---|---|---|
| muzero | +67.8% / 2.17 | +4.8% / 0.05 |
| equal_weight | +43.1% / 2.17 | +12.3% / 0.80 |
| risk_parity (window 60) | +21.6% / 1.43 | +9.8% / 0.68 |
| inverse_volatility (window 60) | +25.2% / 1.61 | +10.2% / 0.72 |
| momentum (k 3, window 126) | +59.8% / 3.35 | +15.6% / 0.82 |
| trend_filter (window 200) | +20.0% / 1.51 | +9.7% / 0.62 |
| ma_crossover (fast 50, slow 200) | +38.2% / 1.97 | +9.6% / 0.59 |
| SPY | +49.0% / 1.25 | +19.4% / 1.20 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (388 days): return / Sharpe | volatile (374 days): return / Sharpe |
|---|---|---|
| muzero | -2.7% / -0.86 | +21.9% / 1.10 |
| equal_weight | +4.9% / 0.05 | +24.6% / 1.72 |
| risk_parity (window 60) | +2.7% / -0.22 | +18.9% / 1.66 |
| inverse_volatility (window 60) | +3.0% / -0.18 | +19.9% / 1.71 |
| momentum (k 3, window 126) | +11.3% / 0.52 | +26.6% / 1.52 |
| trend_filter (window 200) | +3.9% / -0.06 | +17.3% / 1.45 |
| ma_crossover (fast 50, slow 200) | +3.1% / -0.16 | +20.5% / 1.49 |
| SPY | +11.2% / 0.58 | +32.3% / 1.51 |

## Stress periods

| Period | Dates | muzero | equal_weight | risk_parity (window 60) | inverse_volatility (window 60) | momentum (k 3, window 126) | trend_filter (window 200) | ma_crossover (fast 50, slow 200) | SPY |
|---|---|---|---|---|---|---|---|---|---|
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -10.8% | -7.1% | -5.3% | -5.7% | -1.6% | -4.4% | -6.5% | -11.5% |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| muzero | 0 | +30.4% | 0.42 | 0 |
| muzero | 1 | +29.6% | 0.40 | 722 |
| muzero | 2 | +28.8% | 0.38 | 1,439 |
| muzero | 4 | +27.2% | 0.35 | 2,862 |
| equal_weight | 0 | +53.6% | 0.97 | 0 |
| equal_weight | 1 | +52.6% | 0.95 | 760 |
| equal_weight | 2 | +51.6% | 0.93 | 1,514 |
| equal_weight | 4 | +49.8% | 0.89 | 3,001 |
| risk_parity (window 60) | 0 | +38.4% | 0.81 | 0 |
| risk_parity (window 60) | 1 | +36.5% | 0.75 | 1,714 |
| risk_parity (window 60) | 2 | +34.6% | 0.70 | 3,398 |
| risk_parity (window 60) | 4 | +30.8% | 0.59 | 6,678 |
| inverse_volatility (window 60) | 0 | +40.7% | 0.86 | 0 |
| inverse_volatility (window 60) | 1 | +39.0% | 0.81 | 1,406 |
| inverse_volatility (window 60) | 2 | +37.5% | 0.77 | 2,791 |
| inverse_volatility (window 60) | 4 | +34.3% | 0.68 | 5,501 |
| momentum (k 3, window 126) | 0 | +80.3% | 1.16 | 0 |
| momentum (k 3, window 126) | 1 | +71.3% | 1.04 | 6,660 |
| momentum (k 3, window 126) | 2 | +62.7% | 0.92 | 12,947 |
| momentum (k 3, window 126) | 4 | +46.7% | 0.67 | 24,487 |
| trend_filter (window 200) | 0 | +39.8% | 0.81 | 0 |
| trend_filter (window 200) | 1 | +35.7% | 0.70 | 3,483 |
| trend_filter (window 200) | 2 | +31.7% | 0.59 | 6,851 |
| trend_filter (window 200) | 4 | +24.0% | 0.36 | 13,256 |
| ma_crossover (fast 50, slow 200) | 0 | +41.3% | 0.78 | 0 |
| ma_crossover (fast 50, slow 200) | 1 | +40.2% | 0.75 | 941 |
| ma_crossover (fast 50, slow 200) | 2 | +39.0% | 0.73 | 1,872 |
| ma_crossover (fast 50, slow 200) | 4 | +36.8% | 0.67 | 3,703 |

## Sensitivity to settings

| Strategy | Setting | Values: Sharpe |
|---|---|---|
| risk_parity (window 60) | window | 30: 0.58, 45: 0.73, 60*: 0.75, 75: 0.77, 90: 0.79 |
| inverse_volatility (window 60) | window | 30: 0.76, 45: 0.80, 60*: 0.81, 75: 0.83, 90: 0.83 |
| momentum (k 3, window 126) | k | 2: 0.97, 3*: 1.04, 4: 0.86 |
| momentum (k 3, window 126) | window | 63: 0.41, 94: 0.70, 126*: 1.04, 158: 0.89, 189: 0.78 |
| trend_filter (window 200) | window | 100: 0.79, 150: 0.68, 200*: 0.70, 250: 0.53, 300: 0.58 |
| ma_crossover (fast 50, slow 200) | fast | 25: 0.87, 38: 0.84, 50*: 0.75, 62: 0.81, 75: 0.79 |
| ma_crossover (fast 50, slow 200) | slow | 100: 0.86, 150: 0.81, 200*: 0.75, 250: 0.92, 300: 0.96 |

\* the chosen value
