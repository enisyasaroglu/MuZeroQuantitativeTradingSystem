# Beat spy spy only 2012 2026

2012-01-03 to 2026-12-08 (3755 trading days) · assets SPY · fees 0.100%, slippage 0.020% · fills: next close · rebalances monthly · starting cash 100,000

Code `1810fda2bbcd41c3bd79a722a555b87a82237211+local-changes` · data SHA-256 `5f6f7bfd33ee3bea…` · created 2026-12-15T13:49:58+00:00 · 54 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 1.71% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Buy and hold SPY | +629.1% | +14.3% | +16.6% | 0.79 (+0.30 to +1.31) | 61% | 1.11 | -33.7% | -0.00 to +0.00 | +0.0% | 0.04 |
| A: trend filter | +295.5% | +9.7% | +14.5% | 0.59 (+0.11 to +1.09) | 32% | 0.81 | -33.6% | -0.42 to +0.05 | +0.2% | 1.72 |
| B: volatility-managed | +478.9% | +12.5% | +13.4% | 0.82 (+0.34 to +1.32) | 66% | 1.15 | -22.7% | -0.11 to +0.17 | +0.1% | 1.01 |
| C: trend with volatility target | +337.3% | +10.4% | +13.8% | 0.66 (+0.20 to +1.17) | 42% | 0.92 | -29.5% | -0.32 to +0.08 | +0.1% | 1.23 |
| E: multi-speed trend | +196.4% | +7.6% | +9.4% | 0.64 (+0.16 to +1.09) | 40% | 0.88 | -12.2% | -0.51 to +0.19 | +0.4% | 3.62 |
| SPY buy and hold | +633.1% | +14.3% | +16.6% | 0.79 (+0.30 to +1.31) | – | 1.11 | -33.7% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 189 strategy configurations tried in this database. The best of 189 strategies with no skill would show a Sharpe of about 0.71 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Buy and hold SPY | 15 | 87% | 20% | – | -18.2% | +32.3% |
| A: trend filter | 15 | 73% | 0% | 7% | -24.5% | +28.7% |
| B: volatility-managed | 15 | 80% | 13% | 13% | -13.4% | +27.5% |
| C: trend with volatility target | 15 | 73% | 20% | 20% | -11.9% | +28.5% |
| E: multi-speed trend | 15 | 80% | 13% | 13% | -7.0% | +21.2% |

## Walk-forward

Settings chosen each window by Sharpe over the previous 24 months. Switching settings is not charged a rebalancing cost.

| Strategy | Test period from | Walk-forward return / Sharpe | Fixed settings return / Sharpe | SPY return / Sharpe |
|---|---|---|---|---|
| A: trend filter | 2014-01-03 | +149.4% / 0.42 | +165.3% / 0.45 | +390.0% / 0.69 |
| B: volatility-managed | 2014-01-03 | +261.5% / 0.66 | +294.3% / 0.71 | +390.0% / 0.69 |
| C: trend with volatility target | 2014-01-03 | +180.8% / 0.54 | +204.6% / 0.54 | +390.0% / 0.69 |
| E: multi-speed trend | 2014-01-03 | +138.7% / 0.62 | +128.2% / 0.52 | +390.0% / 0.69 |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (519 days): return / Sharpe | uptrend (3236 days): return / Sharpe |
|---|---|---|
| Buy and hold SPY | +25.3% / 0.75 | +13.0% / 0.89 |
| A: trend filter | -2.8% / -0.21 | +12.4% / 0.85 |
| B: volatility-managed | +16.0% / 0.70 | +12.2% / 0.88 |
| C: trend with volatility target | +5.5% / 0.16 | +11.7% / 0.85 |
| E: multi-speed trend | +4.1% / 0.28 | +8.3% / 0.69 |
| SPY | +25.4% / 0.75 | +13.0% / 0.89 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (2053 days): return / Sharpe | volatile (1702 days): return / Sharpe |
|---|---|---|
| Buy and hold SPY | +8.9% / 0.62 | +21.7% / 0.95 |
| A: trend filter | +8.1% / 0.55 | +13.0% / 0.65 |
| B: volatility-managed | +8.8% / 0.63 | +17.4% / 1.01 |
| C: trend with volatility target | +7.4% / 0.54 | +15.0% / 0.79 |
| E: multi-speed trend | +6.4% / 0.50 | +9.3% / 0.82 |
| SPY | +8.9% / 0.62 | +21.8% / 0.95 |

## Stress periods

