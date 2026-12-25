# Core trend 2012 2026

2012-01-03 to 2026-12-08 (3755 trading days) · assets SPY, EFA, EEM, IEF, TLT, GLD · fees 0.100%, slippage 0.020% · fills: next close · rebalances monthly · starting cash 100,000

Code `841a54445ab828cc5e67c99bb675a7b13f8651ac+local-changes` · data SHA-256 `0a6e1f609359f02a…` · created 2026-12-25T16:09:21+00:00 · 12 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 1.71% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Half Steady Core, half trend | +179.5% | +7.1% | +7.0% | 0.78 (+0.32 to +1.26) | 66% | 1.08 | -10.0% | -0.30 to +0.26 | +0.3% | 2.12 |
| Steady Core | +398.0% | +11.4% | +11.4% | 0.85 (+0.37 to +1.34) | 75% | 1.19 | -19.1% | -0.13 to +0.25 | +0.1% | 0.94 |
| Multi-Speed Trend | +51.5% | +2.8% | +4.1% | 0.29 (-0.14 to +0.73) | 7% | 0.39 | -8.8% | -1.11 to +0.04 | +0.4% | 3.63 |
| SPY buy and hold | +633.1% | +14.3% | +16.6% | 0.79 (+0.30 to +1.31) | – | 1.11 | -33.7% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 119 strategy configurations tried in this database. The best of 119 strategies with no skill would show a Sharpe of about 0.67 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Half Steady Core, half trend | 15 | 80% | 13% | – | -5.5% | +17.0% |
| Steady Core | 15 | 80% | 27% | 87% | -10.8% | +25.4% |
| Multi-Speed Trend | 15 | 80% | 13% | 13% | -3.1% | +11.9% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (519 days): return / Sharpe | uptrend (3236 days): return / Sharpe |
|---|---|---|
| Half Steady Core, half trend | +10.0% / 0.92 | +6.7% / 0.76 |
| Steady Core | +16.5% / 0.87 | +10.6% / 0.87 |
| Multi-Speed Trend | +4.1% / 0.52 | +2.7% / 0.25 |
| SPY | +25.4% / 0.75 | +13.0% / 0.89 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (2053 days): return / Sharpe | volatile (1702 days): return / Sharpe |
|---|---|---|
| Half Steady Core, half trend | +4.5% / 0.44 | +10.3% / 1.13 |
| Steady Core | +7.4% / 0.58 | +16.3% / 1.11 |
| Multi-Speed Trend | +1.7% / -0.02 | +4.3% / 0.62 |
| SPY | +8.9% / 0.62 | +21.8% / 0.95 |

## Stress periods

| Period | Dates | Half Steady Core, half trend | Steady Core | Multi-Speed Trend | SPY |
|---|---|---|---|---|---|
| China devaluation | 2015-08-17 to 2015-08-25 | -4.3% | -8.0% | -0.6% | -10.6% |
| Volatility shock | 2018-01-26 to 2018-02-08 | -7.2% | -7.7% | -6.6% | -9.1% |
| Q4 2018 sell-off | 2018-10-01 to 2018-12-24 | -7.1% | -11.7% | -2.4% | -18.9% |
| COVID-19 crash | 2020-02-19 to 2020-03-23 | -8.7% | -18.6% | +1.8% | -33.4% |
| 2022 rate shock | 2022-01-03 to 2022-10-12 | -8.5% | -15.7% | -0.7% | -24.1% |
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -5.1% | -7.6% | -2.5% | -11.5% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Half Steady Core, half trend | +7.2% | -3.6% to +17.9% | -5.3% | -10.2% | 14% | 0% | 79% |
| Steady Core | +11.7% | -7.0% to +30.0% | -8.6% | -17.1% | 14% | 3% | 68% |
| Multi-Speed Trend | +2.6% | -3.1% to +9.0% | -3.0% | -7.2% | 22% | 0% | 81% |
| SPY | +15.6% | -11.6% to +41.8% | -11.3% | -28.0% | 16% | 11% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Half Steady Core, half trend | +7.3% | +0.8% to +13.5% | -7.8% | -14.0% | 3% | 1% | 88% |
| Steady Core | +11.6% | +0.6% to +22.2% | -12.2% | -23.3% | 4% | 10% | 78% |
| Multi-Speed Trend | +2.8% | -0.7% to +6.3% | -5.0% | -9.6% | 9% | 0% | 90% |
| SPY | +14.8% | -1.5% to +30.3% | -16.7% | -35.2% | 7% | 34% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Half Steady Core, half trend | +7.1% | +2.2% to +11.9% | -8.8% | -15.6% | 1% | 1% | 92% |
| Steady Core | +11.4% | +3.1% to +19.6% | -14.3% | -25.9% | 2% | 18% | 83% |
| Multi-Speed Trend | +2.8% | +0.1% to +5.6% | -6.1% | -11.0% | 5% | 0% | 95% |
| SPY | +14.4% | +2.3% to +26.5% | -20.6% | -39.4% | 3% | 52% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Half Steady Core, half trend | 0 | +190.6% | 0.82 | 0 |
| Half Steady Core, half trend | 1 | +179.5% | 0.78 | 6,239 |
| Half Steady Core, half trend | 2 | +168.9% | 0.74 | 12,184 |
| Half Steady Core, half trend | 4 | +148.9% | 0.67 | 23,246 |
| Steady Core | 0 | +407.0% | 0.86 | 0 |
| Steady Core | 1 | +398.0% | 0.85 | 3,962 |
| Steady Core | 2 | +389.2% | 0.84 | 7,826 |
| Steady Core | 4 | +372.1% | 0.82 | 15,265 |
| Multi-Speed Trend | 0 | +61.7% | 0.40 | 0 |
| Multi-Speed Trend | 1 | +51.5% | 0.29 | 7,451 |
| Multi-Speed Trend | 2 | +42.0% | 0.18 | 14,380 |
| Multi-Speed Trend | 4 | +24.7% | -0.03 | 26,813 |
