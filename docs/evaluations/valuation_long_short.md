# Pre-registration: long the cheapest stocks, short the most expensive

Written on 2026-12-09, **before** the historical test was built or run and before the forward baskets were formed. It fixes the rules, the data and the test of success in advance. Any change after a run goes under Amendments at the end, with its reason.

**Status:** fixed. Nothing has been run.

## The question

Does the valuation agent's cheapness score (`valuation-v1.1`) separate stocks that go on to do well from stocks that do badly? A long-short portfolio is the cleanest test: buying the cheapest and shorting the most expensive takes out most of the market's own movement, so what's left is the score's signal.

Two parts:

1. **Historical test** (the answer now): the same portfolio rebuilt every month from January 2012 to November 2026, from SEC figures as first reported at each date and prices up to that date only.
2. **Forward baskets** (the honest out-of-sample check): two baskets formed from the 8 December 2026 verdicts and tracked as they actually trade, with checkpoints at 1, 3 and 6 months.

## Rules (identical in both parts)

- **Universe:** the 565 stocks in `src/service/stock_list.py` that file 10-K/10-Q reports. A stock needs a cheapness score; "can't assess" stocks are left out.
- **Score:** the cheapness score exactly as the live agent computes it. Each valuation yield is ranked against the stock's own month-ends over up to ten years (at least 36 needed) and against its sector peers on that date. The score is the average of those percentiles. The historical test calls the same code as the live agent.
- **Long basket:** the 30 stocks with the highest score. **Short basket:** the 30 with the lowest score. Equal weights.
- **Size:** dollar-neutral, with $100,000 long and $100,000 short per $100,000 of capital. Return = long return − short return − costs.
- **Timing:** the scores use prices and filings up to the close of the formation day. Trades happen at the close of the **next** session, so the test never trades on a close it has already used.
- **Costs:** 0.10% commission plus 0.02% slippage on every trade (the platform defaults), and 0.5% a year to borrow the shorted stocks.
- **Historical rebalancing:** monthly, at the first session after each month-end. Forward baskets are held unchanged for six months.
- **Benchmarks:** SPY for the long side alone, and zero for the long-short spread.

## What counts as working (historical test, 2012–2026)

**Primary:** the long-short return after costs is positive, with a t-statistic of at least 2 on the monthly returns. Both conditions are needed.

**Secondary (reported, not part of the verdict):**
- The long basket alone against SPY: annual return, Sharpe ratio and worst fall.
- A breakdown by year, and the periods before and after 2021. Value investing did badly from 2012 to 2020 and recovered in 2021–2022.
- Five buckets (quintiles) from cheapest to most expensive. A real signal should rise steadily across them, not only at the two ends.
- Turnover and total costs.

**Forward baskets:** reported at 1, 3 and 6 months. **Six months can't prove or disprove anything**, because one bad quarter for value stocks would swamp the signal. They're tracked to check that live behaviour matches the historical test, not to judge the score.

## Known biases (written down now so they can't be explained away later)

- **Survivorship:** the universe is *today's* index members. Companies that failed or fell out of the index between 2012 and 2026 are missing. This mostly flatters long baskets, because cheap stocks that went bust aren't there. The test will look better than reality.
- **Short-side reality:** hard-to-borrow stocks cost far more than 0.5% a year, and some can't be shorted at all. The test ignores this.
- **Data coverage:** EDGAR's tagged figures start in 2009, so in 2012 a stock has only about three years of its own history. Early scores lean on the sector comparison.

## Prediction (made before running)

The long-short spread from 2012 to 2026 is roughly flat or slightly negative, with a t-statistic well below 2. Cheap stocks lagged badly through 2020. The long basket alone trails SPY. If there's any signal, it shows up in 2021–2022.

## Result (added 2026-12-09, after the run)

The historical test **fails**: the long-short return is −1.6% a year with a t-statistic of −0.03. The five buckets show no pattern from expensive to cheap. Full report: `valuation_long_short.report.md` (monthly data in `.months.csv`). The forward baskets were formed from the 8 December verdicts (basket 1) before this result was seen.

## Amendments

None.
