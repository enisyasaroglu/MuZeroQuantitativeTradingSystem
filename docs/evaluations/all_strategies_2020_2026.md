# Every strategy from the same start: 2 January 2020 to 18 December 2026

Made on 2026-12-19 from the portfolios in the app. Each started with $100,000 and pays 0.10% fees and 0.02% slippage. Days before live trading are a simulation (`backfill`), where each day sees only earlier prices.

**This is a comparison, not a test.** Nothing was fixed in advance, 36 portfolios are ranked on one stretch of history, and several strategies were chosen or designed after seeing these years. Being near the top is weak evidence of skill.

| # | Portfolio | Return | Per year | Volatility | Sharpe | Worst fall | Sharpe to Jun 2023 | Sharpe since | t against SPY | Costs paid |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | Tech Momentum | +598.2% | +32.3% | 34.4% | 0.90 | -50.2% | 1.01 | 0.78 | 2.11 | $18,012 |
| 2 | Steady Core | +121.3% | +12.1% | 13.2% | 0.72 | -19.1% | 0.56 | 0.88 | -0.79 | $1,346 |
| 3 | Volatility-Managed SPY | +113.8% | +11.6% | 14.9% | 0.61 | -22.7% | 0.51 | 0.74 | -1.11 | $1,407 |
| 4 | S&P 500 Benchmark | +148.5% | +14.0% | 20.1% | 0.61 | -33.7% | 0.51 | 0.79 | – | $137 |
| 5 | Sector Ranker | +142.3% | +13.6% | 19.8% | 0.60 | -32.0% | 0.63 | 0.58 | -0.12 | $7,958 |
| 6 | Dual Momentum Advanced | +91.4% | +9.8% | 17.3% | 0.46 | -33.7% | 0.29 | 0.75 | -1.23 | $6,741 |
| 7 | Momentum Top 3 | +65.1% | +7.5% | 12.3% | 0.41 | -19.3% | 0.12 | 0.67 | -1.33 | $16,163 |
| 8 | Month-End Rebalancing Flow | +64.0% | +7.4% | 12.4% | 0.40 | -21.5% | 0.28 | 0.59 | -2.67 | $13,739 |
| 9 | Dual Momentum | +82.1% | +9.0% | 18.8% | 0.40 | -33.7% | 0.31 | 0.53 | -1.55 | $5,052 |
| 10 | Strategy Bandit | +52.1% | +6.2% | 8.9% | 0.40 | -13.2% | 0.18 | 0.59 | -1.74 | $1,768 |
| 11 | Strategy Blend | +50.7% | +6.1% | 8.6% | 0.39 | -13.9% | 0.12 | 0.64 | -1.73 | $2,049 |
| 12 | Black-Litterman | +50.0% | +6.0% | 9.0% | 0.37 | -20.8% | -0.05 | 0.85 | -1.74 | $2,331 |
| 13 | Equal Weight | +54.2% | +6.4% | 11.6% | 0.35 | -23.9% | 0.14 | 0.58 | -1.93 | $1,607 |
| 14 | Exponentiated Gradient | +53.7% | +6.4% | 11.6% | 0.34 | -24.0% | 0.14 | 0.57 | -1.94 | $1,531 |
| 15 | Multi-Speed Trend | +33.5% | +4.2% | 4.4% | 0.31 | -5.8% | 0.29 | 0.33 | -1.72 | $3,221 |
| 16 | Momentum Top 3, risk-managed | +42.8% | +5.3% | 8.9% | 0.30 | -13.1% | -0.10 | 0.63 | -1.74 | $14,972 |
| 17 | Swing Pullback | +38.0% | +4.7% | 7.1% | 0.28 | -11.0% | 0.03 | 0.63 | -1.72 | $18,751 |
| 18 | Market-Conditions Switcher | +45.7% | +5.6% | 12.0% | 0.27 | -24.8% | -0.26 | 0.70 | -1.87 | $5,515 |
| 19 | Moving-Average Crossover | +39.7% | +4.9% | 8.9% | 0.26 | -17.0% | 0.01 | 0.48 | -1.88 | $2,130 |
| 20 | Trend Filter | +36.9% | +4.6% | 7.5% | 0.25 | -10.4% | 0.13 | 0.35 | -1.84 | $9,429 |
| 21 | PPO Agent | +47.3% | +5.7% | 16.0% | 0.25 | -26.5% | 0.35 | 0.12 | -1.50 | $40,126 |
| 22 | Risk Parity | +35.1% | +4.4% | 9.1% | 0.20 | -23.2% | 0.01 | 0.42 | -2.09 | $4,451 |
| 23 | Inverse Volatility | +34.8% | +4.4% | 9.2% | 0.20 | -23.0% | -0.03 | 0.45 | -2.17 | $2,867 |
| 24 | Volatility-Scaled Trend | +31.2% | +4.0% | 6.1% | 0.20 | -11.1% | -0.16 | 0.48 | -1.92 | $1,614 |
| 25 | Cross-Asset Carry | +34.8% | +4.4% | 12.7% | 0.17 | -29.7% | 0.37 | -0.23 | -2.01 | $1,713 |
| 26 | Market Hedge Advanced | +35.0% | +4.4% | 18.5% | 0.17 | -32.6% | 0.15 | 0.22 | -1.04 | $13,067 |
| 27 | Turn of the Month | +31.0% | +4.0% | 8.0% | 0.16 | -10.5% | 0.34 | -0.09 | -1.70 | $22,727 |
| 28 | Minimum Variance | +30.2% | +3.9% | 8.4% | 0.15 | -21.4% | -0.14 | 0.51 | -2.22 | $4,447 |
| 29 | ML Ranker | +31.3% | +4.0% | 14.1% | 0.14 | -23.8% | -0.18 | 0.51 | -2.03 | $7,817 |
| 30 | Market Hedge | +18.9% | +2.5% | 20.2% | 0.08 | -34.2% | 0.22 | -0.13 | -1.12 | $10,868 |
| 31 | Hierarchical Risk Parity | +13.8% | +1.9% | 7.6% | -0.10 | -23.5% | -0.30 | 0.14 | -2.30 | $6,202 |
| 32 | MuZero Advanced | +15.9% | +2.1% | 5.2% | -0.12 | -11.6% | -0.21 | -0.02 | -2.36 | $4,491 |
| 33 | MuZero Agent | +17.2% | +2.3% | 3.8% | -0.14 | -7.8% | -0.61 | 0.23 | -2.03 | $782 |
| 34 | Trend with Hedge | -4.1% | -0.6% | 13.3% | -0.20 | -25.0% | -0.16 | -0.27 | -1.87 | $11,949 |
| 35 | Sector Reversal | -44.5% | -8.1% | 25.1% | -0.33 | -55.6% | -0.27 | -0.46 | -4.22 | $104,346 |
| 36 | Downtrend Short | -18.2% | -2.8% | 9.8% | -0.54 | -23.3% | -0.55 | -1.03 | -1.83 | $1,562 |

