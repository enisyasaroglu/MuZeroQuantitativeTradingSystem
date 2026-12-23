# Downtrend short 2007 2011

2007-06-01 to 2011-12-30 (1157 trading days) · assets SPY, SH · fees 0.100%, slippage 0.020% · fills: next close · rebalances daily · starting cash 100,000

Code `1810fda2bbcd41c3bd79a722a555b87a82237211+local-changes` · data SHA-256 `1b31042caf51fdbd…` · created 2026-12-19T13:17:05+00:00 · 6 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 0.88% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Downtrend Short | -9.5% | -2.2% | +23.1% | -0.02 (-0.81 to +0.67) | 0% | -0.02 | -49.3% | -1.49 to +1.29 | +0.6% | 4.69 |
| Market Hedge | -32.7% | -8.3% | +27.2% | -0.21 (-1.13 to +0.57) | 0% | -0.30 | -46.1% | -1.62 to +1.02 | +2.2% | 18.61 |
| SPY buy and hold | -9.9% | -2.2% | +27.5% | 0.02 (-0.69 to +0.77) | – | 0.03 | -55.2% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 152 strategy configurations tried in this database. The best of 152 strategies with no skill would show a Sharpe of about 1.25 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Downtrend Short | 5 | 40% | 40% | – | -18.2% | +21.7% |
| Market Hedge | 5 | 40% | 20% | 40% | -27.8% | +21.7% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (528 days): return / Sharpe | uptrend (629 days): return / Sharpe |
|---|---|---|
| Downtrend Short | -1.4% / -0.07 | +2.1% / 0.37 |
| Market Hedge | -8.3% / -0.25 | -2.1% / -0.18 |
| SPY | +5.3% / 0.12 | -1.7% / -0.16 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (477 days): return / Sharpe | volatile (680 days): return / Sharpe |
|---|---|---|
| Downtrend Short | -0.8% / -0.11 | +1.4% / 0.00 |
| Market Hedge | +17.6% / 1.04 | -20.7% / -0.68 |
| SPY | +19.6% / 1.17 | -11.2% / -0.38 |

## Stress periods

| Period | Dates | Downtrend Short | Market Hedge | SPY |
|---|---|---|---|---|
| Global financial crisis | 2008-09-15 to 2009-03-09 | +56.5% | +56.5% | -45.2% |
| US downgrade and euro crisis | 2011-07-22 to 2011-10-03 | +2.4% | +3.9% | -17.8% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Downtrend Short | -3.1% | -27.3% to +31.9% | -19.0% | -33.5% | 57% | 44% | 54% |
| Market Hedge | -8.7% | -38.8% to +35.4% | -25.8% | -45.3% | 65% | 75% | 59% |
| SPY | -0.6% | -32.8% to +38.5% | -22.4% | -42.0% | 51% | 60% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Downtrend Short | -2.4% | -17.2% to +17.2% | -31.9% | -51.1% | 60% | 92% | 52% |
| Market Hedge | -8.4% | -26.5% to +16.0% | -44.6% | -66.9% | 73% | 99% | 63% |
| SPY | -2.1% | -22.1% to +20.2% | -37.9% | -62.6% | 57% | 95% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Downtrend Short | -2.5% | -14.1% to +12.1% | -40.0% | -61.6% | 62% | 99% | 52% |
| Market Hedge | -8.2% | -23.6% to +9.6% | -56.1% | -79.2% | 80% | 100% | 66% |
| SPY | -2.0% | -18.0% to +14.8% | -46.5% | -72.0% | 58% | 99% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Downtrend Short | 0 | -6.9% | 0.01 | 0 |
| Downtrend Short | 1 | -9.5% | -0.02 | 3,009 |
| Downtrend Short | 2 | -12.1% | -0.04 | 5,935 |
| Market Hedge | 0 | -24.8% | -0.12 | 0 |
| Market Hedge | 1 | -32.7% | -0.21 | 9,007 |
| Market Hedge | 2 | -39.7% | -0.30 | 17,090 |
