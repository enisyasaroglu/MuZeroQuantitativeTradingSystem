# New strategies 2023 2026

2023-11-01 to 2026-11-25 (770 trading days) · assets EEM, EFA, GLD, IEF, SPY, TLT · fees 0.100%, slippage 0.020% · fills: next close · rebalances monthly · starting cash 100,000

Code `e669f195d4137820ae5e131afc87eac64fd8b3ef+local-changes` · data SHA-256 `4452bce9c316e893…` · created 2026-11-29T14:12:25+00:00 · 87 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 4.33% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| equal_weight | +47.6% | +13.6% | +11.0% | 0.82 (-0.15 to +1.83) | 17% | 1.18 | -11.6% | -1.02 to +0.60 | +0.1% | 0.53 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | +51.5% | +14.6% | +8.6% | 1.12 (+0.20 to +2.02) | 34% | 1.63 | -8.1% | -0.92 to +1.05 | +0.3% | 2.14 |
| vol_managed (vol_days 21, target_vol 0.1) | +45.0% | +12.9% | +10.0% | 0.83 (-0.14 to +1.84) | 18% | 1.21 | -10.9% | -1.04 to +0.65 | +0.2% | 1.41 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | +43.2% | +12.5% | +9.4% | 0.84 (-0.10 to +1.80) | 18% | 1.19 | -8.5% | -1.06 to +0.66 | +0.2% | 2.01 |
| momentum (k 3, window 126) | +65.4% | +17.9% | +14.0% | 0.94 (+0.04 to +1.86) | 24% | 1.32 | -12.8% | -1.04 to +0.85 | +0.4% | 3.26 |
| risk_parity (window 60) | +37.3% | +10.9% | +8.6% | 0.75 (-0.24 to +1.74) | 14% | 1.08 | -8.6% | -1.23 to +0.59 | +0.2% | 1.49 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | +28.3% | +8.5% | +7.0% | 0.58 (-0.38 to +1.58) | 9% | 0.81 | -6.7% | -1.27 to +0.34 | +0.2% | 2.03 |
| min_variance (window 126, max_weight 0.4) | +39.7% | +11.6% | +7.7% | 0.90 (-0.05 to +1.88) | 21% | 1.31 | -5.7% | -1.10 to +0.77 | +0.2% | 1.59 |
| SPY buy and hold | +75.8% | +20.3% | +15.8% | 0.97 (+0.07 to +2.05) | – | 1.43 | -18.8% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 65 strategy configurations tried in this database. The best of 65 strategies with no skill would show a Sharpe of about 1.36 by luck.

## Rolling 6-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| equal_weight | 6 | 83% | 33% | – | -2.4% | +15.0% |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | 6 | 83% | 17% | 67% | -1.0% | +12.2% |
| vol_managed (vol_days 21, target_vol 0.1) | 6 | 83% | 33% | 33% | -2.0% | +13.8% |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | 6 | 83% | 33% | 17% | -1.3% | +13.2% |
| momentum (k 3, window 126) | 6 | 83% | 33% | 83% | -1.2% | +18.3% |
| risk_parity (window 60) | 6 | 83% | 17% | 33% | -2.2% | +11.7% |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | 6 | 83% | 17% | 17% | -0.7% | +9.7% |
| min_variance (window 126, max_weight 0.4) | 6 | 83% | 17% | 17% | -0.5% | +10.5% |

## Walk-forward

Settings chosen each window by Sharpe over the previous 12 months. Switching settings is not charged a rebalancing cost.

