# Ledoit wolf 2005 2011

2005-06-01 to 2011-12-30 (1660 trading days) · assets XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY, EFA, EEM, IEF, TLT, GLD · fees 0.100%, slippage 0.020% · fills: next close · rebalances monthly · starting cash 100,000

Code `841a54445ab828cc5e67c99bb675a7b13f8651ac+local-changes` · data SHA-256 `11e1b2a9a21073c8…` · created 2026-12-25T15:34:01+00:00 · 12 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 1.95% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Minimum variance, Ledoit-Wolf | +73.3% | +8.7% | +6.5% | 1.02 (+0.17 to +1.95) | 51% | 1.53 | -12.2% | +0.07 to +1.71 | +0.2% | 1.87 |
| Minimum variance, plain | +76.2% | +9.0% | +6.4% | 1.08 (+0.20 to +2.01) | 57% | 1.62 | -11.1% | +0.09 to +1.77 | +0.2% | 2.00 |
| Equal weight | +56.6% | +7.0% | +18.4% | 0.36 (-0.26 to +1.07) | 5% | 0.50 | -43.3% | +0.04 to +0.38 | +0.1% | 0.50 |
| SPY buy and hold | +19.4% | +2.7% | +23.6% | 0.15 (-0.43 to +0.81) | – | 0.21 | -55.2% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 119 strategy configurations tried in this database. The best of 119 strategies with no skill would show a Sharpe of about 1.01 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Minimum variance, Ledoit-Wolf | 7 | 86% | 43% | – | -2.8% | +15.2% |
| Minimum variance, plain | 7 | 86% | 43% | 71% | -1.6% | +15.4% |
| Equal weight | 7 | 71% | 57% | 57% | -22.8% | +24.9% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (558 days): return / Sharpe | uptrend (1035 days): return / Sharpe |
|---|---|---|
| Minimum variance, Ledoit-Wolf | +6.7% / 0.66 | +10.0% / 1.47 |
| Minimum variance, plain | +7.2% / 0.75 | +10.1% / 1.49 |
| Equal weight | +10.1% / 0.33 | +7.2% / 0.41 |
| SPY | +9.5% / 0.24 | +3.2% / 0.06 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (777 days): return / Sharpe | volatile (883 days): return / Sharpe |
|---|---|---|
| Minimum variance, Ledoit-Wolf | +7.4% / 0.98 | +9.6% / 1.06 |
| Minimum variance, plain | +7.4% / 0.98 | +10.1% / 1.15 |
| Equal weight | +15.9% / 1.16 | +2.0% / -0.00 |
| SPY | +14.9% / 0.92 | -2.8% / -0.16 |

## Stress periods

| Period | Dates | Minimum variance, Ledoit-Wolf | Minimum variance, plain | Equal weight | SPY |
|---|---|---|---|---|---|
| Global financial crisis | 2008-09-15 to 2009-03-09 | -5.6% | -4.5% | -35.6% | -45.2% |
| US downgrade and euro crisis | 2011-07-22 to 2011-10-03 | +4.5% | +4.6% | -12.3% | -17.8% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Minimum variance, Ledoit-Wolf | +8.5% | -3.4% to +21.9% | -4.4% | -10.7% | 12% | 0% | 39% |
| Minimum variance, plain | +8.8% | -2.9% to +22.4% | -4.3% | -10.3% | 12% | 0% | 38% |
| Equal weight | +8.0% | -17.1% to +35.5% | -13.8% | -29.5% | 31% | 23% | 24% |
| SPY | +3.9% | -25.5% to +36.9% | -18.3% | -36.9% | 42% | 42% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Minimum variance, Ledoit-Wolf | +8.7% | +1.8% to +16.1% | -7.3% | -14.4% | 2% | 0% | 29% |
| Minimum variance, plain | +9.0% | +2.0% to +16.4% | -7.3% | -13.8% | 2% | 0% | 29% |
| Equal weight | +7.3% | -8.6% to +23.0% | -22.6% | -40.3% | 21% | 60% | 9% |
| SPY | +3.3% | -15.3% to +21.6% | -29.8% | -52.2% | 39% | 84% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Minimum variance, Ledoit-Wolf | +8.6% | +3.0% to +14.5% | -9.2% | -16.2% | 1% | 2% | 23% |
| Minimum variance, plain | +8.9% | +3.2% to +14.7% | -8.8% | -15.2% | 0% | 1% | 23% |
| Equal weight | +7.3% | -4.6% to +19.7% | -26.8% | -46.6% | 16% | 80% | 5% |
| SPY | +2.9% | -11.4% to +17.9% | -36.4% | -60.7% | 36% | 96% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Minimum variance, Ledoit-Wolf | 0 | +76.0% | 1.06 | 0 |
| Minimum variance, Ledoit-Wolf | 1 | +73.3% | 1.02 | 1,869 |
| Minimum variance, Ledoit-Wolf | 2 | +70.7% | 0.99 | 3,703 |
| Minimum variance, Ledoit-Wolf | 4 | +65.6% | 0.92 | 7,270 |
| Minimum variance, plain | 0 | +79.1% | 1.11 | 0 |
| Minimum variance, plain | 1 | +76.2% | 1.08 | 2,007 |
| Minimum variance, plain | 2 | +73.4% | 1.04 | 3,976 |
| Minimum variance, plain | 4 | +67.8% | 0.96 | 7,798 |
| Equal weight | 0 | +57.3% | 0.36 | 0 |
| Equal weight | 1 | +56.6% | 0.36 | 504 |
| Equal weight | 2 | +55.9% | 0.35 | 1,005 |
| Equal weight | 4 | +54.5% | 0.35 | 1,998 |
