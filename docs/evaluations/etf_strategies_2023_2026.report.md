# Etf strategies 2023 2026

2023-11-01 to 2026-11-13 (762 trading days) · assets EEM, EFA, GLD, IEF, SPY, TLT · fees 0.100%, slippage 0.020% · fills: next close · starting cash 100,000

Code `d711d5f7c1a56ea71a84ac46f6fce77925271055` · data SHA-256 `54a88fd1089d9fb1…` · created 2026-11-19T10:46:11+00:00 · 54 simulations

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.
- Sharpe and Sortino use a zero risk-free rate; with cash yielding 4-5% (2023-2025) that flatters every strategy equally.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|
| muzero | +16.4% | +5.2% | +12.8% | 0.46 (-0.50 to +1.43) | 0.68 | -14.0% | -2.05 to +0.02 | +0.2% | 1.70 |
| equal_weight | +41.7% | +12.2% | +10.8% | 1.12 (+0.14 to +2.09) | 1.63 | -9.0% | -1.25 to +0.51 | +0.2% | 1.59 |
| risk_parity (window 60) | +25.6% | +7.8% | +8.4% | 0.94 (-0.03 to +1.91) | 1.34 | -7.7% | -1.51 to +0.43 | +0.5% | 3.78 |
| inverse_volatility (window 60) | +27.7% | +8.4% | +8.6% | 0.98 (+0.02 to +1.95) | 1.42 | -7.2% | -1.43 to +0.44 | +0.4% | 3.07 |
| momentum (k 3, window 126) | +62.6% | +17.4% | +14.0% | 1.22 (+0.30 to +2.12) | 1.73 | -12.9% | -1.25 to +0.75 | +1.6% | 13.23 |
| trend_filter (window 200) | +25.3% | +7.7% | +8.8% | 0.89 (-0.12 to +1.84) | 1.24 | -8.8% | -1.50 to +0.32 | +1.0% | 8.09 |
| ma_crossover (fast 50, slow 200) | +29.7% | +9.0% | +9.7% | 0.93 (-0.00 to +1.85) | 1.34 | -10.7% | -1.40 to +0.31 | +0.3% | 2.13 |
| SPY buy and hold | +85.1% | +22.6% | +15.4% | 1.40 (+0.43 to +2.57) | 2.07 | -18.8% | – | – | – |

An interval that contains zero means no detectable difference.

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
| risk_parity (window 60) | 2024-11-01 | +7.5% / 0.46 | +10.5% / 0.64 | +36.0% / 1.02 |
| inverse_volatility (window 60) | 2024-11-01 | +11.0% / 0.66 | +11.0% / 0.66 | +36.0% / 1.02 |
| momentum (k 3, window 126) | 2024-11-01 | +21.6% / 0.68 | +33.6% / 1.03 | +36.0% / 1.02 |
| trend_filter (window 200) | 2024-11-01 | +6.8% / 0.39 | +13.6% / 0.75 | +36.0% / 1.02 |
| ma_crossover (fast 50, slow 200) | 2024-11-01 | +19.5% / 0.89 | +15.3% / 0.74 | +36.0% / 1.02 |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (55 days): return / Sharpe | uptrend (707 days): return / Sharpe |
|---|---|---|
| muzero | +67.5% / 2.30 | +1.0% / 0.10 |
| equal_weight | +41.2% / 2.30 | +9.9% / 0.98 |
| risk_parity (window 60) | +18.7% / 1.53 | +7.0% / 0.87 |
| inverse_volatility (window 60) | +22.5% / 1.71 | +7.4% / 0.90 |
| momentum (k 3, window 126) | +58.7% / 3.52 | +13.8% / 1.01 |
| trend_filter (window 200) | +17.8% / 1.69 | +7.1% / 0.82 |
| ma_crossover (fast 50, slow 200) | +36.2% / 2.09 | +7.0% / 0.79 |
| SPY | +49.0% / 1.37 | +19.4% / 1.54 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (388 days): return / Sharpe | volatile (374 days): return / Sharpe |
|---|---|---|
| muzero | -7.3% / -0.86 | +19.5% / 1.22 |
| equal_weight | +1.8% / 0.18 | +22.9% / 1.94 |
| risk_parity (window 60) | -0.5% / -0.06 | +16.6% / 1.87 |
| inverse_volatility (window 60) | -0.4% / -0.05 | +17.6% / 1.92 |
| momentum (k 3, window 126) | +9.0% / 0.67 | +25.5% / 1.74 |
| trend_filter (window 200) | +0.9% / 0.10 | +15.1% / 1.67 |
| ma_crossover (fast 50, slow 200) | +0.1% / 0.01 | +18.4% / 1.69 |
| SPY | +11.2% / 0.96 | +32.3% / 1.74 |