| Strategy | Test period from | Walk-forward return / Sharpe | Fixed settings return / Sharpe | SPY return / Sharpe |
|---|---|---|---|---|
| black_litterman (window 126, ic 0.05, max_weight 0.4) | 2024-11-01 | +23.8% / 0.75 | +23.7% / 0.82 | +36.0% / 0.78 |
| vol_managed (vol_days 21, target_vol 0.1) | 2024-11-01 | +23.7% / 0.84 | +25.0% / 0.78 | +36.0% / 0.78 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | 2024-11-01 | +27.5% / 0.79 | +23.8% / 0.74 | +36.0% / 0.78 |
| momentum (k 3, window 126) | 2024-11-01 | +42.4% / 0.89 | +36.7% / 0.85 | +36.0% / 0.78 |
| risk_parity (window 60) | 2024-11-01 | +18.1% / 0.57 | +18.6% / 0.59 | +36.0% / 0.78 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | 2024-11-01 | +15.1% / 0.45 | +16.3% / 0.54 | +36.0% / 0.78 |
| min_variance (window 126, max_weight 0.4) | 2024-11-01 | +19.7% / 0.59 | +17.2% / 0.56 | +36.0% / 0.78 |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (59 days): return / Sharpe | uptrend (711 days): return / Sharpe |
|---|---|---|
| equal_weight | +40.4% / 1.94 | +11.1% / 0.67 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | +33.7% / 2.27 | +12.3% / 0.98 |
| vol_managed (vol_days 21, target_vol 0.1) | +31.6% / 1.57 | +11.1% / 0.74 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | +34.8% / 2.37 | +10.3% / 0.66 |
| momentum (k 3, window 126) | +52.5% / 2.82 | +14.5% / 0.75 |
| risk_parity (window 60) | +28.3% / 1.84 | +9.3% / 0.61 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | +24.3% / 1.65 | +7.1% / 0.42 |
| min_variance (window 126, max_weight 0.4) | +24.4% / 1.67 | +10.1% / 0.80 |
| SPY | +46.9% / 1.16 | +17.5% / 1.03 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (388 days): return / Sharpe | volatile (382 days): return / Sharpe |
|---|---|---|
| equal_weight | +4.9% / 0.06 | +21.9% / 1.45 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | +9.7% / 0.66 | +18.3% / 1.55 |
| vol_managed (vol_days 21, target_vol 0.1) | +5.4% / 0.12 | +20.0% / 1.45 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | +5.9% / 0.18 | +18.6% / 1.43 |
| momentum (k 3, window 126) | +11.9% / 0.57 | +23.1% / 1.28 |
| risk_parity (window 60) | +3.1% / -0.16 | +18.5% / 1.55 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | +2.7% / -0.28 | +14.2% / 1.25 |
| min_variance (window 126, max_weight 0.4) | +6.4% / 0.28 | +16.2% / 1.44 |
| SPY | +11.2% / 0.58 | +28.4% / 1.26 |

## Stress periods

