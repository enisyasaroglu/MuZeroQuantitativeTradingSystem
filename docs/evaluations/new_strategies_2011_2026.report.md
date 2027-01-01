# New strategies 2011 2026

2011-12-01 to 2026-11-25 (3768 trading days) · assets EEM, EFA, GLD, IEF, SPY, TLT · fees 0.100%, slippage 0.020% · fills: next close · rebalances monthly · starting cash 100,000

Code `e669f195d4137820ae5e131afc87eac64fd8b3ef+local-changes` · data SHA-256 `33963134f41a041b…` · created 2026-11-29T14:29:54+00:00 · 87 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 1.69% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| equal_weight | +139.0% | +6.0% | +9.5% | 0.48 (-0.02 to +0.99) | 30% | 0.67 | -24.1% | -0.69 to +0.04 | +0.0% | 0.34 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | +135.4% | +5.9% | +7.4% | 0.58 (+0.07 to +1.08) | 45% | 0.81 | -20.8% | -0.66 to +0.22 | +0.3% | 2.44 |
| vol_managed (vol_days 21, target_vol 0.1) | +118.8% | +5.4% | +8.8% | 0.45 (-0.04 to +0.95) | 26% | 0.62 | -20.0% | -0.73 to +0.01 | +0.1% | 0.98 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | +122.5% | +5.5% | +7.4% | 0.53 (+0.05 to +1.00) | 38% | 0.73 | -13.9% | -0.69 to +0.12 | +0.3% | 2.22 |
| momentum (k 3, window 126) | +178.5% | +7.1% | +11.3% | 0.51 (+0.06 to +0.96) | 35% | 0.70 | -27.7% | -0.72 to +0.12 | +0.5% | 4.27 |
| risk_parity (window 60) | +127.2% | +5.6% | +8.0% | 0.52 (+0.01 to +1.04) | 35% | 0.73 | -22.7% | -0.75 to +0.18 | +0.2% | 1.72 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | +66.0% | +3.4% | +5.3% | 0.35 (-0.12 to +0.82) | 15% | 0.47 | -11.1% | -0.90 to -0.01 | +0.2% | 1.83 |
| min_variance (window 126, max_weight 0.4) | +125.1% | +5.6% | +7.0% | 0.57 (+0.05 to +1.08) | 44% | 0.81 | -21.1% | -0.69 to +0.22 | +0.2% | 1.50 |
| SPY buy and hold | +644.7% | +14.4% | +16.6% | 0.79 (+0.33 to +1.29) | – | 1.11 | -33.7% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 65 strategy configurations tried in this database. The best of 65 strategies with no skill would show a Sharpe of about 0.61 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| equal_weight | 15 | 80% | 7% | – | -13.5% | +21.1% |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | 15 | 80% | 7% | 53% | -13.6% | +21.4% |
| vol_managed (vol_days 21, target_vol 0.1) | 15 | 67% | 7% | 13% | -11.5% | +19.9% |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | 15 | 80% | 13% | 47% | -7.4% | +17.8% |
| momentum (k 3, window 126) | 15 | 73% | 27% | 67% | -8.0% | +24.1% |
| risk_parity (window 60) | 15 | 73% | 13% | 47% | -13.5% | +18.6% |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | 15 | 80% | 7% | 40% | -3.0% | +12.6% |
| min_variance (window 126, max_weight 0.4) | 15 | 73% | 0% | 60% | -13.4% | +19.0% |

## Walk-forward

Settings chosen each window by Sharpe over the previous 24 months. Switching settings is not charged a rebalancing cost.

