# Ledoit wolf 2012 2026

2012-01-03 to 2026-12-08 (3755 trading days) · assets XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY, EFA, EEM, IEF, TLT, GLD · fees 0.100%, slippage 0.020% · fills: next close · rebalances monthly · starting cash 100,000

Code `841a54445ab828cc5e67c99bb675a7b13f8651ac+local-changes` · data SHA-256 `2a97ac289f8b0a07…` · created 2026-12-25T15:42:40+00:00 · 12 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 1.71% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Minimum variance, Ledoit-Wolf | +117.9% | +5.4% | +6.4% | 0.58 (+0.03 to +1.11) | 36% | 0.80 | -18.1% | -0.65 to +0.24 | +0.2% | 2.01 |
| Minimum variance, plain | +116.1% | +5.3% | +6.5% | 0.57 (+0.02 to +1.09) | 35% | 0.79 | -18.3% | -0.67 to +0.23 | +0.3% | 2.20 |
| Equal weight | +320.7% | +10.1% | +12.1% | 0.72 (+0.19 to +1.25) | 57% | 1.00 | -27.5% | -0.25 to +0.11 | +0.0% | 0.37 |
| SPY buy and hold | +633.1% | +14.3% | +16.6% | 0.79 (+0.30 to +1.31) | – | 1.11 | -33.7% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 119 strategy configurations tried in this database. The best of 119 strategies with no skill would show a Sharpe of about 0.67 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Minimum variance, Ledoit-Wolf | 15 | 80% | 20% | – | -11.6% | +15.8% |
| Minimum variance, plain | 15 | 80% | 20% | 40% | -11.9% | +15.6% |
| Equal weight | 15 | 80% | 20% | 80% | -9.2% | +24.4% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (519 days): return / Sharpe | uptrend (3236 days): return / Sharpe |
|---|---|---|
| Minimum variance, Ledoit-Wolf | +5.0% / 0.29 | +5.5% / 0.70 |
| Minimum variance, plain | +4.6% / 0.26 | +5.5% / 0.70 |
| Equal weight | +19.5% / 0.78 | +8.9% / 0.77 |
| SPY | +25.4% / 0.75 | +13.0% / 0.89 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (2053 days): return / Sharpe | volatile (1702 days): return / Sharpe |
|---|---|---|
| Minimum variance, Ledoit-Wolf | +2.3% / 0.10 | +9.2% / 1.01 |
| Minimum variance, plain | +2.3% / 0.11 | +9.1% / 0.99 |
| Equal weight | +3.6% / 0.21 | +18.6% / 1.12 |
| SPY | +8.9% / 0.62 | +21.8% / 0.95 |

## Stress periods

| Period | Dates | Minimum variance, Ledoit-Wolf | Minimum variance, plain | Equal weight | SPY |
|---|---|---|---|---|---|
| China devaluation | 2015-08-17 to 2015-08-25 | -3.5% | -3.5% | -7.8% | -10.6% |
| Volatility shock | 2018-01-26 to 2018-02-08 | -5.2% | -5.1% | -7.8% | -9.1% |
| Q4 2018 sell-off | 2018-10-01 to 2018-12-24 | -1.9% | -1.8% | -12.2% | -18.9% |
| COVID-19 crash | 2020-02-19 to 2020-03-23 | -10.5% | -10.4% | -27.3% | -33.4% |
| 2022 rate shock | 2022-01-03 to 2022-10-12 | -16.6% | -16.7% | -17.1% | -24.1% |
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -5.7% | -5.7% | -9.6% | -11.5% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Minimum variance, Ledoit-Wolf | +5.3% | -5.9% to +16.6% | -5.4% | -12.9% | 22% | 0% | 78% |
| Minimum variance, plain | +5.3% | -6.0% to +16.5% | -5.4% | -12.8% | 22% | 0% | 78% |
| Equal weight | +10.6% | -8.9% to +30.5% | -8.5% | -23.3% | 17% | 6% | 76% |
| SPY | +15.6% | -11.6% to +41.8% | -11.3% | -28.0% | 16% | 11% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Minimum variance, Ledoit-Wolf | +5.4% | -1.3% to +12.0% | -8.2% | -17.3% | 10% | 2% | 89% |
| Minimum variance, plain | +5.3% | -1.5% to +11.9% | -8.2% | -17.3% | 10% | 3% | 89% |
| Equal weight | +10.3% | -2.1% to +21.8% | -12.7% | -29.2% | 8% | 21% | 87% |
| SPY | +14.8% | -1.5% to +30.3% | -16.7% | -35.2% | 7% | 34% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Minimum variance, Ledoit-Wolf | +5.4% | +0.0% to +10.4% | -10.3% | -19.9% | 5% | 5% | 93% |
| Minimum variance, plain | +5.4% | -0.0% to +10.4% | -10.4% | -20.1% | 5% | 5% | 93% |
| Equal weight | +10.0% | +0.8% to +18.8% | -15.8% | -33.4% | 4% | 34% | 93% |
| SPY | +14.4% | +2.3% to +26.5% | -20.6% | -39.4% | 3% | 52% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Minimum variance, Ledoit-Wolf | 0 | +126.0% | 0.62 | 0 |
| Minimum variance, Ledoit-Wolf | 1 | +117.9% | 0.58 | 5,460 |
| Minimum variance, Ledoit-Wolf | 2 | +110.0% | 0.54 | 10,688 |
| Minimum variance, Ledoit-Wolf | 4 | +95.1% | 0.47 | 20,483 |
| Minimum variance, plain | 0 | +125.0% | 0.61 | 0 |
| Minimum variance, plain | 1 | +116.1% | 0.57 | 6,012 |
| Minimum variance, plain | 2 | +107.6% | 0.53 | 11,746 |
| Minimum variance, plain | 4 | +91.6% | 0.44 | 22,427 |
| Equal weight | 0 | +324.1% | 0.72 | 0 |
| Equal weight | 1 | +320.7% | 0.72 | 1,449 |
| Equal weight | 2 | +317.4% | 0.71 | 2,881 |
| Equal weight | 4 | +310.5% | 0.71 | 5,690 |
