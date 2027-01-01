# Regime switch 2012 2026

2012-01-03 to 2026-12-08 (3755 trading days) · assets SPY, EFA, EEM, IEF, TLT, GLD · fees 0.100%, slippage 0.020% · fills: next close · rebalances monthly · starting cash 100,000

Code `1810fda2bbcd41c3bd79a722a555b87a82237211+local-changes` · data SHA-256 `3433c43e57bc0ac5…` · created 2026-12-17T13:44:26+00:00 · 16 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 1.71% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| Market-conditions switcher | +127.9% | +5.7% | +10.1% | 0.43 (-0.06 to +0.88) | 16% | 0.59 | -24.8% | -0.79 to +0.01 | +0.7% | 6.14 |
| Strategy Bandit | +135.3% | +5.9% | +7.4% | 0.58 (+0.09 to +1.04) | 33% | 0.80 | -13.2% | -0.63 to +0.18 | +0.2% | 1.70 |
| Equal blend of the six strategies | +124.7% | +5.6% | +7.2% | 0.56 (+0.04 to +1.03) | 30% | 0.77 | -14.8% | -0.64 to +0.14 | +0.2% | 1.51 |
| Equal weight of the six ETFs | +144.6% | +6.2% | +9.5% | 0.50 (-0.03 to +1.00) | 23% | 0.70 | -24.1% | -0.68 to +0.06 | +0.0% | 0.34 |
| SPY buy and hold | +633.1% | +14.3% | +16.6% | 0.79 (+0.30 to +1.31) | – | 1.11 | -33.7% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 153 strategy configurations tried in this database. The best of 153 strategies with no skill would show a Sharpe of about 0.69 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| Market-conditions switcher | 15 | 73% | 20% | – | -18.5% | +25.0% |
| Strategy Bandit | 15 | 80% | 20% | 53% | -10.0% | +22.5% |
| Equal blend of the six strategies | 15 | 80% | 20% | 47% | -10.4% | +21.8% |
| Equal weight of the six ETFs | 15 | 73% | 13% | 47% | -16.7% | +26.1% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (519 days): return / Sharpe | uptrend (3236 days): return / Sharpe |
|---|---|---|
| Market-conditions switcher | +7.3% / 0.43 | +5.8% / 0.43 |
| Strategy Bandit | +8.8% / 0.76 | +5.6% / 0.55 |
| Equal blend of the six strategies | +8.1% / 0.65 | +5.3% / 0.54 |
| Equal weight of the six ETFs | +13.5% / 0.76 | +5.3% / 0.44 |
| SPY | +25.4% / 0.75 | +13.0% / 0.89 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (2053 days): return / Sharpe | volatile (1702 days): return / Sharpe |
|---|---|---|
| Market-conditions switcher | +2.4% / 0.07 | +10.4% / 0.80 |
| Strategy Bandit | +2.6% / 0.13 | +10.1% / 1.06 |
| Equal blend of the six strategies | +2.0% / 0.04 | +10.2% / 1.09 |
| Equal weight of the six ETFs | +0.6% / -0.14 | +13.5% / 1.07 |
| SPY | +8.9% / 0.62 | +21.8% / 0.95 |

## Stress periods

| Period | Dates | Market-conditions switcher | Strategy Bandit | Equal blend of the six strategies | Equal weight of the six ETFs | SPY |
|---|---|---|---|---|---|---|
| China devaluation | 2015-08-17 to 2015-08-25 | -3.8% | -3.5% | -3.8% | -4.4% | -10.6% |
| Volatility shock | 2018-01-26 to 2018-02-08 | -9.5% | -6.7% | -6.3% | -6.1% | -9.1% |
| Q4 2018 sell-off | 2018-10-01 to 2018-12-24 | -4.7% | -3.4% | -3.5% | -5.2% | -18.9% |
| COVID-19 crash | 2020-02-19 to 2020-03-23 | -13.3% | -9.9% | -10.0% | -13.9% | -33.4% |
| 2022 rate shock | 2022-01-03 to 2022-10-12 | -16.2% | -11.4% | -13.6% | -22.7% | -24.1% |
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -5.2% | -4.7% | -4.7% | -7.1% | -11.5% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Market-conditions switcher | +5.7% | -9.7% to +22.0% | -7.6% | -16.9% | 27% | 2% | 78% |
| Strategy Bandit | +5.8% | -6.0% to +18.0% | -5.6% | -12.6% | 20% | 0% | 78% |
| Equal blend of the six strategies | +5.5% | -5.9% to +17.4% | -5.5% | -12.7% | 21% | 0% | 79% |
| Equal weight of the six ETFs | +6.1% | -9.3% to +23.4% | -7.8% | -16.9% | 26% | 2% | 80% |
| SPY | +15.6% | -11.6% to +41.8% | -11.3% | -28.0% | 16% | 11% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Market-conditions switcher | +5.8% | -3.4% to +15.3% | -12.2% | -23.6% | 15% | 11% | 89% |
| Strategy Bandit | +6.0% | -1.5% to +12.9% | -8.6% | -17.6% | 8% | 3% | 88% |
| Equal blend of the six strategies | +5.7% | -1.4% to +12.5% | -8.6% | -17.6% | 9% | 2% | 89% |
| Equal weight of the six ETFs | +6.4% | -3.5% to +15.6% | -12.1% | -24.0% | 14% | 11% | 91% |
| SPY | +14.8% | -1.5% to +30.3% | -16.7% | -35.2% | 7% | 34% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| Market-conditions switcher | +5.7% | -1.3% to +13.0% | -15.4% | -27.6% | 9% | 22% | 94% |
| Strategy Bandit | +5.8% | +0.4% to +11.1% | -10.8% | -20.5% | 4% | 6% | 93% |
| Equal blend of the six strategies | +5.5% | +0.2% to +10.7% | -10.7% | -20.1% | 5% | 5% | 94% |
| Equal weight of the six ETFs | +6.1% | -1.1% to +13.5% | -14.9% | -27.5% | 8% | 21% | 94% |
| SPY | +14.4% | +2.3% to +26.5% | -20.6% | -39.4% | 3% | 52% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| Market-conditions switcher | 0 | +154.6% | 0.50 | 0 |
| Market-conditions switcher | 1 | +127.9% | 0.43 | 16,522 |
| Market-conditions switcher | 2 | +104.1% | 0.36 | 31,114 |
| Market-conditions switcher | 4 | +63.6% | 0.21 | 55,338 |
| Strategy Bandit | 0 | +142.8% | 0.61 | 0 |
| Strategy Bandit | 1 | +135.3% | 0.58 | 4,612 |
| Strategy Bandit | 2 | +128.0% | 0.55 | 9,052 |
| Strategy Bandit | 4 | +114.2% | 0.50 | 17,440 |
| Equal blend of the six strategies | 0 | +131.2% | 0.58 | 0 |
| Equal blend of the six strategies | 1 | +124.7% | 0.56 | 3,985 |
| Equal blend of the six strategies | 2 | +118.5% | 0.53 | 7,837 |
| Equal blend of the six strategies | 4 | +106.6% | 0.48 | 15,161 |
| Equal weight of the six ETFs | 0 | +146.3% | 0.50 | 0 |
| Equal weight of the six ETFs | 1 | +144.6% | 0.50 | 936 |
| Equal weight of the six ETFs | 2 | +142.9% | 0.49 | 1,862 |
| Equal weight of the six ETFs | 4 | +139.5% | 0.49 | 3,686 |
