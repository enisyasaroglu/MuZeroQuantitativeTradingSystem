# Valuation long-short: historical test (valuation-v1.1)

Pre-registered in `valuation_long_short.md`. Research output, not investment advice.

Period: 2012-01-31 to 2026-12-01. Verdict on the primary test: **fails** (needs a positive return with a t-statistic of at least 2).

| Series | Annual return | Volatility | Sharpe | t-stat | Worst fall |
|---|---:|---:|---:|---:|---:|
| Long-short, after costs | -1.6% | +17.2% | -0.01 | -0.03 | -48.1% |
| Long basket (cheapest 30) | +18.3% | +19.9% | 0.95 | 3.65 | -37.4% |
| Short basket (most expensive 30) | +16.7% | +18.6% | 0.93 | 3.58 | -34.9% |
| SPY | +14.2% | +14.8% | 0.98 | 3.76 | -23.8% |
| Long-short before 2021 | -5.0% | +12.4% | -0.35 | -1.04 | -48.1% |
| Long-short from 2021 | +3.8% | +22.7% | 0.28 | 0.67 | -45.5% |

Quintiles, equal weight, no costs (q1 most expensive, q5 cheapest):

| Quintile | Annual return | Volatility | Sharpe | t-stat | Worst fall |
|---|---:|---:|---:|---:|---:|
| q1 | +17.7% | +16.2% | 1.10 | 4.22 | -25.2% |
| q2 | +18.8% | +15.0% | 1.23 | 4.75 | -24.5% |
| q3 | +15.8% | +15.5% | 1.03 | 3.98 | -27.4% |
| q4 | +18.0% | +16.0% | 1.12 | 4.32 | -28.9% |
| q5 | +16.6% | +18.6% | 0.93 | 3.57 | -37.4% |

| Year | Long-short | Long | SPY |
|---|---:|---:|---:|
| 2012 | -0.1% | +20.9% | +16.7% |
| 2013 | -6.8% | +29.7% | +17.5% |
| 2014 | +6.9% | +30.8% | +18.2% |
| 2015 | -9.5% | -6.4% | -2.1% |
| 2016 | +16.5% | +35.8% | +20.1% |
| 2017 | -14.1% | +25.9% | +26.1% |
| 2018 | -6.9% | +2.4% | -2.3% |
| 2019 | -14.8% | +19.3% | +22.3% |
| 2020 | -11.5% | +15.8% | +18.2% |
| 2021 | +23.5% | +36.6% | +22.0% |
| 2022 | +33.1% | +14.5% | -7.8% |
| 2023 | -13.5% | +16.7% | +20.9% |
| 2024 | -20.9% | +14.6% | +23.8% |
| 2025 | +11.9% | +13.7% | +17.7% |
| 2026 | -0.9% | +9.1% | +7.1% |

Stocks scored per month on average: 437. Average monthly turnover: 22%. Average monthly costs: 0.15%.

Known biases (see the pre-registration): today's index members only (survivorship), a flat 0.5% borrow fee, and short own-histories before 2015.