| Strategy | Test period from | Walk-forward return / Sharpe | Fixed settings return / Sharpe | SPY return / Sharpe |
|---|---|---|---|---|
| black_litterman (window 126, ic 0.05, max_weight 0.4) | 2013-12-02 | +95.2% / 0.45 | +105.3% / 0.51 | +392.6% / 0.69 |
| vol_managed (vol_days 21, target_vol 0.1) | 2013-12-02 | +103.8% / 0.45 | +103.8% / 0.44 | +392.6% / 0.69 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | 2013-12-02 | +76.9% / 0.36 | +97.9% / 0.48 | +392.6% / 0.69 |
| momentum (k 3, window 126) | 2013-12-02 | +87.2% / 0.31 | +142.1% / 0.48 | +392.6% / 0.69 |
| risk_parity (window 60) | 2013-12-02 | +95.1% / 0.45 | +95.6% / 0.46 | +392.6% / 0.69 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | 2013-12-02 | +65.0% / 0.36 | +58.0% / 0.32 | +392.6% / 0.69 |
| min_variance (window 126, max_weight 0.4) | 2013-12-02 | +104.1% / 0.49 | +98.6% / 0.50 | +392.6% / 0.69 |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (527 days): return / Sharpe | uptrend (3241 days): return / Sharpe |
|---|---|---|
| equal_weight | +13.3% / 0.76 | +5.1% / 0.42 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | +8.1% / 0.55 | +5.7% / 0.61 |
| vol_managed (vol_days 21, target_vol 0.1) | +9.6% / 0.59 | +5.0% / 0.42 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | +6.3% / 0.48 | +5.5% / 0.54 |
| momentum (k 3, window 126) | +6.2% / 0.32 | +7.7% / 0.55 |
| risk_parity (window 60) | +10.0% / 0.70 | +5.1% / 0.48 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | +3.1% / 0.18 | +3.6% / 0.39 |
| min_variance (window 126, max_weight 0.4) | +7.4% / 0.51 | +5.4% / 0.61 |
| SPY | +26.2% / 0.78 | +13.0% / 0.89 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (2053 days): return / Sharpe | volatile (1715 days): return / Sharpe |
|---|---|---|
| equal_weight | +0.6% / -0.14 | +13.1% / 1.04 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | +2.8% / 0.17 | +9.8% / 0.98 |
| vol_managed (vol_days 21, target_vol 0.1) | +0.5% / -0.15 | +11.7% / 1.02 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | +2.6% / 0.13 | +9.2% / 0.94 |
| momentum (k 3, window 126) | +4.3% / 0.25 | +11.3% / 0.78 |
| risk_parity (window 60) | +1.9% / 0.02 | +10.5% / 1.02 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | +1.5% / -0.05 | +6.0% / 0.74 |
| min_variance (window 126, max_weight 0.4) | +2.3% / 0.10 | +9.7% / 1.02 |
| SPY | +8.9% / 0.62 | +21.9% / 0.96 |

## Stress periods

| Period | Dates | equal_weight | black_litterman (window 126, ic 0.05, max_weight 0.4) | vol_managed (vol_days 21, target_vol 0.1) | blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | momentum (k 3, window 126) | risk_parity (window 60) | vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | min_variance (window 126, max_weight 0.4) | SPY |
|---|---|---|---|---|---|---|---|---|---|---|
| China devaluation | 2015-08-17 to 2015-08-25 | -4.4% | -4.8% | -4.4% | -3.9% | -6.4% | -3.1% | -2.2% | -3.4% | -10.6% |
| Volatility shock | 2018-01-26 to 2018-02-08 | -6.1% | -5.8% | -6.1% | -7.0% | -9.5% | -5.0% | -6.4% | -5.0% | -9.1% |
| Q4 2018 sell-off | 2018-10-01 to 2018-12-24 | -5.2% | -3.3% | -5.3% | -3.9% | -7.3% | -1.1% | -3.4% | -1.8% | -18.9% |
| COVID-19 crash | 2020-02-19 to 2020-03-23 | -13.9% | -10.0% | -13.9% | -10.2% | -15.0% | -7.7% | -8.0% | -10.1% | -33.4% |
| 2022 rate shock | 2022-01-03 to 2022-10-12 | -22.7% | -18.6% | -18.4% | -11.3% | -10.0% | -21.2% | -2.9% | -19.2% | -24.1% |
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -7.1% | -4.2% | -7.1% | -3.7% | -1.2% | -5.2% | -4.8% | -5.0% | -11.5% |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| equal_weight | 0 | +140.6% | 0.49 | 0 |
| equal_weight | 1 | +139.0% | 0.48 | 927 |
| equal_weight | 2 | +137.3% | 0.48 | 1,845 |
| equal_weight | 4 | +133.9% | 0.47 | 3,651 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | 0 | +146.1% | 0.62 | 0 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | 1 | +135.4% | 0.58 | 6,685 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | 2 | +125.0% | 0.54 | 13,029 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | 4 | +105.8% | 0.46 | 24,761 |
| vol_managed (vol_days 21, target_vol 0.1) | 0 | +122.7% | 0.46 | 0 |
| vol_managed (vol_days 21, target_vol 0.1) | 1 | +118.8% | 0.45 | 2,561 |
| vol_managed (vol_days 21, target_vol 0.1) | 2 | +115.0% | 0.43 | 5,064 |
| vol_managed (vol_days 21, target_vol 0.1) | 4 | +107.6% | 0.41 | 9,904 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | 0 | +132.0% | 0.57 | 0 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | 1 | +122.5% | 0.53 | 5,847 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | 2 | +113.5% | 0.49 | 11,417 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | 4 | +96.5% | 0.42 | 21,773 |
| momentum (k 3, window 126) | 0 | +202.0% | 0.56 | 0 |
| momentum (k 3, window 126) | 1 | +178.5% | 0.51 | 12,143 |
| momentum (k 3, window 126) | 2 | +156.7% | 0.47 | 23,191 |
| momentum (k 3, window 126) | 4 | +118.3% | 0.37 | 42,359 |
| risk_parity (window 60) | 0 | +134.8% | 0.54 | 0 |
| risk_parity (window 60) | 1 | +127.2% | 0.52 | 4,860 |
| risk_parity (window 60) | 2 | +119.9% | 0.49 | 9,533 |
| risk_parity (window 60) | 4 | +105.9% | 0.43 | 18,344 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | 0 | +71.6% | 0.39 | 0 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | 1 | +66.0% | 0.35 | 4,056 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | 2 | +60.6% | 0.31 | 7,960 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | 4 | +50.3% | 0.22 | 15,335 |
| min_variance (window 126, max_weight 0.4) | 0 | +131.2% | 0.60 | 0 |
| min_variance (window 126, max_weight 0.4) | 1 | +125.1% | 0.57 | 4,122 |
| min_variance (window 126, max_weight 0.4) | 2 | +119.1% | 0.55 | 8,113 |
| min_variance (window 126, max_weight 0.4) | 4 | +107.7% | 0.50 | 15,717 |

