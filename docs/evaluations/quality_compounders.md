# Pre-registration: Quality Compounders, a Buffett and Munger style strategy

Written on 2026-12-26, **before the strategy was built or run.** It fixes the companies, the rules, the test and its pass marks.

**Status:** rules agreed on 2026-12-26 and fixed from then on, before anything was built. **Tested the same day: it fails all five pass marks.** Results are at the end.

## The question

Does it pay to buy very good businesses at a fair price and keep them for years, compared with simply holding the same kind of large companies?

## The principles, and how each becomes a rule

Berkshire Hathaway published what it looks for in a company it buys: consistent earning power, good returns on equity with little or no debt, a simple business, and no turnarounds ([1996](https://berkshirehathaway.com/1996ar/acq.html), [2001](https://www.berkshirehathaway.com/2001ar/acq.html)).

| Principle | Rule here |
|---|---|
| Consistent earning power | A profit and positive free cash flow in all of the last five years |
| Good returns, little debt | High return on capital for five years; net debt at most two years' operating profit |
| A lasting advantage (a "moat") | Profit margin has held up; operating profit is higher than four years ago |
| A wonderful company at a fair price | Not among the expensive ones; then ranked on quality **and** price |
| No turnarounds | A bad year in the last five rules a company out |
| Hold for years, let winners run | Sold only if the business gets worse or the price becomes extreme |

**What a rule cannot copy:** their judgement of managers and products, whole companies bought privately, deals on special terms, and cheap borrowing from insurance. A study of Berkshire's record, [Buffett's Alpha](https://www.nber.org/papers/w19681), finds that it is largely explained by owning cheap, safe, high-quality shares with about 1.7 times borrowing. **We borrow nothing**, so even a perfect copy would earn less than he did.

## Why this is not Quality Value again

[Quality Value](four_strategies_2026_12.md) failed: 1.5% a year behind its control. It bought the **cheapest** companies that passed a light quality test, and replaced a third of them every month. This one puts **quality first**, asks for five years of it, uses price only to avoid overpaying, and rarely trades.

**Looked at before writing this:** Quality Value's and the other valuation tests' results, on these same companies and years. I also know that large, profitable technology companies did very well in this period, which should help. To set the thresholds I counted how many companies would pass each year, **without looking at any returns.**

## The companies

Today's S&P 500 members with five annual reports filed with the SEC, except Berkshire Hathaway itself.

**The main weakness:** companies that failed or left the index are missing. That flatters every basket. It may help the control more than this strategy, because the weak companies still in the list are the ones that recovered. The control and the random portfolios below hold the same list, which removes part of the problem, not all.

**Gaps in the data:** a company is left out while a figure it needs is missing. That removes a fifth to two fifths of the list, more in the early years. All figures are as first reported and used only after their filing date.

## Quality: all five must hold, on the last five annual reports

1. **Returns:** after-tax return on capital averages at least 15% and is never below 8%.
2. **Debt:** net debt is at most 2 times the latest operating profit.
3. **Earnings:** net income and free cash flow are positive in every year.
4. **Margin:** the latest operating margin is at least 80% of its five-year average.
5. **Growth:** operating profit is higher than four years earlier.

**Banks and insurers** are judged on return on equity instead (average at least 12%, never below 6%), a profit every year, and higher net income than four years earlier. Debt is their business, so rule 2 does not apply.

**Details:** after-tax means 21% tax. Return on capital is capped at 100% a year. A company with more cash than debt and equity together counts as 100% if it makes an operating profit.

## Price

- **Fair:** the valuation agent's score (`valuation-v1.1`) is above 30, so the share is not "expensive".
- **Ranking of those that pass:** the average of two percentiles, five-year average return and free-cash-flow yield (for banks and insurers, earnings yield). Return is ranked within its own group, banks and insurers or the rest, as the two measures differ.

## Buying, holding and selling

Reviewed four times a year, on the last session of March, June, September and December. Orders fill at the next close.

- **Hold 20 companies**, at most 5 from one sector. Each new one gets 5% of the money, or an equal share of what is free if that is less.
- **Leave winners alone.** A holding above 15% at a review is cut back to 10%.
- **Sell only if:**
  1. the business got worse: the latest annual report shows a loss, a return below 8% (6% on equity for banks and insurers), or net debt above 4 times operating profit; or
  2. the price is extreme: a valuation score of 10 or less; or
  3. it can no longer be judged: figures missing at two reviews in a row.
- **Empty places and spare money** go into SPY.
- **Costs:** 0.10% fee and 0.02% slippage on every trade.

## The test

**2 January 2014 to 24 December 2026, 13 years.** Run once. The first choice uses what was known on 31 December 2013. Earlier than that, too few companies have five annual reports on file.

**The control:** every company that could be judged, held equally, reset at the same four reviews, with the same costs.

**The random portfolios:** 1,000 copies of this strategy in which each company bought is swapped for a random one from the same sector that could be judged that day. They buy and sell on the same days, in the same sizes. This asks whether the *choice* of companies mattered, apart from sectors, timing and letting winners run.

**It passes if all five hold, after costs:**
1. a higher Sharpe ratio than the control over the whole period;
2. the same with trading costs doubled;
3. a higher Sharpe ratio than the control in both halves (to June 2020, and after);
4. a higher Sharpe ratio than at least 95% of the random portfolios;
5. a higher Sharpe ratio **and** a smaller worst fall than SPY.

**"Promising, not proven":** 1 to 3 and 5 hold, and it beats at least 80% of the random portfolios but not 95%. This is not a pass.

**You want to beat SPY on return, so that is answered too, in one line:** its return a year against SPY's. It does not decide the verdict, because the missing failed companies could produce that gap alone.

**How small an edge could be noticed:** a portfolio like this may drift about 6% a year from the control (a guess before running). Over 13 years, that makes anything under about 3% a year hard to tell from luck. **A fail would not prove Buffett's principles wrong.**

## Reported, not part of the verdict

- Alpha, beta and its t-score against SPY; the 95% bootstrap interval of the Sharpe difference from the control.
- Monte Carlo and Kelly, as in every evaluation report.
- **Berkshire's own shares** (BRK-B) over the same years.
- Results by year; without the technology sector; and without its five best holdings, to see if a few winners made the result.
- Average time held, companies replaced a year, and every company bought, with its dates.

## Prediction (made before building)

- It beats SPY on return, by 0 to 3 points a year, mostly because failed companies are missing.
- It ends within 2 points a year of the control, with a slightly smaller worst fall.
- It beats 60 to 90% of the random portfolios, so **it does not pass rule 4.**
- About three to five companies are replaced a year, and a handful of technology companies make most of the profit.

## Afterwards

- **If it passes or is promising,** it is added to the platform as a strategy and paper traded, with its verdict shown. Three years of live results are needed before they count as evidence.
- **If it fails,** it can still be added to the library to study, labelled as failed. No setting is changed to rescue it.

## What this cannot show

The companies and years have been used in earlier tests here, and more than 40 strategies have been tried, so one good result can be luck. The thresholds are my reading of their principles, not numbers they published. Only live paper trading from now on is a clean test.

This is research on past data, not investment advice.

## Amendments

1. **2026-12-26, before any result was seen:** details the rules left open.
   - The first review is 31 December 2013, the last 30 September 2026. December 2026 has not ended, so it has no review.
   - "Figures missing" (selling reason 3) means the latest annual report lacks a figure it is judged on, or is more than 500 days old. A missing valuation score is not a reason to sell, but a company without one is not bought.
   - A company must have a price on the review day to be judged.
   - A random portfolio follows the same sizing rule, using its own weights: its own winners are cut back above 15%. It never holds a company twice.
   - "Without the technology sector" leaves it out of the control too. "Without its five best holdings" runs the strategy again with the five most profitable ones barred.
   - Sharpe ratios use daily returns above the Treasury bill rate. The halves split after 30 June 2020.
   - The dollar profit of a holding is measured on the growing portfolio, so later gains count for more.
2. **2026-12-26, before any result was seen:** two price errors corrected. Every S&P 500 company's prices were scanned for days when dividends or splits were applied wrongly. On 5 July 2016 Yahoo's adjusted price counts Danaher's Fortive spin-off twice, a false gain of 61% (really +3.6%). On 18 August 2015 it has Ventas's spin-off ratio upside down, a false loss of 24% (really about 0%). The strategy, the control and the random portfolios all use the corrected prices.

## Results (2026-12-26)

Code: `src/service/quality_compounders.py`, `scripts/quality_compounders_test.py`. The test was run once.

**It fails all five pass marks.** 2 January 2014 to 24 December 2026, after costs:

| | A year | Sharpe | To June 2020 | After | Double costs | Worst fall | Alpha (t) | Beta |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Quality Compounders** | **13.0%** | **0.67** | 0.64 | 0.72 | 0.67 | **-38.5%** | +0.4% (0.2) | 0.95 |
| Control: all judged companies, equally | 16.9% | 0.86 | 0.77 | 0.96 | 0.85 | -37.4% | +3.4% (2.3) | 0.98 |
| SPY | 13.3% | 0.70 | 0.61 | 0.79 | – | -33.7% | – | 1.00 |
| Berkshire's own shares | 13.2% | 0.66 | 0.38 | 0.98 | – | -29.6% | +2.8% (0.8) | 0.78 |

- **Did it beat SPY on return? No:** 13.0% a year against 13.3%.
- **Did the choice of companies matter? It hurt.** It beat 10% of the 1,000 random portfolios on Sharpe ratio (their median 0.77) and 5% on return (median 16.2% a year).
- **How sure is that?** Not fully. It trailed the control by 3.4 points a year on average (t -1.8), and the 95% interval of the Sharpe difference is -0.41 to +0.02. It shows no sign of an edge; it does not prove the rules pick badly.
- **The control's lead over SPY is not skill.** The list leaves out companies that failed or left the index.

### Also reported

| Year | Strategy | Control | SPY | Berkshire |
|---|---:|---:|---:|---:|
| 2014 | 16.6% | 20.1% | 14.4% | 27.6% |
| 2015 | 0.6% | 3.7% | 1.2% | -12.1% |
| 2016 | 16.0% | 20.0% | 12.0% | 23.4% |
| 2017 | 27.7% | 28.0% | 21.7% | 21.6% |
| 2018 | -1.5% | -1.8% | -4.6% | 3.0% |
| 2019 | 27.3% | 35.4% | 31.2% | 10.9% |
| 2020 | 17.4% | 22.1% | 18.3% | 2.4% |
| 2021 | 31.3% | 30.5% | 28.7% | 29.0% |
| 2022 | -11.5% | -10.7% | -18.2% | 3.3% |
| 2023 | 17.3% | 22.6% | 26.2% | 15.5% |
| 2024 | 12.3% | 21.4% | 24.9% | 27.1% |
| 2025 | 5.9% | 17.4% | 17.7% | 10.9% |
| 2026 | 17.2% | 19.0% | 9.8% | 16.9% |

- **It did hold for years:** 8.4 years on average, 0.8 companies sold a year, 8% of the portfolio traded a year. Costs were not the problem.
- **A few winners:** Apple made 20% of the profit and Microsoft 14%. Without its five best (Apple, Microsoft, NetApp, UnitedHealth, Arch Capital) it makes 12.7% a year, Sharpe 0.62.
- **Without technology:** 11.7% a year, Sharpe 0.62, against 15.0% and 0.78 for the control.
- **Kelly,** cautious size: strategy 44%, control 90%, SPY 57%, Berkshire 45%.
- **Monte Carlo, 5 years:** chance of a 20% fall 62%, the same as SPY; chance of a loss 4%, the same as SPY.

**Companies held.** From December 2013 to now: AAPL, ACGL, ACN, AFL, CHRW, FFIV, GL, HUM, MSFT, NTAP, PM, TROW, UNH. Sold: PKG (Mar 2014), CF (Mar 2016), MCK (Jun 2018), CAH (Jun to Sep 2018), BA (Mar 2014 to Mar 2020), MO (Mar 2020), TPR (Sep 2020), LVS (Sep 2018 to Mar 2021), BEN (Dec 2024), LYB (Mar 2016 to Mar 2026), OMC (Mar 2026). Bought later and still held: BBY and CMI (Mar 2020), LOW (Sep 2020), VZ (Mar 2021), IBKR (Dec 2024), DPZ and DVA (Mar 2026).

### The predictions

| Predicted | Happened |
|---|---|
| Beats SPY by 0 to 3 points a year | **Wrong:** 0.3 behind |
| Within 2 points a year of the control | **Wrong:** 3.9 behind |
| A slightly smaller worst fall than the control | **Wrong:** slightly larger |
| Beats 60 to 90% of random portfolios | **Wrong:** 10% |
| Does not pass rule 4 | Right |
| Three to five companies replaced a year | **Wrong:** under one |
| A handful of technology companies make most of the profit | Right, just: five made 51% |

### Check

A separate recalculation, sharing no code with the strategy, chose the same companies at all 52 reviews and gave the same figures for the strategy and the control.

**The Danaher and Ventas price errors (Amendment 2) were also in version four's and Quality Value's data.** Both were corrected and rerun later the same day: neither verdict changes. The correction now lives in the price loader (`src/service/market_data.py`), and this test gives identical figures with it. The valuation and overextended-stock tests cover the same years and have not been rerun.

### What follows

- **Nothing is changed to rescue it.** It is not added to the paper portfolios.
- **What it does show:** a list of good businesses at fair prices, chosen by rule from published accounts, was not enough in these years. Because it rarely trades, 13 years is close to a single bet on the 20 companies chosen in 2013.
- **What it does not show:** that Buffett and Munger were wrong. Their judgement, private deals and borrowing were left out, and Berkshire's own shares only matched SPY in these years.

