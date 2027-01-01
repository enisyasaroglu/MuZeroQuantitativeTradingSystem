# Pre-registration: short the overextended, hedged with SPY

Written on 2026-12-16, **before** the test was built or run. It fixes the rules, the data and the test of success in advance, so the result can't be steered by looking at it. Any change after a run goes under Amendments at the end, with its reason, and counts as another trial.

**Status:** run on 2026-12-17. The verdict is under [Results](#results); the plan above was fixed before the test was built or run.

## Where the idea comes from

The "Jön Traderlar" signal group (run by @hirozaki2020) mostly shorts crypto coins after sharp run-ups, at 10× to 125× leverage. Its rules aren't published, and its record isn't an account balance, so it can't be copied or checked. What can be tested is the idea its trades share: **assets that have run up too far, and are expensive, fall back.** This test asks that question of US stocks, without leverage and with the costs of shorting.

## What we already know (disclosed so it can't bias the result)

- **Expensive alone didn't work.** In the [valuation long-short test](valuation_long_short.md) (same stocks, 2012–2026), the 30 most expensive stocks each month rose +16.7% a year, close to SPY. Shorting them would have lost money.
- **Strong run-ups usually continue, at least for months.** Stocks well above their 200-day average are mostly momentum winners, and momentum has been one of the most persistent findings in stock returns. Short-term reversal exists, but over about a month and mostly in small stocks. This test combines a run-up with expensiveness to see whether the two together behave differently.
- The platform's portfolios have never shorted anything; no setting below was chosen by looking at short results.

## The question

Do the US stocks that are **both** the most stretched above their 200-day average **and** among the most expensive on the valuation score do worse than the market over the following month, enough to pay for shorting them?

## Rules

- **Universe:** the stocks in `src/service/stock_list.py` that have a cheapness score from the valuation agent (`valuation-v1.1`), as in the valuation test.
- **Two measures, each from data up to the formation day only:**
  - **Stretch:** today's price ÷ its 200-day average − 1, on prices adjusted for dividends and splits.
  - **Expensiveness:** the valuation agent's cheapness score, reversed (lowest score = most expensive), computed exactly as in the valuation test.
- **Overpricing score:** the average of the stock's percentile rank on stretch and its percentile rank on expensiveness, among all scored stocks that day. Only stocks **above** their 200-day average can be shorted.
- **Short basket:** the 30 stocks with the highest overpricing score, equal weights (about 3.3% each).
- **Hedge (primary):** long SPY in proportion to the basket's beta (its sensitivity to SPY), measured on the previous 252 days of daily returns and capped between 0.5 and 2.0. This takes out the market's own movement, so what's left is whether these stocks did worse than their market risk explains.
- **Return per month** = SPY hedge return − short basket return − trading costs − borrowing fee, per $100,000 of capital, with $100,000 short.
- **Squeeze stop:** if a shorted stock closes 30% or more above its entry price, it's bought back at the next session's close and that slot stays in cash until the next rebalance. A real short squeeze can gap far past any stop; this only limits the damage within the test.
- **Timing:** scores use closes up to the formation day (each month-end). Trades happen at the close of the **next** session, so the test never trades on a close it has already used. Rebuilt monthly.
- **Costs:** 0.10% commission plus 0.02% slippage on every trade (the platform defaults), and **2% a year to borrow** the shorted stocks. That's four times the 0.5% of the valuation test, because stocks after big run-ups are often in demand to short and cost more to borrow.
- **Period:** formations from January 2012 to November 2026, as in the valuation test.
- **No leverage:** at most $100,000 short and up to $200,000 of SPY per $100,000 of capital (the 2.0 beta cap); nothing else.

## What counts as working

**Primary:** the hedged return after costs is positive, with a t-statistic of at least 2 on the monthly returns. Both are needed.

**Secondary (reported, not part of the verdict):**
- **Dollar-neutral hedge** ($100,000 SPY against $100,000 short) instead of the beta hedge.
- **Each half of the signal alone:** stretch only, and expensiveness only. Shows which part, if any, carries a signal.
- **Without the squeeze stop**, and with borrowing at 0.5% and at 5% a year.
- **Five buckets** of the overpricing score, from least to most overpriced, without costs. A real signal should fall steadily across them, not only at the top.
- **By year**, and before and after 2021.
- **Risk of the hedged book:** worst month, worst fall, how many stops were hit, and the largest single-stock loss.
- **Turnover** and total costs.

**Multiple testing:** this is the second short test on this universe (after the valuation test). A pass with a t-statistic just above 2 is reported as weak evidence.

## Known biases (written down now so they can't be explained away later)

- **Survivorship works against the short side here.** The universe is *today's* index members. Stocks that ran up and then collapsed out of the index are missing, and they would have been profitable shorts. So the test likely understates what shorting overextended stocks earned. The direction of this bias is the opposite of the valuation test's long side.
- **Borrowing in reality:** some of these stocks can't be borrowed at all, borrow fees can jump to 20–100% a year in a squeeze, and lenders can recall shares. A flat 2% ignores this.
- **Squeezes between closes:** the stop is checked on closing prices only; real losses inside the day, or across a gap, can be much larger.
- **Early filings:** EDGAR's tagged figures start in 2009, so in 2012 the expensiveness score leans on the sector comparison.

## Prediction (made before running)

The hedged return is negative, roughly −2% to −6% a year, with a t-statistic below 2 in size. Stretched stocks are mostly momentum winners and tend to keep rising for some months, and expensiveness alone didn't help in the valuation test. Stretch alone does worst for a short seller. The squeeze stop is hit many times in 2020–2021. If anything works, it shows up in 2022, when expensive, stretched stocks fell hard.

## If it passes

A forward short basket is formed from the latest month-end and tracked on paper (not traded) at 1, 3 and 6 months, like the valuation baskets. Shorting in live paper portfolios would need changes to the trading engine, which is long-only today; that would be a separate decision.

## If it fails

The result is written plainly: "shorting overextended, expensive US stocks did not pay in 2012–2026." No variations are tried afterwards to rescue it, apart from those listed as secondary above.

## Before running: the code

A new module, `src/service/overextended_backtest.py`, reusing the valuation test's scoring (`valuation_backtest.yield_panel` and `scores_on`), plus a command `python -m src.service overextended-backtest` that writes `short_overextended.report.md` and `.report.json` next to this file. Tests check the timing (no use of the trade-day close), the beta hedge, the stop, and the costs, on made-up prices, before it runs on real data.

## Amendments

1. **2026-12-17: the first run was invalid and was rerun unchanged.** On the first run, 475 of the companies' SEC downloads failed (network errors partway through large files), so only about 74 stocks a month had both measures instead of about 300. That run's result was seen: −4.3% a year, t −2.26, also a fail. Nothing in the rules was changed. The downloader was made to retry and to use a different HTTP library that gets through this network reliably, and the command now refuses to report if more than 2% of downloads fail. Only the rerun counts.

## Results

Run on 2026-12-17 (the rerun). Full report: [short_overextended.report.md](short_overextended.report.md), monthly data in `short_overextended.months.csv`. One stock's SEC download failed; about 299 stocks a month were eligible to short.

**Verdict: fails.** The primary strategy lost **−6.3% a year** after costs (t −2.05, worst fall −70%). The shorted stocks rose +19.5% a year on average, more than SPY (+14.2%), and more than their market risk (beta 1.16) explains. The loss is large enough that it's unlikely to be luck: overextended, expensive stocks went on to do **better**, not worse.

| | Annual return | t-stat |
|---|---:|---:|
| Primary: combined, beta hedge, stop, 2% borrow | −6.3% | −2.05 |
| Stretch only | −10.4% | −2.90 |
| Expensiveness only | −3.8% | −1.35 |
| Dollar-neutral hedge | −8.5% | −2.87 |
| No squeeze stop | −6.8% | −2.13 |
| Borrow 0.5% / 5% a year | −4.9% / −9.1% | −1.53 / −3.09 |

- **Every variant lost money.** The stretch alone did worst: stocks far above their 200-day average kept rising (momentum).
- **The five buckets are flat:** the most overpriced fifth rose +18.0% a year and the least overpriced +17.0%. There is no pattern a short seller could use.
- **Only 4 of 15 years were positive:** 2014 and 2016 barely (+0.5%), 2023 (+4.4%) and 2026 so far (+9.2%). 2022, when expensive stocks fell, still lost −8.9%: the shorted stocks fell less than their high beta implied.
- **Squeezes:** the 30% stop was hit 103 times; one stock rose 100.6% against the short in a single month.

**Predictions checked.** The prediction of a loss of 2–6% a year was right in direction and slightly too mild (−6.3%). "Stretch alone does worst" was right. "If anything works, it shows up in 2022" was wrong: 2022 lost too.

**What it means.** In 2012–2026, shorting US stocks because they had run up and looked expensive lost money steadily, even hedged and before the extra costs of hard-to-borrow shares. Known bias: the universe is today's index members, which leaves out stocks that collapsed and left the index, so the real result may be somewhat less bad, but not by the 6% a year needed to break even. As pre-registered, no variations are tried to rescue it. This is research on past data, not investment advice.

This is research on past data, not investment advice.
