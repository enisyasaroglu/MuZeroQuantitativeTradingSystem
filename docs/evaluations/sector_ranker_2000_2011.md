# Pre-registration: Sector Ranker on 2000–2011

Written on 2026-12-19, **before this test was run.** It fixes the rule, the data, the period and the pass mark. Any change after a run goes under Amendments and counts as another trial.

**Status:** run on 2026-12-19. The verdict is under Results.

## The question

Sector Ranker nearly matched SPY in 2020–2026 and made money in 2022. Does the same rule work in a period it hasn't been tried on, and does its ranking add anything over holding all nine sectors?

## The rule (exactly as the portfolio runs it)

- **Assets:** the nine original sector funds (XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY).
- **On the first session of each month:** leave out funds below their 200-day average; rank the rest by their return over the past 252 trading days, skipping the latest 21; hold the top 3 at one third each. An empty place stays in cash.
- Strategy `stock_ranker` with `k` 3 and every other setting at its default.

## What we already know (disclosed so it can't bias the result)

- This rule in 2020–2026: +142% against +149% for SPY, Sharpe ratio 0.60 against 0.61. That is why it was chosen for this test.
- A similar rule (6-month momentum, no 200-day rule) failed in 2012–2026: Sharpe 0.51 against SPY's 0.79.
- From May 2000 to December 2011, SPY's Sharpe ratio was 0.03 with a worst fall of −55.2%, and equal weight of the nine sectors had 0.18 and −53.2%. The bar set by SPY is therefore low, which is why the sectors are also a benchmark here.
- Published studies found sector momentum and 200-day rules worked in these years, so the period isn't unseen by the world, only by this project.

## Conditions

- **Period:** 1 February 2000 to 30 December 2011. The funds started on 22 December 1998 and the rule needs 253 trading days of history.
- **Costs and fills:** fee 0.10% and slippage 0.02% of each trade; orders filled at the next day's close; cash earns the 3-month T-bill rate; $100,000.
- **Risk rules:** none, as in the other tests. The portfolio itself also has a 4% daily-loss freeze, so a second run with it on is reported, but doesn't decide the verdict.
- **Compared with:** SPY, and equal weight of the nine sectors, rebalanced monthly.

## What counts as working

**Primary. Against both SPY and equal weight of the nine sectors,** Sector Ranker must have a higher Sharpe ratio and a smaller worst fall, and all four must still hold with costs doubled.

**Strong evidence:** its monthly returns minus equal weight's are positive with a t-statistic of at least 2.

**Reported, not part of the verdict:** results by year, 2000–2002 and 2008, costs, time in cash, and the run with the daily-loss freeze.

## Prediction (made before running)

It **passes** the primary test, mostly because the 200-day rule keeps it out of much of 2001–2002 and 2008: a Sharpe ratio of about 0.3–0.5 and a worst fall of −20% to −35%. It doesn't reach strong evidence. A pass would say more about the 200-day rule than about the ranking.

## If it passes

It stays on paper unchanged until at least June 2027. Adding it to Steady Core would need its own test. Together with 2012–2026, where a similar rule failed, one pass is mixed evidence, not proof.

## If it fails

The result is written plainly and no variation is tried to rescue it.

## Amendments

1. **2026-12-19, found after the run:** the platform doesn't follow the written rule exactly. When a monthly portfolio is entirely in cash, it checks again every day and buys as soon as a fund qualifies, instead of waiting for the first session of the next month. That happened on 9 days. The live portfolio behaves the same way. The rule as written was therefore also calculated separately, without the platform's trading code. Both versions are reported, and both give the same verdict.

## Results (added 2026-12-19, after the run)

**The test fails.** Sector Ranker beat SPY, and at normal costs it narrowly beat holding all nine sectors, with a much smaller worst fall. With costs doubled its Sharpe ratio fell below equal weight's, and the pass mark required it to stay above.

| Feb 2000 – Dec 2011, after costs | Per year | Volatility | Sharpe | Worst fall | Sharpe at 2× costs |
|---|---:|---:|---:|---:|---:|
| Sector Ranker, as the platform trades it | +4.1% | 16.0% | 0.19 | −32.2% | **0.14** |
| Sector Ranker, rule as written | +4.4% | – | 0.21 | −28.6% | **0.16** |
| Equal weight of the nine sectors | +4.0% | 20.6% | 0.18 | −53.3% | 0.18 |
| SPY | +0.8% | 22.0% | 0.05 | −55.2% | – |

**Strong evidence: no.** For the rule as written, monthly returns minus equal weight's averaged −0.1 points a year (t −0.03). Against SPY: +2.9 points (t 0.76).

**By year:** it protected money in 2008 (−15.9%, SPY −39.6%) but barely in 2000–2002 (−2.9%, −9.5%, −15.5%, against −5.1%, −11.7%, −21.3% for SPY), and lagged in the recoveries of 2003, 2006, 2009 and 2010. It was entirely in cash in 16 of 143 months. The 4% daily-loss freeze made no difference in this period.

**An extra look, not planned in advance:** holding every sector above its 200-day average, with no ranking, made +5.6% a year with a Sharpe ratio of 0.36 and a worst fall of −16.0%. In this period the ranking made the 200-day rule worse. This was seen after the fact, so it is an idea for a test, not a result.

**Predictions, checked:** passes: **wrong**. Sharpe ratio 0.3–0.5: **wrong** (0.19). Worst fall −20% to −35%: **right**. No strong evidence: **right**. The 200-day rule does more than the ranking: **right**.

**What this says:** three periods now point the same way. A similar rule failed in 2012–2026, this rule matched SPY in 2020–2026, and it failed here. The smaller falls come from the 200-day rule, not from picking the strongest sectors. The portfolio keeps running unchanged on paper; no variation is tried to rescue it.

This is research on past data, not investment advice.
