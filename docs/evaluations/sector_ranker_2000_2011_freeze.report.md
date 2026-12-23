# Sector ranker 2000 2011 freeze

2000-02-01 to 2011-12-30 (2999 trading days) · assets XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY · fees 0.100%, slippage 0.020% · fills: next close · rebalances monthly · starting cash 100,000

Code `1810fda2bbcd41c3bd79a722a555b87a82237211+local-changes` · data SHA-256 `73d1b7d5e0ce9dca…` · created 2026-12-19T18:28:47+00:00 · 6 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 2.24% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Sector Ranker | +61.5% | +4.1% | +16.0% | 0.19 (-0.29 to +0.73) | 2% | 0.26 | -32.2% | -0.27 to +0.57 | +0.8% | 6.51 |
| Equal weight of the 9 sectors | +59.0% | +4.0% | +20.6% | 0.18 (-0.31 to +0.69) | 2% | 0.26 | -53.3% | +0.04 to +0.26 | +0.0% | 0.39 |
| SPY buy and hold | +10.4% | +0.8% | +22.0% | 0.05 (-0.42 to +0.53) | – | 0.07 | -55.2% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 153 strategy configurations tried in this database. The best of 153 strategies with no skill would show a Sharpe of about 0.78 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Sector Ranker | 12 | 58% | 50% | – | -16.5% | +22.0% |
| Equal weight of the 9 sectors | 12 | 75% | 83% | 50% | -36.9% | +34.3% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (1216 days): return / Sharpe | uptrend (1783 days): return / Sharpe |
|---|---|---|
| Sector Ranker | +4.5% / 0.15 | +5.9% / 0.22 |
| Equal weight of the 9 sectors | +6.1% / 0.15 | +6.0% / 0.26 |
| SPY | +4.5% / 0.09 | +2.4% / -0.00 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (1556 days): return / Sharpe | volatile (1443 days): return / Sharpe |
|---|---|---|
| Sector Ranker | +7.8% / 0.40 | +2.6% / 0.01 |
| Equal weight of the 9 sectors | +6.9% / 0.34 | +5.0% / 0.10 |
| SPY | +1.8% / -0.02 | +4.9% / 0.09 |

## Stress periods

| Period | Dates | Sector Ranker | Equal weight of the 9 sectors | SPY |
|---|---|---|---|---|
| Global financial crisis | 2008-09-15 to 2009-03-09 | -4.7% | -45.8% | -45.2% |
| US downgrade and euro crisis | 2011-07-22 to 2011-10-03 | -15.2% | -17.9% | -17.8% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Sector Ranker | +4.1% | -17.5% to +30.8% | -13.5% | -25.3% | 38% | 18% | 44% |
| Equal weight of the 9 sectors | +5.3% | -24.4% to +38.2% | -16.8% | -34.2% | 39% | 36% | 21% |
| SPY | +1.4% | -27.3% to +35.6% | -18.2% | -35.9% | 47% | 42% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Sector Ranker | +4.0% | -9.3% to +18.9% | -21.1% | -38.4% | 32% | 56% | 36% |
| Equal weight of the 9 sectors | +4.4% | -13.4% to +22.7% | -27.2% | -48.2% | 35% | 79% | 8% |
| SPY | +1.0% | -16.4% to +19.9% | -29.7% | -52.0% | 46% | 85% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Sector Ranker | +3.8% | -7.0% to +15.6% | -26.1% | -46.6% | 28% | 78% | 32% |
| Equal weight of the 9 sectors | +4.2% | -10.4% to +18.9% | -32.9% | -57.1% | 32% | 93% | 3% |
| SPY | +0.8% | -13.4% to +15.2% | -36.4% | -61.5% | 46% | 96% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Sector Ranker | 0 | +77.3% | 0.24 | 0 |
| Sector Ranker | 1 | +61.5% | 0.19 | 10,540 |
| Sector Ranker | 2 | +47.1% | 0.14 | 20,013 |
| Equal weight of the 9 sectors | 0 | +59.9% | 0.19 | 0 |
| Equal weight of the 9 sectors | 1 | +59.0% | 0.18 | 675 |
| Equal weight of the 9 sectors | 2 | +58.0% | 0.18 | 1,346 |