## Stress periods

| Period | Dates | muzero | equal_weight | risk_parity (window 60) | inverse_volatility (window 60) | momentum (k 3, window 126) | trend_filter (window 200) | ma_crossover (fast 50, slow 200) | SPY |
|---|---|---|---|---|---|---|---|---|---|
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -10.8% | -7.1% | -5.3% | -5.7% | -1.7% | -4.4% | -6.6% | -11.5% |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| muzero | 0 | +17.1% | 0.47 | 0 |
| muzero | 1 | +16.4% | 0.46 | 667 |
| muzero | 2 | +15.7% | 0.44 | 1,329 |
| muzero | 4 | +14.3% | 0.41 | 2,644 |
| equal_weight | 0 | +42.6% | 1.14 | 0 |
| equal_weight | 1 | +41.7% | 1.12 | 732 |
| equal_weight | 2 | +40.8% | 1.10 | 1,458 |
| equal_weight | 4 | +39.1% | 1.06 | 2,890 |
| risk_parity (window 60) | 0 | +27.3% | 0.99 | 0 |
| risk_parity (window 60) | 1 | +25.6% | 0.94 | 1,647 |
| risk_parity (window 60) | 2 | +23.8% | 0.88 | 3,266 |
| risk_parity (window 60) | 4 | +20.4% | 0.77 | 6,420 |
| inverse_volatility (window 60) | 0 | +29.2% | 1.03 | 0 |
| inverse_volatility (window 60) | 1 | +27.7% | 0.98 | 1,349 |
| inverse_volatility (window 60) | 2 | +26.2% | 0.94 | 2,677 |
| inverse_volatility (window 60) | 4 | +23.3% | 0.85 | 5,276 |
| momentum (k 3, window 126) | 0 | +71.2% | 1.34 | 0 |
| momentum (k 3, window 126) | 1 | +62.6% | 1.22 | 6,498 |
| momentum (k 3, window 126) | 2 | +54.4% | 1.10 | 12,635 |
| momentum (k 3, window 126) | 4 | +39.3% | 0.86 | 23,905 |
| trend_filter (window 200) | 0 | +29.1% | 1.00 | 0 |
| trend_filter (window 200) | 1 | +25.3% | 0.89 | 3,348 |
| trend_filter (window 200) | 2 | +21.6% | 0.78 | 6,587 |
| trend_filter (window 200) | 4 | +14.5% | 0.55 | 12,748 |
| ma_crossover (fast 50, slow 200) | 0 | +30.7% | 0.96 | 0 |
| ma_crossover (fast 50, slow 200) | 1 | +29.7% | 0.93 | 905 |
| ma_crossover (fast 50, slow 200) | 2 | +28.6% | 0.91 | 1,801 |
| ma_crossover (fast 50, slow 200) | 4 | +26.5% | 0.85 | 3,564 |

## Sensitivity to settings

| Strategy | Setting | Values: Sharpe |
|---|---|---|
| risk_parity (window 60) | window | 30: 0.77, 45: 0.91, 60*: 0.94, 75: 0.95, 90: 0.97 |
| inverse_volatility (window 60) | window | 30: 0.92, 45: 0.97, 60*: 0.98, 75: 1.00, 90: 1.00 |
| momentum (k 3, window 126) | k | 2: 1.14, 3*: 1.22, 4: 1.04 |
| momentum (k 3, window 126) | window | 63: 0.60, 94: 0.87, 126*: 1.22, 158: 1.05, 189: 0.96 |
| trend_filter (window 200) | window | 100: 0.98, 150: 0.87, 200*: 0.89, 250: 0.71, 300: 0.76 |
| ma_crossover (fast 50, slow 200) | fast | 25: 1.04, 38: 1.03, 50*: 0.93, 62: 0.98, 75: 0.97 |
| ma_crossover (fast 50, slow 200) | slow | 100: 1.05, 150: 1.00, 200*: 0.93, 250: 1.10, 300: 1.14 |

\* the chosen value
