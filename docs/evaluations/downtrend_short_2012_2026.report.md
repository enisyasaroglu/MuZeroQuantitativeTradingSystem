# Downtrend short 2012 2026

2012-01-03 to 2026-12-08 (3755 trading days) · assets SPY, SH · fees 0.100%, slippage 0.020% · fills: next close · rebalances daily · starting cash 100,000

Code `1810fda2bbcd41c3bd79a722a555b87a82237211+local-changes` · data SHA-256 `3b77932528762bc2…` · created 2026-12-19T13:17:54+00:00 · 6 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 1.71% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Downtrend Short | -32.7% | -2.6% | +7.5% | -0.54 (-1.05 to +0.01) | 0% | -0.70 | -37.6% | -2.24 to -0.45 | +0.2% | 1.64 |
| Market Hedge | +55.6% | +3.0% | +16.7% | 0.16 (-0.31 to +0.62) | 2% | 0.22 | -33.9% | -1.27 to +0.00 | +1.1% | 9.02 |
| SPY buy and hold | +630.7% | +14.3% | +16.6% | 0.79 (+0.30 to +1.31) | – | 1.11 | -33.7% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 152 strategy configurations tried in this database. The best of 152 strategies with no skill would show a Sharpe of about 0.69 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Downtrend Short | 15 | 60% | 13% | – | -20.3% | +7.0% |
| Market Hedge | 15 | 67% | 0% | 73% | -22.9% | +28.7% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (520 days): return / Sharpe | uptrend (3235 days): return / Sharpe |
|---|---|---|
| Downtrend Short | -24.9% / -1.33 | +1.3% / -0.56 |
| Market Hedge | -40.8% / -1.35 | +11.6% / 0.78 |
| SPY | +24.5% / 0.72 | +13.2% / 0.90 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (2052 days): return / Sharpe | volatile (1703 days): return / Sharpe |
|---|---|---|
| Downtrend Short | +0.8% / -0.37 | -6.2% / -0.72 |
| Market Hedge | +6.8% / 0.43 | +1.5% / -0.01 |
| SPY | +8.9% / 0.62 | +21.8% / 0.95 |

## Stress periods

| Period | Dates | Downtrend Short | Market Hedge | SPY |
|---|---|---|---|---|
| China devaluation | 2015-08-17 to 2015-08-25 | +0.0% | -0.9% | -10.6% |
| Volatility shock | 2018-01-26 to 2018-02-08 | +0.1% | -9.1% | -9.1% |
| Q4 2018 sell-off | 2018-10-01 to 2018-12-24 | +12.8% | -9.9% | -18.9% |
| COVID-19 crash | 2020-02-19 to 2020-03-23 | +0.1% | +13.7% | -33.4% |
| 2022 rate shock | 2022-01-03 to 2022-10-12 | +18.5% | -5.7% | -24.3% |
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | +0.1% | +12.4% | -11.5% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Downtrend Short | -1.6% | -15.5% to +9.4% | -7.1% | -18.8% | 58% | 4% | 82% |
| Market Hedge | +3.6% | -21.0% to +29.8% | -14.5% | -29.3% | 41% | 26% | 76% |
| SPY | +15.6% | -11.7% to +41.8% | -11.3% | -28.0% | 16% | 11% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Downtrend Short | -2.2% | -10.0% to +4.4% | -15.1% | -30.7% | 71% | 29% | 92% |
| Market Hedge | +3.1% | -11.0% to +18.1% | -23.8% | -42.9% | 37% | 68% | 83% |
| SPY | +14.8% | -1.5% to +30.3% | -16.7% | -35.2% | 7% | 34% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Downtrend Short | -2.5% | -8.3% to +2.6% | -20.8% | -38.8% | 77% | 54% | 96% |
| Market Hedge | +3.0% | -8.3% to +14.7% | -29.0% | -49.4% | 34% | 86% | 89% |
| SPY | +14.4% | +2.3% to +26.5% | -20.7% | -39.4% | 3% | 52% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Downtrend Short | 0 | -30.6% | -0.51 | 0 |
| Downtrend Short | 1 | -32.7% | -0.54 | 2,341 |
| Downtrend Short | 2 | -34.7% | -0.57 | 4,616 |
| Market Hedge | 0 | +83.7% | 0.23 | 0 |
| Market Hedge | 1 | +55.6% | 0.16 | 23,566 |
| Market Hedge | 2 | +31.7% | 0.09 | 43,276 |
