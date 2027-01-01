# Short crypto pumps while Bitcoin is in a downtrend: historical test

Pre-registered in `short_crypto_pumps.md`. Research output, not investment advice.

Period: 2020-01-31 to 2026-11-30, monthly returns. Binance USDT-margined perpetuals, 935 contracts including delisted ones. Data SHA-256 `e6b5356217f425ac…`. Bitcoin was below its 200-day average on 41% of days.

Verdict on the primary test: **fails** (needs a positive return after costs and funding with a t-statistic of at least 2). Strong evidence (also beats the control with t ≥ 2): **no**.

| Series | Annual return | Volatility | Sharpe | t-stat | Worst fall | Trades | Stopped | Liquidated |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Primary: pumps, BTC downtrend, 16% stop, 10 days, 1x | -22.6% | +37.9% | -0.47 | -1.23 | -89.9% | 1195 | 61% | 0% |
| No Bitcoin filter | -44.9% | +63.9% | -0.57 | -1.50 | -99.0% | 2848 | 60% | 0% |
| Hold 5 days | -13.0% | +34.5% | -0.22 | -0.58 | -82.6% | 1551 | 54% | 0% |
| Hold 20 days | -19.1% | +39.8% | -0.33 | -0.87 | -87.4% | 867 | 67% | 0% |
| No stop | -100.0% | +65.2% | -0.58 | -1.46 | -100.0% | 532 | 0% | 0% |
| At 10x leverage (risk illustration) | -100.0% | +326.6% | 0.68 | 0.85 | -100.0% | 83 | 0% | 64% |
| At 20x leverage (risk illustration) | -100.0% | +132.0% | 0.25 | 0.32 | -100.0% | 55 | 0% | 76% |
| Control: short every coin while BTC is in a downtrend | -27.5% | +43.8% | -0.50 | -1.31 | -91.1% | – | – | – |
| Primary minus control | -3.9% | +40.4% | 0.10 | 0.27 | -73.5% | – | – | – |
| Bitcoin, bought and held (context) | +31.1% | +63.2% | 0.73 | 1.91 | -73.0% | – | – | – |

| Year | Primary | Control | Trades |
|---|---:|---:|---:|
| 2020 | -1.8% | -44.0% | 2 |
| 2021 | -40.5% | -69.7% | 129 |
| 2022 | +54.4% | +98.2% | 232 |
| 2023 | -5.4% | -34.4% | 40 |
| 2024 | -24.1% | -42.7% | 65 |
| 2025 | -63.6% | -19.2% | 205 |
| 2026 | -27.8% | +6.4% | 522 |

Primary trades: 1195; winners 36%; best trade +98.4%, worst -16.0% (price return of the short). Largest single trade's share of the total profit: –. Funding received: -33.4% of the starting account; costs paid: +10.8%.

The leveraged rows illustrate risk only: each trade puts 10% of the account at risk as margin, and a move of 1 ÷ leverage against it loses all of that margin.

Known biases (see the pre-registration): coins never listed on Binance futures are missing; stops and liquidations are checked against daily highs; exchange failure is not modelled.
