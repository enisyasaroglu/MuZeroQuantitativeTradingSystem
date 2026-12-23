# Short the overextended, hedged with SPY: historical test

Pre-registered in `short_overextended.md`. Research output, not investment advice.

Period: 2012-01-31 to 2026-12-01. Verdict on the primary test: **fails** (needs a positive hedged return after costs with a t-statistic of at least 2).

Hedged return = SPY hedge − short basket − costs − borrowing. Positive means the shorts did worse than their market risk explains.

| Series | Annual return | Volatility | Sharpe | t-stat | Worst fall |
|---|---:|---:|---:|---:|---:|
| Primary: combined, beta hedge, stop, 2% borrow | -6.3% | +11.1% | -0.53 | -2.05 | -70.3% |
| Dollar-neutral hedge | -8.5% | +11.1% | -0.75 | -2.87 | -78.7% |
| Stretch only | -10.4% | +13.4% | -0.75 | -2.90 | -83.1% |
| Expensiveness only | -3.8% | +9.7% | -0.35 | -1.35 | -58.1% |
| No squeeze stop | -6.8% | +11.6% | -0.55 | -2.13 | -72.8% |
| Borrow 0.5% a year | -4.9% | +11.1% | -0.40 | -1.53 | -63.4% |
| Borrow 5% a year | -9.1% | +11.1% | -0.80 | -3.09 | -80.4% |
| Short basket itself (as held, before costs) | +19.5% | +18.5% | 1.06 | 4.08 | -23.4% |
| SPY | +14.2% | +14.8% | 0.98 | 3.76 | -23.8% |
| Primary before 2021 | -8.2% | +8.6% | -0.95 | -2.85 | -54.9% |
| Primary from 2021 | -3.4% | +14.2% | -0.18 | -0.43 | -33.9% |

Five buckets of the overpricing score among all stocks with both measures, entry to exit, no stop or costs (q1 least overpriced, q5 most). For a short seller, q5 should be lowest:

| Series | Annual return | Volatility | Sharpe | t-stat | Worst fall |
|---|---:|---:|---:|---:|---:|
| q1 | +17.0% | +19.6% | 0.91 | 3.49 | -40.1% |
| q2 | +16.7% | +17.0% | 1.00 | 3.86 | -26.8% |
| q3 | +18.9% | +15.5% | 1.20 | 4.63 | -25.6% |
| q4 | +15.9% | +14.4% | 1.10 | 4.25 | -24.7% |
| q5 | +18.0% | +16.0% | 1.13 | 4.33 | -21.2% |

| Year | Hedged | Short basket | SPY | Stops |
|---|---:|---:|---:|---:|
| 2012 | -0.5% | +14.3% | +16.7% | 2 |
| 2013 | -16.0% | +38.1% | +17.5% | 1 |
| 2014 | +0.5% | +16.4% | +18.2% | 1 |
| 2015 | -8.9% | +3.8% | -2.1% | 0 |
| 2016 | +0.5% | +15.7% | +20.1% | 3 |
| 2017 | -9.1% | +41.7% | +26.1% | 2 |
| 2018 | -12.0% | +5.2% | -2.3% | 3 |
| 2019 | -7.8% | +26.0% | +22.3% | 0 |
| 2020 | -18.0% | +37.5% | +18.2% | 12 |
| 2021 | -1.5% | +22.2% | +22.0% | 8 |
| 2022 | -8.9% | +0.2% | -7.8% | 2 |
| 2023 | +4.4% | +18.4% | +20.9% | 10 |
| 2024 | -14.3% | +43.1% | +23.8% | 18 |
| 2025 | -6.9% | +24.9% | +17.7% | 21 |
| 2026 | +9.2% | -5.2% | +7.1% | 20 |

Worst month: formed 2024-10-31, -9.0%. Squeeze stops hit: 103 times, in 53 months. Largest single-stock rise against a short: +100.6%.
Average basket beta: 1.16. Stocks eligible per month (above their 200-day average, both measures): 299. Average monthly turnover: 38%. Average monthly costs including borrowing: 0.27%.

Known biases (see the pre-registration): today's index members only, which here works against the shorts; a flat borrowing fee; stops checked on closes only.
