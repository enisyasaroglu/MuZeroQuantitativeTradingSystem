# Core trend 2005 2011

2005-12-01 to 2011-12-30 (1532 trading days) · assets SPY, EFA, EEM, IEF, TLT, GLD · fees 0.100%, slippage 0.020% · fills: next close · rebalances monthly · starting cash 100,000

Code `841a54445ab828cc5e67c99bb675a7b13f8651ac+local-changes` · data SHA-256 `b149cd9dd8e1596f…` · created 2026-12-25T15:55:27+00:00 · 12 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 1.82% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Half Steady Core, half trend | +45.4% | +6.3% | +7.6% | 0.61 (-0.10 to +1.28) | 14% | 0.85 | -12.9% | +0.02 to +0.91 | +0.3% | 2.11 |
| Steady Core | +52.0% | +7.1% | +13.2% | 0.45 (-0.23 to +1.14) | 7% | 0.62 | -26.4% | -0.04 to +0.66 | +0.1% | 1.25 |
| Multi-Speed Trend | +36.6% | +5.3% | +4.4% | 0.77 (+0.12 to +1.42) | 25% | 1.08 | -3.8% | -0.23 to +1.47 | +0.4% | 3.20 |
| SPY buy and hold | +12.7% | +2.0% | +24.4% | 0.13 (-0.48 to +0.81) | – | 0.18 | -55.2% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 119 strategy configurations tried in this database. The best of 119 strategies with no skill would show a Sharpe of about 1.05 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Half Steady Core, half trend | 7 | 71% | 57% | – | -8.6% | +13.5% |
| Steady Core | 7 | 71% | 71% | 71% | -18.8% | +24.0% |
| Multi-Speed Trend | 7 | 100% | 14% | 29% | +0.0% | +11.2% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (547 days): return / Sharpe | uptrend (985 days): return / Sharpe |
|---|---|---|
| Half Steady Core, half trend | +4.4% / 0.45 | +7.6% / 0.69 |
| Steady Core | +5.0% / 0.26 | +9.3% / 0.60 |
| Multi-Speed Trend | +4.0% / 0.79 | +5.9% / 0.77 |
| SPY | +7.5% / 0.18 | +3.5% / 0.09 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (705 days): return / Sharpe | volatile (827 days): return / Sharpe |
|---|---|---|
| Half Steady Core, half trend | +10.8% / 1.21 | +2.7% / 0.11 |
| Steady Core | +16.3% / 1.28 | +0.5% / -0.10 |
| Multi-Speed Trend | +5.3% / 0.78 | +5.1% / 0.76 |
| SPY | +16.3% / 1.00 | -4.7% / -0.22 |

## Stress periods

| Period | Dates | Half Steady Core, half trend | Steady Core | Multi-Speed Trend | SPY |
|---|---|---|---|---|---|
| Global financial crisis | 2008-09-15 to 2009-03-09 | -7.1% | -14.6% | +0.8% | -45.2% |
| US downgrade and euro crisis | 2011-07-22 to 2011-10-03 | -3.4% | -9.9% | +3.2% | -17.8% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Half Steady Core, half trend | +6.4% | -4.6% to +17.9% | -5.6% | -10.6% | 18% | 0% | 41% |
| Steady Core | +7.5% | -11.3% to +27.7% | -10.1% | -19.7% | 27% | 4% | 35% |
| Multi-Speed Trend | +5.3% | -0.9% to +11.5% | -2.7% | -5.4% | 9% | 0% | 45% |
| SPY | +2.9% | -28.3% to +36.9% | -19.1% | -38.6% | 45% | 46% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Half Steady Core, half trend | +6.3% | -0.0% to +13.0% | -8.3% | -14.7% | 5% | 1% | 32% |
| Steady Core | +7.0% | -4.0% to +18.7% | -15.5% | -27.2% | 14% | 24% | 24% |
| Multi-Speed Trend | +5.2% | +1.7% to +9.1% | -4.1% | -7.0% | 1% | 0% | 38% |
| SPY | +1.8% | -15.6% to +21.8% | -31.6% | -54.4% | 43% | 89% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Half Steady Core, half trend | +6.3% | +1.6% to +11.3% | -9.5% | -16.1% | 2% | 1% | 27% |
| Steady Core | +7.1% | -1.0% to +15.9% | -18.2% | -31.4% | 7% | 38% | 16% |
| Multi-Speed Trend | +5.3% | +2.5% to +8.1% | -4.6% | -7.6% | 0% | 0% | 36% |
| SPY | +2.2% | -11.7% to +17.8% | -38.0% | -62.4% | 39% | 97% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Half Steady Core, half trend | 0 | +47.7% | 0.64 | 0 |
| Half Steady Core, half trend | 1 | +45.4% | 0.61 | 1,882 |
| Half Steady Core, half trend | 2 | +43.1% | 0.58 | 3,730 |
| Half Steady Core, half trend | 4 | +38.7% | 0.51 | 7,324 |
| Steady Core | 0 | +53.5% | 0.46 | 0 |
| Steady Core | 1 | +52.0% | 0.45 | 1,127 |
| Steady Core | 2 | +50.6% | 0.44 | 2,240 |
| Steady Core | 4 | +47.8% | 0.42 | 4,425 |
| Multi-Speed Trend | 0 | +39.9% | 0.86 | 0 |
| Multi-Speed Trend | 1 | +36.6% | 0.77 | 2,811 |
| Multi-Speed Trend | 2 | +33.3% | 0.68 | 5,547 |
| Multi-Speed Trend | 4 | +27.1% | 0.50 | 10,805 |