Ranked by Sharpe ratio, over the T-bill rate. "t against SPY" is the t-statistic of monthly returns minus the S&P 500 Benchmark's; 2 or more would suggest a real difference.

## Read this with the table

- **Tech Momentum's lead is hindsight.** Its eight stocks (AAPL, MSFT, NVDA, GOOGL, AMZN, META, AVGO, TSLA) were picked after they had won. Simply holding the same eight, rebalanced monthly, made +769% (Sharpe 1.05, worst fall −44.9%). Corrected on 2026-12-19: this first said the momentum rule subtracted value. Recalculated without the portfolio's 4% daily-loss freeze, which fired 58 times, the rule made +816% (Sharpe 1.04, worst fall −35.5%), about level with holding the eight. The shortfall comes mostly from the freeze, not the rule.
- **MuZero, MuZero Advanced and PPO** were trained on data to March 2021 and their copies chosen on data to October 2023, so their early years flatter them.
- **Market-Conditions Switcher, Steady Core, Volatility-Managed SPY** and the other tested strategies were built knowing this period. Their own tests are in this folder.
- **Sector Ranker** was tested afterwards on 2000–2011 and failed (`sector_ranker_2000_2011.md`).
- **The order isn't stable:** the rank correlation between the first and second half's Sharpe ratios is 0.36.
- **Settings differ a little.** Four older portfolios fill orders at the same day's close, five cap each asset at 40%, and Momentum Top 3, risk-managed has extra risk rules.

## Left out

- **Quality Value:** there are no past verdicts to replay, so it starts live on 18 December 2026. Its historical test is in `four_strategies_2026_12.md`.
- **Cheapest Stocks and Most Expensive Stocks, December 2026:** chosen from December 2026 valuations; starting them in 2020 would use the future.

## Assets used for the new portfolios

Six ETFs (SPY, EFA, EEM, IEF, TLT, GLD) unless noted. Sector Ranker (top 3), Sector Reversal and Swing Pullback: the nine original sector funds, because ranking today's big stocks would use hindsight. Month-End Rebalancing Flow: SPY and IEF. Turn of the Month: SPY. Downtrend Short: SPY and SH.

This is research on past data, not investment advice.