| Period | Dates | Buy and hold SPY | A: trend filter | B: volatility-managed | C: trend with volatility target | E: multi-speed trend | SPY |
|---|---|---|---|---|---|---|---|
| China devaluation | 2015-08-17 to 2015-08-25 | -10.6% | -10.6% | -10.6% | -10.6% | -4.8% | -10.6% |
| Volatility shock | 2018-01-26 to 2018-02-08 | -9.1% | -9.1% | -9.1% | -9.1% | -9.1% | -9.1% |
| Q4 2018 sell-off | 2018-10-01 to 2018-12-24 | -18.9% | -21.7% | -16.1% | -17.1% | -10.5% | -18.9% |
| COVID-19 crash | 2020-02-19 to 2020-03-23 | -33.3% | -33.3% | -22.4% | -29.2% | -11.8% | -33.4% |
| 2022 rate shock | 2022-01-03 to 2022-10-12 | -24.0% | -20.3% | -17.5% | -12.7% | -6.8% | -24.1% |
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -11.5% | +0.6% | -8.4% | -10.6% | +0.1% | -11.5% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Buy and hold SPY | +15.6% | -11.6% to +41.8% | -11.3% | -27.9% | 16% | 11% | 76% |
| A: trend filter | +10.8% | -12.9% to +31.6% | -10.1% | -27.2% | 21% | 10% | 79% |
| B: volatility-managed | +13.6% | -8.6% to +34.0% | -10.0% | -20.0% | 16% | 5% | 68% |
| C: trend with volatility target | +11.8% | -11.2% to +32.0% | -10.0% | -23.2% | 19% | 8% | 73% |
| E: multi-speed trend | +7.9% | -6.2% to +22.3% | -7.1% | -14.1% | 18% | 1% | 75% |
| SPY | +15.6% | -11.6% to +41.8% | -11.3% | -28.0% | 16% | 11% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Buy and hold SPY | +14.8% | -1.5% to +30.2% | -16.7% | -35.2% | 7% | 34% | 86% |
| A: trend filter | +10.2% | -3.7% to +22.7% | -15.6% | -35.2% | 12% | 31% | 86% |
| B: volatility-managed | +12.8% | -0.1% to +25.2% | -14.1% | -26.6% | 5% | 19% | 75% |
| C: trend with volatility target | +11.0% | -2.4% to +22.9% | -14.6% | -31.1% | 8% | 27% | 82% |
| E: multi-speed trend | +7.6% | -0.5% to +16.3% | -10.6% | -19.1% | 6% | 4% | 85% |
| SPY | +14.8% | -1.5% to +30.3% | -16.7% | -35.2% | 7% | 34% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Buy and hold SPY | +14.4% | +2.2% to +26.4% | -20.6% | -39.3% | 3% | 52% | 92% |
| A: trend filter | +9.9% | -1.3% to +19.7% | -19.6% | -40.0% | 7% | 49% | 92% |
| B: volatility-managed | +12.5% | +2.8% to +21.9% | -16.7% | -29.7% | 2% | 31% | 79% |
| C: trend with volatility target | +10.6% | +0.3% to +20.0% | -17.9% | -35.7% | 5% | 42% | 89% |
| E: multi-speed trend | +7.6% | +1.1% to +14.2% | -12.3% | -21.4% | 3% | 8% | 91% |
| SPY | +14.4% | +2.3% to +26.5% | -20.6% | -39.4% | 3% | 52% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Buy and hold SPY | 0 | +631.5% | 0.79 | 0 |
| Buy and hold SPY | 1 | +629.1% | 0.79 | 208 |
| Buy and hold SPY | 2 | +626.6% | 0.78 | 419 |
| Buy and hold SPY | 4 | +621.8% | 0.78 | 850 |
| A: trend filter | 0 | +308.0% | 0.61 | 0 |
| A: trend filter | 1 | +295.5% | 0.59 | 6,907 |
| A: trend filter | 2 | +283.4% | 0.58 | 13,568 |
| A: trend filter | 4 | +260.2% | 0.55 | 26,183 |
| B: volatility-managed | 0 | +490.2% | 0.83 | 0 |
| B: volatility-managed | 1 | +478.9% | 0.82 | 4,994 |
| B: volatility-managed | 2 | +467.9% | 0.81 | 9,859 |
| B: volatility-managed | 4 | +446.6% | 0.79 | 19,207 |
| C: trend with volatility target | 0 | +349.1% | 0.67 | 0 |
| C: trend with volatility target | 1 | +337.3% | 0.66 | 5,049 |
| C: trend with volatility target | 2 | +325.8% | 0.65 | 9,934 |
| C: trend with volatility target | 4 | +303.7% | 0.62 | 19,238 |
| E: multi-speed trend | 0 | +216.7% | 0.69 | 0 |
| E: multi-speed trend | 1 | +196.4% | 0.64 | 11,416 |
| E: multi-speed trend | 2 | +177.5% | 0.60 | 21,955 |
| E: multi-speed trend | 4 | +143.3% | 0.50 | 40,657 |

## Sensitivity to settings

| Strategy | Setting | Values: Sharpe |
|---|---|---|
| A: trend filter | window | 100: 0.68, 150: 0.61, 200*: 0.59, 250: 0.70, 300: 0.70 |
| B: volatility-managed | vol_days | 10: 0.81, 16: 0.82, 21*: 0.82, 26: 0.80, 32: 0.79 |
| B: volatility-managed | target_vol | 0.075: 0.74, 0.1125: 0.78, 0.15*: 0.82, 0.1875: 0.80, 0.225: 0.78 |
| C: trend with volatility target | window | 126: 0.66, 189: 0.68, 252*: 0.66 |
| C: trend with volatility target | vol_days | 32: 0.73, 47: 0.68, 63*: 0.66, 79: 0.63, 94: 0.62 |
| C: trend with volatility target | target_vol | 0.075: 0.62, 0.1125: 0.65, 0.15*: 0.66, 0.1875: 0.63, 0.225: 0.65 |
| C: trend with volatility target | max_weight | 0.5: 0.66, 0.75: 0.64, 1*: 0.66 |
| E: multi-speed trend | vol_days | 32: 0.68, 47: 0.65, 63*: 0.64, 79: 0.63, 94: 0.63 |
| E: multi-speed trend | target_vol | 0.075: 0.54, 0.1125: 0.58, 0.15*: 0.64, 0.1875: 0.67, 0.225: 0.69 |
| E: multi-speed trend | max_weight | 0.5: 0.71, 0.75: 0.68, 1*: 0.64 |

\* the chosen value
