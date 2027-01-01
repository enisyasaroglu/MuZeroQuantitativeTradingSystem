# Swing pullback 2000 2011

2000-05-01 to 2011-12-30 (2937 trading days) · assets XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY · fees 0.100%, slippage 0.020% · fills: next close · rebalances daily · starting cash 100,000

Code `1810fda2bbcd41c3bd79a722a555b87a82237211+local-changes` · data SHA-256 `8ce7299387c50acc…` · created 2026-12-19T13:21:46+00:00 · 6 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 2.17% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Swing Pullback | +53.6% | +3.7% | +6.5% | 0.26 (-0.26 to +0.79) | 4% | 0.37 | -12.7% | -0.33 to +0.75 | +2.1% | 17.15 |
| Equal weight of the 9 sectors | +55.0% | +3.8% | +20.7% | 0.18 (-0.31 to +0.72) | 2% | 0.25 | -53.2% | +0.06 to +0.26 | +0.2% | 1.62 |
| SPY buy and hold | +5.5% | +0.5% | +21.9% | 0.03 (-0.42 to +0.55) | – | 0.04 | -55.2% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 153 strategy configurations tried in this database. The best of 153 strategies with no skill would show a Sharpe of about 0.78 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Swing Pullback | 12 | 58% | 50% | – | -3.6% | +17.0% |
| Equal weight of the 9 sectors | 12 | 58% | 83% | 58% | -33.1% | +38.5% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (1211 days): return / Sharpe | uptrend (1726 days): return / Sharpe |
|---|---|---|
| Swing Pullback | +1.8% / -0.03 | +5.4% / 0.41 |
| Equal weight of the 9 sectors | +6.2% / 0.15 | +5.7% / 0.26 |
| SPY | +3.3% / 0.04 | +2.6% / 0.02 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (1555 days): return / Sharpe | volatile (1382 days): return / Sharpe |
|---|---|---|
| Swing Pullback | +6.9% / 0.76 | +0.5% / -0.27 |
| Equal weight of the 9 sectors | +7.7% / 0.39 | +3.9% / 0.06 |
| SPY | +2.7% / 0.04 | +3.0% / 0.03 |

## Stress periods

| Period | Dates | Swing Pullback | Equal weight of the 9 sectors | SPY |
|---|---|---|---|---|
| Global financial crisis | 2008-09-15 to 2009-03-09 | -0.2% | -45.6% | -45.2% |
| US downgrade and euro crisis | 2011-07-22 to 2011-10-03 | -5.6% | -18.1% | -17.8% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Swing Pullback | +4.2% | -6.0% to +13.6% | -4.7% | -10.8% | 24% | 0% | 45% |
| Equal weight of the 9 sectors | +5.6% | -23.4% to +36.8% | -16.5% | -34.0% | 38% | 36% | 16% |
| SPY | +2.3% | -26.6% to +33.8% | -17.8% | -35.4% | 45% | 41% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Swing Pullback | +3.8% | -1.7% to +9.6% | -7.8% | -15.3% | 13% | 1% | 40% |
| Equal weight of the 9 sectors | +4.4% | -13.2% to +22.7% | -27.6% | -48.1% | 34% | 79% | 3% |
| SPY | +1.1% | -16.1% to +19.1% | -30.4% | -52.0% | 46% | 85% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Swing Pullback | +3.8% | -0.8% to +8.2% | -9.4% | -17.8% | 8% | 2% | 35% |
| Equal weight of the 9 sectors | +4.6% | -9.3% to +18.8% | -33.0% | -56.0% | 30% | 93% | 1% |
| SPY | +0.9% | -12.9% to +14.7% | -36.9% | -60.9% | 45% | 96% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Swing Pullback | 0 | +94.5% | 0.57 | 0 |
| Swing Pullback | 1 | +53.6% | 0.26 | 31,464 |
| Swing Pullback | 2 | +21.3% | -0.05 | 55,489 |
| Equal weight of the 9 sectors | 0 | +58.7% | 0.19 | 0 |
| Equal weight of the 9 sectors | 1 | +55.0% | 0.18 | 2,653 |
| Equal weight of the 9 sectors | 2 | +51.4% | 0.17 | 5,230 |
