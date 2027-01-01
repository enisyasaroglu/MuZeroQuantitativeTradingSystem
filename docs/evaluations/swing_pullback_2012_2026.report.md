# Swing pullback 2012 2026

2012-01-03 to 2026-12-08 (3755 trading days) · assets XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY · fees 0.100%, slippage 0.020% · fills: next close · rebalances daily · starting cash 100,000

Code `1810fda2bbcd41c3bd79a722a555b87a82237211+local-changes` · data SHA-256 `fb7905ccf99dec37…` · created 2026-12-19T13:19:41+00:00 · 6 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 1.71% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Swing Pullback | +82.3% | +4.1% | +6.9% | 0.37 (-0.02 to +0.78) | 11% | 0.52 | -11.0% | -0.88 to +0.01 | +2.5% | 20.76 |
| Equal weight of the 9 sectors | +516.7% | +13.0% | +15.7% | 0.75 (+0.24 to +1.29) | 58% | 1.05 | -36.8% | -0.19 to +0.12 | +0.2% | 1.47 |
| SPY buy and hold | +630.7% | +14.3% | +16.6% | 0.79 (+0.30 to +1.31) | – | 1.11 | -33.7% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 153 strategy configurations tried in this database. The best of 153 strategies with no skill would show a Sharpe of about 0.69 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Swing Pullback | 15 | 93% | 20% | – | -9.9% | +11.3% |
| Equal weight of the 9 sectors | 15 | 80% | 27% | 87% | -6.8% | +29.3% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (520 days): return / Sharpe | uptrend (3235 days): return / Sharpe |
|---|---|---|
| Swing Pullback | +0.6% / -0.23 | +4.9% / 0.46 |
| Equal weight of the 9 sectors | +24.2% / 0.74 | +11.7% / 0.85 |
| SPY | +24.5% / 0.72 | +13.2% / 0.90 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (2052 days): return / Sharpe | volatile (1703 days): return / Sharpe |
|---|---|---|
| Swing Pullback | +2.4% / 0.10 | +6.5% / 0.64 |
| Equal weight of the 9 sectors | +5.9% / 0.39 | +22.5% / 1.04 |
| SPY | +8.9% / 0.62 | +21.8% / 0.95 |

## Stress periods

| Period | Dates | Swing Pullback | Equal weight of the 9 sectors | SPY |
|---|---|---|---|---|
| China devaluation | 2015-08-17 to 2015-08-25 | -3.6% | -10.4% | -10.6% |
| Volatility shock | 2018-01-26 to 2018-02-08 | -4.6% | -9.1% | -9.1% |
| Q4 2018 sell-off | 2018-10-01 to 2018-12-24 | -3.5% | -17.6% | -18.9% |
| COVID-19 crash | 2020-02-19 to 2020-03-23 | -5.4% | -36.6% | -33.4% |
| 2022 rate shock | 2022-01-03 to 2022-10-12 | -10.3% | -14.1% | -24.3% |
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -0.0% | -11.4% | -11.5% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Swing Pullback | +4.5% | -5.2% to +13.4% | -5.0% | -10.1% | 22% | 0% | 79% |
| Equal weight of the 9 sectors | +14.2% | -11.5% to +38.1% | -10.3% | -29.9% | 16% | 10% | 61% |
| SPY | +15.6% | -11.7% to +41.8% | -11.3% | -28.0% | 16% | 11% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Swing Pullback | +4.3% | -1.0% to +9.5% | -7.5% | -14.0% | 10% | 0% | 89% |
| Equal weight of the 9 sectors | +13.5% | -2.5% to +28.0% | -15.6% | -36.8% | 8% | 30% | 69% |
| SPY | +14.8% | -1.5% to +30.3% | -16.7% | -35.2% | 7% | 34% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Swing Pullback | +4.3% | -0.3% to +8.5% | -9.1% | -16.5% | 6% | 1% | 95% |
| Equal weight of the 9 sectors | +13.1% | +1.2% to +24.4% | -19.4% | -40.8% | 3% | 47% | 73% |
| SPY | +14.4% | +2.3% to +26.5% | -20.7% | -39.4% | 3% | 52% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Swing Pullback | 0 | +164.7% | 0.74 | 0 |
| Swing Pullback | 1 | +82.3% | 0.37 | 48,665 |
| Swing Pullback | 2 | +25.7% | 0.01 | 79,966 |
| Equal weight of the 9 sectors | 0 | +533.2% | 0.76 | 0 |
| Equal weight of the 9 sectors | 1 | +516.7% | 0.75 | 7,501 |
| Equal weight of the 9 sectors | 2 | +500.6% | 0.74 | 14,731 |