| Period | Dates | equal_weight | black_litterman (window 126, ic 0.05, max_weight 0.4) | vol_managed (vol_days 21, target_vol 0.1) | blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | momentum (k 3, window 126) | risk_parity (window 60) | vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | min_variance (window 126, max_weight 0.4) | SPY |
|---|---|---|---|---|---|---|---|---|---|---|
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -7.1% | -4.2% | -7.1% | -3.7% | -1.2% | -5.2% | -4.8% | -5.0% | -11.5% |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| equal_weight | 0 | +47.9% | 0.83 | 0 |
| equal_weight | 1 | +47.6% | 0.82 | 257 |
| equal_weight | 2 | +47.2% | 0.81 | 513 |
| equal_weight | 4 | +46.5% | 0.80 | 1,021 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | 0 | +52.8% | 1.15 | 0 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | 1 | +51.5% | 1.12 | 1,051 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | 2 | +50.2% | 1.09 | 2,090 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | 4 | +47.7% | 1.03 | 4,134 |
| vol_managed (vol_days 21, target_vol 0.1) | 0 | +45.8% | 0.85 | 0 |
| vol_managed (vol_days 21, target_vol 0.1) | 1 | +45.0% | 0.83 | 679 |
| vol_managed (vol_days 21, target_vol 0.1) | 2 | +44.2% | 0.82 | 1,352 |
| vol_managed (vol_days 21, target_vol 0.1) | 4 | +42.7% | 0.78 | 2,682 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | 0 | +44.3% | 0.87 | 0 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | 1 | +43.2% | 0.84 | 944 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | 2 | +42.1% | 0.81 | 1,878 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | 4 | +39.9% | 0.76 | 3,719 |
| momentum (k 3, window 126) | 0 | +67.5% | 0.97 | 0 |
| momentum (k 3, window 126) | 1 | +65.4% | 0.94 | 1,665 |
| momentum (k 3, window 126) | 2 | +63.3% | 0.91 | 3,307 |
| momentum (k 3, window 126) | 4 | +59.1% | 0.85 | 6,519 |
| risk_parity (window 60) | 0 | +38.1% | 0.77 | 0 |
| risk_parity (window 60) | 1 | +37.3% | 0.75 | 690 |
| risk_parity (window 60) | 2 | +36.5% | 0.73 | 1,374 |
| risk_parity (window 60) | 4 | +35.0% | 0.68 | 2,728 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | 0 | +29.2% | 0.61 | 0 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | 1 | +28.3% | 0.58 | 885 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | 2 | +27.3% | 0.54 | 1,761 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | 4 | +25.3% | 0.47 | 3,486 |
| min_variance (window 126, max_weight 0.4) | 0 | +40.6% | 0.92 | 0 |
| min_variance (window 126, max_weight 0.4) | 1 | +39.7% | 0.90 | 741 |
| min_variance (window 126, max_weight 0.4) | 2 | +38.8% | 0.87 | 1,475 |
| min_variance (window 126, max_weight 0.4) | 4 | +37.1% | 0.82 | 2,924 |

## Sensitivity to settings

| Strategy | Setting | Values: Sharpe |
|---|---|---|
| black_litterman (window 126, ic 0.05, max_weight 0.4) | window | 63: 0.81, 94: 0.91, 126*: 1.12, 158: 1.16, 189: 1.13 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | ic | 0.025: 1.03, 0.0375: 1.08, 0.05*: 1.12, 0.0625: 1.16, 0.075: 1.17 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | max_weight | 0.2: 0.80, 0.3: 1.08, 0.4*: 1.12, 0.5: 1.10, 0.6: 1.04 |
| vol_managed (vol_days 21, target_vol 0.1) | vol_days | 10: 0.78, 16: 0.78, 21*: 0.83, 26: 0.82, 32: 0.81 |
| vol_managed (vol_days 21, target_vol 0.1) | target_vol | 0.05: 0.86, 0.075: 0.86, 0.1*: 0.83, 0.125: 0.80, 0.15: 0.79 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | risk_parity | 0: 0.84, 1*: 0.84 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | momentum | 0: 0.68, 1*: 0.84 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | vol_trend | 0: 0.91, 1*: 0.84 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | min_variance | 0*: 0.84 |
| momentum (k 3, window 126) | k | 2: 0.96, 3*: 0.94, 4: 0.83 |
| momentum (k 3, window 126) | window | 63: 0.63, 94: 0.77, 126*: 0.94, 158: 0.88, 189: 0.86 |
| risk_parity (window 60) | window | 30: 0.73, 45: 0.75, 60*: 0.75, 75: 0.77, 90: 0.80 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | window | 126: 0.55, 189: 0.79, 252*: 0.58 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | vol_days | 32: 0.56, 47: 0.57, 63*: 0.58, 79: 0.58, 94: 0.61 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | target_vol | 0.05: 0.57, 0.075: 0.57, 0.1*: 0.58, 0.125: 0.60, 0.15: 0.63 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | max_weight | 0.2: 0.64, 0.3: 0.59, 0.4*: 0.58, 0.5: 0.58, 0.6: 0.58 |
| min_variance (window 126, max_weight 0.4) | window | 63: 0.76, 94: 0.78, 126*: 0.90, 158: 0.95, 189: 1.01 |
| min_variance (window 126, max_weight 0.4) | max_weight | 0.2: 0.94, 0.3: 0.92, 0.4*: 0.90, 0.5: 0.87, 0.6: 0.86 |

\* the chosen value
