# Steady core 2005 2011

2005-04-01 to 2011-12-30 (1702 trading days) · assets SPY, GLD · fees 0.100%, slippage 0.020% · fills: next close · rebalances monthly · starting cash 100,000

Code `1810fda2bbcd41c3bd79a722a555b87a82237211+local-changes` · data SHA-256 `5538ed30001fc833…` · created 2026-12-19T12:05:19+00:00 · 12 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 1.97% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Steady Core | +68.1% | +8.0% | +12.8% | 0.51 (-0.12 to +1.18) | 9% | 0.71 | -26.4% | +0.02 to +0.67 | +0.1% | 1.16 |
| Plain 80% SPY, 20% gold | +57.6% | +7.0% | +19.2% | 0.34 (-0.24 to +0.99) | 4% | 0.49 | -44.4% | +0.02 to +0.36 | +0.0% | 0.33 |
| Volatility rule, no gold | +34.0% | +4.4% | +15.0% | 0.23 (-0.40 to +0.91) | 2% | 0.32 | -35.8% | -0.18 to +0.34 | +0.2% | 1.26 |
| SPY buy and hold | +22.6% | +3.1% | +23.4% | 0.16 (-0.43 to +0.81) | – | 0.23 | -55.2% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 154 strategy configurations tried in this database. The best of 154 strategies with no skill would show a Sharpe of about 1.03 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Steady Core | 7 | 71% | 86% | – | -16.9% | +29.9% |
| Plain 80% SPY, 20% gold | 7 | 71% | 86% | 71% | -30.9% | +44.3% |
| Volatility rule, no gold | 7 | 57% | 29% | 14% | -21.4% | +31.8% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (558 days): return / Sharpe | uptrend (1035 days): return / Sharpe |
|---|---|---|
| Steady Core | +6.5% / 0.36 | +9.4% / 0.61 |
| Plain 80% SPY, 20% gold | +8.1% / 0.25 | +8.7% / 0.50 |
| Volatility rule, no gold | +7.1% / 0.32 | +4.1% / 0.14 |
| SPY | +9.5% / 0.24 | +3.2% / 0.06 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (777 days): return / Sharpe | volatile (896 days): return / Sharpe |
|---|---|---|
| Steady Core | +15.1% / 1.19 | +3.1% / 0.08 |
| Plain 80% SPY, 20% gold | +17.8% / 1.27 | +0.9% / -0.05 |
| Volatility rule, no gold | +11.4% / 0.78 | +0.6% / -0.09 |
| SPY | +14.9% / 0.92 | -1.9% / -0.14 |

## Stress periods

| Period | Dates | Steady Core | Plain 80% SPY, 20% gold | Volatility rule, no gold | SPY |
|---|---|---|---|---|---|
| Global financial crisis | 2008-09-15 to 2009-03-09 | -14.6% | -35.3% | -21.9% | -45.2% |
| US downgrade and euro crisis | 2011-07-22 to 2011-10-03 | -9.9% | -13.3% | -13.7% | -17.8% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Steady Core | +8.0% | -10.8% to +28.7% | -9.7% | -19.1% | 23% | 4% | 35% |
| Plain 80% SPY, 20% gold | +7.9% | -19.6% to +35.7% | -14.2% | -31.0% | 31% | 28% | 26% |
| Volatility rule, no gold | +4.7% | -16.7% to +28.2% | -12.1% | -24.5% | 36% | 14% | 50% |
| SPY | +4.4% | -26.9% to +38.0% | -18.3% | -38.1% | 42% | 44% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Steady Core | +7.9% | -2.8% to +19.5% | -14.5% | -25.9% | 11% | 20% | 24% |
| Plain 80% SPY, 20% gold | +7.3% | -8.7% to +23.3% | -23.4% | -42.2% | 23% | 67% | 13% |
| Volatility rule, no gold | +4.6% | -8.1% to +17.3% | -19.1% | -36.5% | 29% | 47% | 42% |
| SPY | +3.5% | -14.6% to +21.9% | -30.0% | -52.8% | 38% | 84% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Steady Core | +7.9% | -0.3% to +17.2% | -17.1% | -30.0% | 6% | 33% | 18% |
| Plain 80% SPY, 20% gold | +7.0% | -4.7% to +19.8% | -27.6% | -47.2% | 17% | 86% | 8% |
| Volatility rule, no gold | +4.5% | -5.3% to +14.9% | -23.2% | -42.4% | 24% | 67% | 40% |
| SPY | +3.4% | -10.7% to +18.1% | -35.9% | -60.4% | 35% | 96% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Steady Core | 0 | +69.7% | 0.52 | 0 |
| Steady Core | 1 | +68.1% | 0.51 | 1,252 |
| Steady Core | 2 | +66.4% | 0.50 | 2,488 |
| Steady Core | 4 | +63.2% | 0.48 | 4,914 |
| Plain 80% SPY, 20% gold | 0 | +58.1% | 0.35 | 0 |
| Plain 80% SPY, 20% gold | 1 | +57.6% | 0.34 | 345 |
| Plain 80% SPY, 20% gold | 2 | +57.1% | 0.34 | 688 |
| Plain 80% SPY, 20% gold | 4 | +56.0% | 0.34 | 1,370 |
| Volatility rule, no gold | 0 | +35.5% | 0.24 | 0 |
| Volatility rule, no gold | 1 | +34.0% | 0.23 | 1,209 |
| Volatility rule, no gold | 2 | +32.6% | 0.22 | 2,403 |
| Volatility rule, no gold | 4 | +29.9% | 0.20 | 4,746 |
