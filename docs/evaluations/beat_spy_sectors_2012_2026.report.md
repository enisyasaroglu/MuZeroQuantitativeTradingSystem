# Beat spy sectors 2012 2026

2012-01-03 to 2026-12-08 (3755 trading days) · assets XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY · fees 0.100%, slippage 0.020% · fills: next close · rebalances monthly · starting cash 100,000

Code `1810fda2bbcd41c3bd79a722a555b87a82237211+local-changes` · data SHA-256 `230e0fadc79f3a85…` · created 2026-12-15T11:40:13+00:00 · 14 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 1.71% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| D: sector momentum | +259.8% | +9.0% | +16.0% | 0.51 (+0.08 to +0.98) | 24% | 0.71 | -31.4% | -0.56 to -0.00 | +0.9% | 7.29 |
| Equal weight of the 9 sectors (context) | +524.4% | +13.1% | +15.6% | 0.76 (+0.25 to +1.30) | 59% | 1.06 | -36.6% | -0.18 to +0.13 | +0.0% | 0.35 |
| SPY buy and hold | +633.1% | +14.3% | +16.6% | 0.79 (+0.30 to +1.31) | – | 1.11 | -33.7% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 159 strategy configurations tried in this database. The best of 159 strategies with no skill would show a Sharpe of about 0.70 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| D: sector momentum | 15 | 80% | 27% | – | -5.1% | +31.5% |
| Equal weight of the 9 sectors (context) | 15 | 80% | 27% | 67% | -6.8% | +29.6% |

## Walk-forward

Settings chosen each window by Sharpe over the previous 24 months. Switching settings is not charged a rebalancing cost.

| Strategy | Test period from | Walk-forward return / Sharpe | Fixed settings return / Sharpe | SPY return / Sharpe |
|---|---|---|---|---|
| D: sector momentum | 2014-01-03 | +177.9% / 0.43 | +156.5% / 0.41 | +390.0% / 0.69 |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (519 days): return / Sharpe | uptrend (3236 days): return / Sharpe |
|---|---|---|
| D: sector momentum | +17.6% / 0.59 | +8.6% / 0.51 |
| Equal weight of the 9 sectors (context) | +24.5% / 0.75 | +11.8% / 0.86 |
| SPY | +25.4% / 0.75 | +13.0% / 0.89 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (2053 days): return / Sharpe | volatile (1702 days): return / Sharpe |
|---|---|---|
| D: sector momentum | +1.7% / -0.00 | +19.7% / 0.95 |
| Equal weight of the 9 sectors (context) | +6.1% / 0.41 | +22.4% / 1.04 |
| SPY | +8.9% / 0.62 | +21.8% / 0.95 |

## Stress periods

| Period | Dates | D: sector momentum | Equal weight of the 9 sectors (context) | SPY |
|---|---|---|---|---|
| China devaluation | 2015-08-17 to 2015-08-25 | -10.2% | -10.4% | -10.6% |
| Volatility shock | 2018-01-26 to 2018-02-08 | -10.9% | -9.1% | -9.1% |
| Q4 2018 sell-off | 2018-10-01 to 2018-12-24 | -14.2% | -17.5% | -18.9% |
| COVID-19 crash | 2020-02-19 to 2020-03-23 | -31.2% | -36.4% | -33.4% |
| 2022 rate shock | 2022-01-03 to 2022-10-12 | -6.0% | -14.1% | -24.1% |
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -9.5% | -11.4% | -11.5% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| D: sector momentum | +9.9% | -13.1% to +33.2% | -11.5% | -26.8% | 25% | 12% | 71% |
| Equal weight of the 9 sectors (context) | +14.3% | -11.7% to +38.2% | -10.3% | -29.8% | 16% | 10% | 60% |
| SPY | +15.6% | -11.6% to +41.8% | -11.3% | -28.0% | 16% | 11% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| D: sector momentum | +9.1% | -4.3% to +22.7% | -17.5% | -33.8% | 13% | 37% | 83% |
| Equal weight of the 9 sectors (context) | +13.6% | -2.7% to +28.2% | -15.5% | -36.5% | 7% | 30% | 68% |
| SPY | +14.8% | -1.5% to +30.3% | -16.7% | -35.2% | 7% | 34% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| D: sector momentum | +9.0% | -1.5% to +19.5% | -21.3% | -38.8% | 8% | 56% | 90% |
| Equal weight of the 9 sectors (context) | +13.2% | +1.4% to +24.5% | -19.2% | -40.7% | 3% | 47% | 72% |
| SPY | +14.4% | +2.3% to +26.5% | -20.6% | -39.4% | 3% | 52% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| D: sector momentum | 0 | +310.1% | 0.57 | 0 |
| D: sector momentum | 1 | +259.8% | 0.51 | 28,819 |
| D: sector momentum | 2 | +215.7% | 0.46 | 53,262 |
| D: sector momentum | 4 | +143.1% | 0.35 | 91,306 |
| Equal weight of the 9 sectors (context) | 0 | +529.4% | 0.76 | 0 |
| Equal weight of the 9 sectors (context) | 1 | +524.4% | 0.76 | 1,775 |
| Equal weight of the 9 sectors (context) | 2 | +519.4% | 0.75 | 3,527 |
| Equal weight of the 9 sectors (context) | 4 | +509.5% | 0.75 | 6,963 |

## Sensitivity to settings

| Strategy | Setting | Values: Sharpe |
|---|---|---|
| D: sector momentum | k | 2: 0.51, 3*: 0.51, 4: 0.51 |
| D: sector momentum | window | 63: 0.38, 94: 0.53, 126*: 0.51, 158: 0.61, 189: 0.67 |

\* the chosen value
