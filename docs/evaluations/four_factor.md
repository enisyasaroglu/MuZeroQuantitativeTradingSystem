# Pre-registration: Four Factor, a bank and big-fund style strategy

Written on 2026-12-26, **before the strategy was built or run.** It fixes the companies, the rules, the test and its pass marks.

**Status:** rules agreed on 2026-12-26 and fixed from then on, before anything was built. **Tested the same day: it fails all five pass marks.** Results are at the end.

## The question

Banks and fund managers sell funds that score every company on a few simple qualities at once, and hold the best in each industry. Does that beat simply holding all the same companies?

## Where the rules come from

| | Goldman Sachs [ActiveBeta](https://www.solactive.com/wp-content/uploads/2021/06/Goldman-Sachs-ActiveBeta-Index-Methodology-20210524.pdf) | JP Morgan [Diversified Factor](https://www.lseg.com/content/dam/ftse-russell/en_us/documents/ground-rules/jp-morgan-diversified-factor-us-equity-index-series-ground-rules.pdf) | **Here** |
|---|---|---|---|
| Factors | Value, momentum, quality, low volatility | Value, momentum, quality (which includes low volatility) | **Value, momentum, quality, low risk** |
| Combined | Equally | Equally | **Equally** |
| Value | Book, sales and free cash flow to price | Earnings, book, free cash flow and dividends to price | **Earnings, free cash flow and book to price** |
| Momentum | 11 months, skipping the last one, adjusted for risk | 12-month return divided by its volatility | **11 months, skipping the last one, divided by volatility** |
| Quality | Gross profit to assets | Ten measures of profit, debt and accounts | **Return on capital** |
| Low risk | 12-month volatility | Two-year volatility | **12-month volatility** |
| Compared with | The whole market, with industry limits | Its own industry | **Its own sector** |
| Reviewed | Quarterly | Quarterly | **Quarterly** |

BlackRock's multifactor funds use the same idea: [MSCI's index family](https://www.msci.com/eqb/methodology/meth_docs/MSCI_Diversified_Multiple_Factor_Indexes_Methodology_May2018.pdf) targets value, momentum, quality and smaller companies.

**What is simplified:** both banks start from market weights or weight industries by risk. Here every company held gets the same weight, so the test is only about *choosing*. Gross profit is not in our data.

**What is not here:** HSBC's methods, which I did not find or read, and Renaissance's, which are secret and depend on very fast trading.

## Looked at before writing this

- **Value alone** showed no pattern here ([long and short](valuation_long_short.md)). **Value with quality** failed twice: [Quality Value](four_strategies_2026_12.md) and [Quality Compounders](quality_compounders.md).
- **Value with momentum:** the buying side of [version four's](muzero_v4.md) plain rule made 9.2% a year above cash, the same as its control (9.0%), with far more trading.
- **Low risk** among single companies has not been tested here.
- **The real funds:** a search summary of Morningstar's articles says most multifactor funds lagged comparable indexes in the years studied. I could not open the articles to confirm it, so the test measures three real funds directly.
- To check the rules can be followed, I counted companies and replacements each quarter, **without looking at any returns.** The four scores overlap little: value and momentum tend to disagree (correlation about -0.2), the others are close to unrelated to value.

So the parts have mostly failed alone. What is new is all four together, the low-risk part, and comparing companies only within their own sector.

## The companies

Today's S&P 500 members with every figure below on the review day: 288 at the first review, 411 at the end of 2025.

**The main weakness:** companies that failed or left the index are missing, which flatters every basket. The control and the random portfolios use the same list, which removes part of the problem, not all.

## The score

On each review day, from filings public by then and prices up to that close. Each measure is turned into a percentile **within the company's sector**.

1. **Value:** the average percentile of earnings yield, free-cash-flow yield and book-to-price. Banks and insurers: earnings yield and book-to-price.
2. **Momentum:** the return from 12 months ago to one month ago, divided by daily volatility over the past 12 months.
3. **Quality:** after-tax return on capital over the last twelve months, at most 100%. A company with more cash than debt and equity together counts as 100% if it makes an operating profit, and as -100% if not. Banks and insurers: return on equity.
4. **Low risk:** the lowest daily volatility over the past 12 months.

Each of the four is ranked again within the sector, so each counts the same. **The score is their plain average.** A company missing any figure is left out.

## Buying, holding and selling

Reviewed on the last session of March, June, September and December. Orders fill at the next close.

- **Hold the best fifth of each sector:** the sector's number of ranked companies divided by five, rounded, at least one. That is 57 to 83 companies.
- **Keep before swapping:** a company already held stays while it is in its sector's best two fifths. This avoids trading on small changes in rank; about 14% of the companies are replaced at each review.
- **Every company gets the same weight,** reset at each review. Always fully invested, no borrowing, no short selling.
- **Costs:** 0.10% fee and 0.02% slippage on every trade.

## The test

**3 January 2012 to 24 December 2026, 15 years.** Run once. The first choice uses what was known on 30 December 2011. Prices include the two corrections made on 2026-12-26 (Danaher and Ventas).

**The control:** every company that could be ranked, held equally, reset at the same reviews, with the same costs.

**The random portfolios:** 1,000 copies in which each company bought is swapped for a random ranked one from the same sector. They buy and sell on the same days. If a stand-in can no longer be ranked, it is kept until the company it stands for is sold.

**It passes if all five hold, after costs:**
1. a higher Sharpe ratio than the control over the whole period;
2. the same with trading costs doubled;
3. a higher Sharpe ratio than the control in both halves (to June 2019, and after);
4. a higher Sharpe ratio than at least 95% of the random portfolios;
5. a higher Sharpe ratio **and** a smaller worst fall than SPY.

**"Promising, not proven":** 1 to 3 and 5 hold, and it beats at least 80% of the random portfolios but not 95%. This is not a pass.

**Did it beat SPY on return?** Answered in one line, but it does not decide the verdict, because the missing failed companies could produce that gap alone.

**How small an edge could be noticed:** a portfolio of this size may drift about 3% a year from the control (a guess before running). Over 15 years, that makes anything under about 1.5% a year hard to tell from luck. That is a sharper test than Quality Compounders, which held only 20 companies.

## Reported, not part of the verdict

- **Each factor alone,** with the same rules: which part helps, and whether combining them beats the parts. No version is chosen from this.
- **The real funds** since each began: Goldman Sachs (GSLC), JP Morgan (JPUS) and BlackRock (LRGF) against SPY. These are what people really earned, with no missing companies, so they check whether our result is believable.
- Alpha, beta and its t-score against SPY; the 95% bootstrap interval of the Sharpe difference from the control.
- Monte Carlo and Kelly, as in every evaluation report.
- Results by year, and how much is traded.

## Prediction (made before building)

- It beats SPY on return, mostly because failed companies are missing.
- It ends within 1.5 points a year of the control, **more likely below it than above.**
- Its volatility and worst fall are slightly smaller than the control's, thanks to the low-risk part, so its Sharpe ratio is within 0.05 of the control's.
- It beats 40 to 85% of the random portfolios, so **it does not pass rule 4.**
- Low risk alone has the smallest worst fall; value alone has the lowest return.
- At least two of the three real funds earned less than SPY.

## Afterwards

- **If it passes or is promising,** it is added to the platform as a strategy and paper traded, with its verdict shown. Three years of live results are needed before they count as evidence.
- **If it fails,** no setting, weight or factor is changed to rescue it. The best single factor is not promoted in its place.

## What this cannot show

The companies and years have been used in earlier tests here, and more than 40 strategies have been tried, so one good result can be luck. Factors like these were also found in older data by many researchers, so they may already be priced in. Only live paper trading from now on is a clean test.

This is research on past data, not investment advice.

## Amendments

1. **2026-12-26, before any result was seen:** details the rules left open.
   - The last review is 30 September 2026. December 2026 has not ended, so it has no review.
   - "The best two fifths" of a sector means twice its number of places. If more held companies than places are still in it, the best of them stay.
   - Return on capital is limited to between -100% and 100%. A bank or insurer with no equity or negative equity is left out.
   - A company held that can no longer be ranked is sold at that review.
   - A company needs a full year of prices. Twelve months is 252 trading days, one month is 21.
   - Sharpe ratios use daily returns above the Treasury bill rate.
2. **2026-12-26, after the first run:** a small bug fixed. Companies with exactly the same value score were being separated by rounding noise instead of counting as equal. A separate recalculation found it. The test was run again with the fix: the Sharpe ratio moves from 0.902 to 0.901 and the share of random portfolios beaten from 8.9% to 6.7%. The results below are from the corrected run. The verdict is the same in both.

## Results (2026-12-26)

Code: `src/service/four_factor.py`, `scripts/four_factor_test.py`.

**It fails all five pass marks.** 3 January 2012 to 24 December 2026, after costs:

| | A year | Volatility | Sharpe | To June 2019 | After | Double costs | Worst fall | Alpha (t) | Beta |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Four Factor** | **15.2%** | 15.0% | **0.90** | 1.35 | 0.63 | 0.89 | **-36.1%** | +2.6% (1.6) | 0.83 |
| Control: all ranked companies, equally | 18.7% | 17.1% | 0.99 | 1.39 | 0.76 | 0.98 | -36.8% | +3.9% (3.0) | 0.98 |
| SPY | 14.4% | 16.6% | 0.79 | 1.04 | 0.66 | – | -33.7% | – | 1.00 |

- **Did it beat SPY on return? Yes, by 0.8 points a year, but that is not evidence.** Holding every company on the same list beat SPY by 4.3 points without choosing anything, because the list leaves out companies that failed or left the index.
- **Did the choice of companies matter? It hurt.** It beat 6.7% of the 1,000 random portfolios on Sharpe ratio (their median 0.96) and none of them on return (median 18.2% a year).
- **How sure is that?** It trailed the control by 3.3 points a year on average (t -2.5). Part of that is simply taking less risk. The 95% interval of the Sharpe difference is -0.23 to +0.08, so on risk-adjusted terms it could still be luck.
- **Mark 5** fails on the worst fall only: the Sharpe ratio is above SPY's, the fall is deeper.

### The banks' real funds

These hold no hindsight: companies that later failed were in them.

| Fund | Since | A year | SPY | Sharpe | SPY | Worst fall | SPY |
|---|---|---:|---:|---:|---:|---:|---:|
| Goldman Sachs (GSLC) | Sep 2015 | 13.4% | 14.4% | 0.68 | 0.72 | -33.7% | -33.7% |
| JP Morgan (JPUS) | Sep 2015 | 11.7% | 14.7% | 0.62 | 0.73 | -38.7% | -33.7% |
| BlackRock (LRGF) | Apr 2015 | 11.9% | 13.4% | 0.59 | 0.67 | -36.0% | -33.7% |

**All three earned less than SPY, with a lower Sharpe ratio.** This agrees with our test.

### Each factor alone

| | A year | Sharpe | Worst fall |
|---|---:|---:|---:|
| Value | 17.4% | 0.87 | -41.3% |
| Momentum | 20.6% | 1.05 | -35.4% |
| Quality | 17.9% | 0.98 | -34.6% |
| Low risk | 13.7% | 0.85 | -36.5% |
| Control | 18.7% | 0.99 | -36.8% |

**Momentum was the only one above the control. It is not promoted,** as the rules say: it is the best of four looked at afterwards, and it was not compared with random portfolios. Combining did not help: the mix is below the control, and low risk gave up the most return.

### Also reported

| Year | Four Factor | Control | SPY |
|---|---:|---:|---:|
| 2012 | 14.8% | 21.9% | 14.0% |
| 2013 | 31.6% | 41.7% | 32.3% |
| 2014 | 21.3% | 19.2% | 13.5% |
| 2015 | 6.1% | 3.3% | 1.2% |
| 2016 | 13.4% | 19.6% | 12.0% |
| 2017 | 26.7% | 27.7% | 21.7% |
| 2018 | -3.5% | -1.9% | -4.6% |
| 2019 | 30.6% | 34.4% | 31.2% |
| 2020 | 5.9% | 22.6% | 18.3% |
| 2021 | 28.6% | 30.7% | 28.7% |
| 2022 | -7.5% | -11.7% | -18.2% |
| 2023 | 12.5% | 24.3% | 26.2% |
| 2024 | 21.0% | 22.1% | 24.9% |
| 2025 | 13.6% | 17.8% | 17.7% |
| 2026 | 20.3% | 19.0% | 9.8% |

- **It missed the rebounds:** its largest gaps to the control are 2020 (-16.7 points) and 2023 (-11.8). It did better in weak years, 2015 and 2022.
- **Trading:** 134% of the portfolio a year (control 53%), 14% of companies replaced at each review. Costs explain little.
- **Kelly,** cautious size: strategy 100%, control 100%, SPY 88%.
- **Monte Carlo, 5 years:** chance of a 20% fall 42%, control 51%, SPY 54%. Chance of a loss 2%, 1% and 3%.

### The predictions

| Predicted | Happened |
|---|---|
| Beats SPY on return, mostly from missing failed companies | Right |
| Within 1.5 points a year of the control | **Wrong:** 3.5 behind |
| Slightly smaller volatility and worst fall than the control | Right |
| Sharpe ratio within 0.05 of the control's | **Wrong:** 0.08 below |
| Beats 40 to 85% of random portfolios | **Wrong:** 6.7% |
| Does not pass rule 4 | Right |
| Low risk alone has the smallest worst fall | **Wrong:** quality does |
| Value alone has the lowest return | **Wrong:** low risk does |
| At least two of the three real funds earned less than SPY | Right: all three |

### Check

A separate recalculation, with its own measuring, choosing and trading code and an earlier price download, chose the same companies at all 60 reviews and gave the same figures. Both use the platform's code for reading company filings.

### What follows

- **Nothing is changed to rescue it.** It is not added to the paper portfolios.
- **Choosing large US companies by published recipes has now failed three times here** (Quality Value, Quality Compounders, Four Factor), and the banks' own funds lagged SPY too.
- **What it did do** is lower the ups and downs. [Steady Core](steady_core.md) did that with a much smaller worst fall (about -19% in the same years) and a Sharpe ratio of 0.85, using index funds only, so its figure is not flattered by missing failed companies as the 0.90 here is.
