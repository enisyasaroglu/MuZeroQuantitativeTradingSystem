# Forward test: Stock Forecaster (machine learning on 103 large US stocks)

Written on 2026-12-21, **before the portfolio made its first decision.** It's judged only on live paper trading from now on, because a test on past years would use today's list of big companies, which already knows who won.

## The rule (`ml_ranker`, portfolio `stock_forecaster`)

- **Stocks:** the platform's 103 core large US companies (`CORE_STOCKS` in `src/service/universe.py`), fixed now.
- **Every month:** a gradient-boosted tree model learns, from the previous 3 years only, how each stock's returns over 1, 3, 6 and 12 months, its 3-month volatility and its distance from its 200-day average related to its return over the following month. It then predicts next month's return for every stock.
- **Holdings:** the 10 stocks with the highest predicted return, if positive, 10% each. Fewer positive predictions leave cash.
- $100,000; fee 0.10% and slippage 0.02% of each trade; orders filled at the next day's close; no risk limits beyond the rule.

It forecasts; it doesn't plan. MuZero in chess searches the moves of both players. A small investor's trades don't move prices, so there is nothing to plan against, only returns to forecast.

## How it's judged, on 21 June 2027 and again on 21 December 2027

- **Against an equal share of the same 103 stocks** (the fair comparison: same companies, no forecasting), and against SPY.
- **Working, at 12 months:** a higher return than both, with a worst fall no deeper than SPY's.
- Six months can't prove anything: 10 stocks swing a lot, and a year of monthly results is 12 numbers. Even a year that looks good would need more time before real money.

## Already known

On six ETFs, this model has trailed equal weight since 2020 (Sharpe ratio 0.14 against 0.35). Published research finds its strengths with thousands of stocks, not a handful. With 103 stocks it has more to learn from, but not as much as those studies.

This is research, not investment advice.