## Sensitivity to settings

| Strategy | Setting | Values: Sharpe |
|---|---|---|
| black_litterman (window 126, ic 0.05, max_weight 0.4) | window | 63: 0.49, 94: 0.55, 126*: 0.58, 158: 0.63, 189: 0.70 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | ic | 0.025: 0.59, 0.0375: 0.59, 0.05*: 0.58, 0.0625: 0.57, 0.075: 0.56 |
| black_litterman (window 126, ic 0.05, max_weight 0.4) | max_weight | 0.2: 0.53, 0.3: 0.56, 0.4*: 0.58, 0.5: 0.54, 0.6: 0.48 |
| vol_managed (vol_days 21, target_vol 0.1) | vol_days | 10: 0.44, 16: 0.44, 21*: 0.45, 26: 0.43, 32: 0.43 |
| vol_managed (vol_days 21, target_vol 0.1) | target_vol | 0.05: 0.46, 0.075: 0.46, 0.1*: 0.45, 0.125: 0.45, 0.15: 0.45 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | risk_parity | 0: 0.48, 1*: 0.53 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | momentum | 0: 0.49, 1*: 0.53 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | vol_trend | 0: 0.56, 1*: 0.53 |
| blend (risk_parity 1, momentum 1, vol_trend 1, min_variance 0) | min_variance | 0*: 0.53 |
| momentum (k 3, window 126) | k | 2: 0.29, 3*: 0.51, 4: 0.38 |
| momentum (k 3, window 126) | window | 63: 0.35, 94: 0.39, 126*: 0.51, 158: 0.44, 189: 0.45 |
| risk_parity (window 60) | window | 30: 0.42, 45: 0.39, 60*: 0.52, 75: 0.48, 90: 0.50 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | window | 126: 0.29, 189: 0.43, 252*: 0.35 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | vol_days | 32: 0.36, 47: 0.36, 63*: 0.35, 79: 0.32, 94: 0.34 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | target_vol | 0.05: 0.34, 0.075: 0.34, 0.1*: 0.35, 0.125: 0.37, 0.15: 0.40 |
| vol_trend (window 252, vol_days 63, target_vol 0.1, max_weight 0.4) | max_weight | 0.2: 0.36, 0.3: 0.36, 0.4*: 0.35, 0.5: 0.34, 0.6: 0.34 |
| min_variance (window 126, max_weight 0.4) | window | 63: 0.56, 94: 0.57, 126*: 0.57, 158: 0.60, 189: 0.64 |
| min_variance (window 126, max_weight 0.4) | max_weight | 0.2: 0.55, 0.3: 0.56, 0.4*: 0.57, 0.5: 0.54, 0.6: 0.50 |

\* the chosen value
