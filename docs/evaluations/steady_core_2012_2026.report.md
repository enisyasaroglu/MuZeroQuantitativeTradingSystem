# Steady core 2012 2026

2012-01-03 to 2026-12-08 (3755 trading days) · assets SPY, GLD · fees 0.100%, slippage 0.020% · fills: next close · rebalances monthly · starting cash 100,000

Code `1810fda2bbcd41c3bd79a722a555b87a82237211+local-changes` · data SHA-256 `44f68a08f4a65b72…` · created 2026-12-19T11:57:19+00:00 · 12 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 1.71% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Steady Core | +398.0% | +11.4% | +11.4% | 0.85 (+0.37 to +1.34) | 73% | 1.19 | -19.1% | -0.13 to +0.25 | +0.1% | 0.94 |
| Plain 80% SPY, 20% gold | +502.3% | +12.8% | +13.8% | 0.82 (+0.33 to +1.34) | 68% | 1.15 | -27.9% | -0.09 to +0.15 | +0.0% | 0.22 |
| Volatility rule, no gold | +478.9% | +12.5% | +13.4% | 0.82 (+0.34 to +1.32) | 69% | 1.15 | -22.7% | -0.11 to +0.18 | +0.1% | 1.01 |
| SPY buy and hold | +630.7% | +14.3% | +16.6% | 0.79 (+0.30 to +1.31) | – | 1.11 | -33.7% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 154 strategy configurations tried in this database. The best of 154 strategies with no skill would show a Sharpe of about 0.69 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Steady Core | 15 | 80% | 27% | – | -10.8% | +25.4% |
| Plain 80% SPY, 20% gold | 15 | 80% | 33% | 87% | -14.7% | +29.8% |
| Volatility rule, no gold | 15 | 80% | 13% | 60% | -13.4% | +27.5% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (520 days): return / Sharpe | uptrend (3235 days): return / Sharpe |
|---|---|---|
| Steady Core | +16.1% / 0.85 | +10.7% / 0.87 |
| Plain 80% SPY, 20% gold | +23.3% / 0.84 | +11.4% / 0.89 |
| Volatility rule, no gold | +15.3% / 0.67 | +12.3% / 0.89 |
| SPY | +24.5% / 0.72 | +13.2% / 0.90 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (2053 days): return / Sharpe | volatile (1702 days): return / Sharpe |
|---|---|---|
| Steady Core | +7.4% / 0.58 | +16.3% / 1.11 |
| Plain 80% SPY, 20% gold | +7.5% / 0.57 | +19.7% / 1.04 |
| Volatility rule, no gold | +8.8% / 0.63 | +17.4% / 1.01 |
| SPY | +8.9% / 0.62 | +21.7% / 0.95 |

## Stress periods

| Period | Dates | Steady Core | Plain 80% SPY, 20% gold | Volatility rule, no gold | SPY |
|---|---|---|---|---|---|
| China devaluation | 2015-08-17 to 2015-08-25 | -8.0% | -8.0% | -10.6% | -10.6% |
| Volatility shock | 2018-01-26 to 2018-02-08 | -7.7% | -7.7% | -9.1% | -9.1% |
| Q4 2018 sell-off | 2018-10-01 to 2018-12-24 | -11.7% | -14.0% | -16.1% | -18.9% |
| COVID-19 crash | 2020-02-19 to 2020-03-23 | -18.6% | -27.5% | -22.4% | -33.4% |
| 2022 rate shock | 2022-01-03 to 2022-10-12 | -15.7% | -21.0% | -17.5% | -24.3% |
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -7.6% | -10.1% | -8.4% | -11.5% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Steady Core | +11.7% | -7.0% to +30.0% | -8.6% | -17.1% | 14% | 3% | 68% |
| Plain 80% SPY, 20% gold | +13.4% | -8.7% to +36.3% | -9.7% | -23.5% | 15% | 7% | 64% |
| Volatility rule, no gold | +13.6% | -8.6% to +34.0% | -10.0% | -20.0% | 16% | 5% | 68% |
| SPY | +15.6% | -11.7% to +41.8% | -11.3% | -28.0% | 16% | 11% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Steady Core | +11.6% | +0.6% to +22.2% | -12.2% | -23.3% | 4% | 10% | 77% |
| Plain 80% SPY, 20% gold | +13.2% | -0.4% to +26.4% | -14.0% | -29.8% | 5% | 23% | 72% |
| Volatility rule, no gold | +12.8% | -0.1% to +25.2% | -14.1% | -26.6% | 5% | 19% | 74% |
| SPY | +14.8% | -1.5% to +30.3% | -16.7% | -35.2% | 7% | 34% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Steady Core | +11.4% | +3.1% to +19.6% | -14.3% | -25.9% | 2% | 18% | 82% |
| Plain 80% SPY, 20% gold | +12.7% | +2.7% to +22.8% | -17.0% | -33.8% | 2% | 38% | 77% |
| Volatility rule, no gold | +12.5% | +2.8% to +21.9% | -16.7% | -29.7% | 2% | 31% | 79% |
| SPY | +14.4% | +2.3% to +26.5% | -20.7% | -39.4% | 3% | 52% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Steady Core | 0 | +406.9% | 0.86 | 0 |
| Steady Core | 1 | +398.0% | 0.85 | 3,961 |
| Steady Core | 2 | +389.2% | 0.84 | 7,825 |
| Steady Core | 4 | +372.1% | 0.82 | 15,265 |
| Plain 80% SPY, 20% gold | 0 | +506.0% | 0.82 | 0 |
| Plain 80% SPY, 20% gold | 1 | +502.3% | 0.82 | 1,028 |
| Plain 80% SPY, 20% gold | 2 | +498.6% | 0.81 | 2,046 |
| Plain 80% SPY, 20% gold | 4 | +491.3% | 0.81 | 4,054 |
| Volatility rule, no gold | 0 | +490.1% | 0.83 | 0 |
| Volatility rule, no gold | 1 | +478.9% | 0.82 | 4,994 |
| Volatility rule, no gold | 2 | +467.9% | 0.81 | 9,859 |
| Volatility rule, no gold | 4 | +446.5% | 0.79 | 19,207 |
