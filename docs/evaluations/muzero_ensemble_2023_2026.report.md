# Muzero ensemble 2023 2026

2023-11-01 to 2026-12-08 (778 trading days) · assets SPY, EFA, EEM, IEF, TLT, GLD · fees 0.100%, slippage 0.020% · fills: next close · rebalances daily · starting cash 100,000

Code `1810fda2bbcd41c3bd79a722a555b87a82237211+local-changes` · data SHA-256 `1a61c3c5a3a70763…` · created 2026-12-19T13:28:44+00:00 · 9 simulations · risk-free rate: FRED DTB3 (3-month T-bill), 4.33% a year on average

## Read this first

- Past results only. Settings chosen after looking at this period are in-sample: compare the walk-forward section, where settings are chosen on earlier data only.

## Summary

| Strategy | Return | CAGR | Volatility | Sharpe (95% CI) | Deflated Sharpe | Sortino | Max drawdown | Sharpe vs SPY (95% CI) | Costs / year | Turnover / year |
|---|---|---|---|---|---|---|---|---|---|---|
| MuZero Advanced | +19.7% | +6.0% | +5.2% | 0.31 (-0.61 to +1.44) | 2% | 0.44 | -6.0% | -1.59 to +0.24 | +0.6% | 4.83 |
| MuZero Agent (copy 1) | +26.4% | +7.9% | +12.8% | 0.32 (-0.61 to +1.29) | 2% | 0.47 | -14.0% | -1.71 to +0.27 | +0.2% | 1.69 |
| Equal weight | +50.0% | +14.0% | +11.0% | 0.86 (-0.11 to +1.88) | 12% | 1.24 | -11.6% | -0.99 to +0.64 | +0.2% | 1.60 |
| SPY buy and hold | +77.7% | +20.5% | +15.8% | 0.98 (+0.02 to +2.11) | – | 1.44 | -18.8% | – | – | – |

An interval that contains zero means no detectable difference.

Deflated Sharpe: the probability that the Sharpe ratio is real, allowing for the 152 strategy configurations tried in this database. The best of 152 strategies with no skill would show a Sharpe of about 1.52 by luck.

## Rolling 12-month windows

| Strategy | Windows | Positive | Beat SPY | Beat reference | Worst | Best |
|---|---|---|---|---|---|---|
| MuZero Advanced | 4 | 75% | 25% | – | -1.1% | +10.3% |
| MuZero Agent (copy 1) | 4 | 75% | 25% | 50% | -1.8% | +12.4% |
| Equal weight | 4 | 75% | 25% | 75% | -2.3% | +21.1% |

## Regimes: trend

uptrend: SPY closed above its 200-day average the day before

| Strategy | downtrend (63 days): return / Sharpe | uptrend (715 days): return / Sharpe |
|---|---|---|
| MuZero Advanced | +15.3% / 0.98 | +5.1% / 0.19 |
| MuZero Agent (copy 1) | +66.1% / 2.17 | +3.3% / -0.10 |
| Equal weight | +43.4% / 2.12 | +11.1% / 0.67 |
| SPY | +50.9% / 1.31 | +17.1% / 1.01 |

## Regimes: volatility

calm: SPY's 20-day volatility the day before was at or below its one-year median

| Strategy | calm (388 days): return / Sharpe | volatile (390 days): return / Sharpe |
|---|---|---|
| MuZero Advanced | +2.4% / -0.52 | +9.5% / 0.82 |
| MuZero Agent (copy 1) | -2.7% / -0.86 | +19.4% / 0.94 |
| Equal weight | +4.9% / 0.05 | +22.5% / 1.51 |
| SPY | +11.2% / 0.58 | +28.5% / 1.27 |

## Stress periods

| Period | Dates | MuZero Advanced | MuZero Agent (copy 1) | Equal weight | SPY |
|---|---|---|---|---|---|
| 2025 tariff shock | 2025-04-02 to 2025-04-08 | -5.5% | -10.8% | -7.1% | -11.5% |

## Monte Carlo: possible futures

2,000 futures, each made of random 20-day blocks of this period's real days, the same days for every strategy. It assumes the future looks like pieces of this past: a crisis unlike any in the period cannot appear. Return: yearly; ranges are the middle 90% (5th to 95th percentile).

### 1 year

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| MuZero Advanced | +6.2% | -1.6% to +13.7% | -4.1% | -8.0% | 9% | 0% | 87% |
| MuZero Agent (copy 1) | +7.8% | -8.9% to +29.8% | -9.7% | -18.7% | 23% | 3% | 83% |
| Equal weight | +14.6% | -2.3% to +31.7% | -7.6% | -13.3% | 8% | 0% | 74% |
| SPY | +21.0% | -3.3% to +49.8% | -10.5% | -19.0% | 8% | 3% | – |

### 3 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| MuZero Advanced | +6.2% | +1.6% to +10.6% | -6.0% | -10.3% | 2% | 0% | 98% |
| MuZero Agent (copy 1) | +7.9% | -2.3% to +20.0% | -15.2% | -25.5% | 10% | 18% | 95% |
| Equal weight | +14.3% | +4.4% to +24.3% | -10.3% | -17.2% | 1% | 2% | 85% |
| SPY | +21.0% | +6.7% to +36.7% | -14.2% | -23.6% | 1% | 13% | – |

### 5 years

| Strategy | Median return | Range | Median worst fall | Worst fall (1 in 20) | Chance of a loss | Chance of a 20% fall | Chance of trailing SPY |
|---|---|---|---|---|---|---|---|
| MuZero Advanced | +6.1% | +2.6% to +9.5% | -6.9% | -11.5% | 0% | 0% | 100% |
| MuZero Agent (copy 1) | +7.7% | -0.2% to +16.9% | -17.6% | -29.0% | 5% | 33% | 98% |
| Equal weight | +13.9% | +6.5% to +21.8% | -11.7% | -19.1% | 0% | 4% | 90% |
| SPY | +20.5% | +9.6% to +32.3% | -16.2% | -25.8% | 0% | 22% | – |

## Costs

| Strategy | Costs x | Return | Sharpe | Costs paid |
|---|---|---|---|---|
| MuZero Advanced | 0 | +21.9% | 0.42 | 0 |
| MuZero Advanced | 1 | +19.7% | 0.31 | 2,035 |
| MuZero Advanced | 2 | +17.6% | 0.20 | 4,027 |
| MuZero Agent (copy 1) | 0 | +27.2% | 0.33 | 0 |
| MuZero Agent (copy 1) | 1 | +26.4% | 0.32 | 722 |
| MuZero Agent (copy 1) | 2 | +25.6% | 0.30 | 1,439 |
| Equal weight | 0 | +50.9% | 0.88 | 0 |
| Equal weight | 1 | +50.0% | 0.86 | 788 |
| Equal weight | 2 | +49.0% | 0.84 | 1,569 |
