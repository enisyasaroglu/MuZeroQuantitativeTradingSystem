# Pre-registration: Four Factor, a bank and big-fund style strategy

Written on 2026-12-26, **before the strategy was built or run.** It fixes the companies, the rules, the test and its pass marks.

**Status:** agreed on 2026-12-26 and fixed from then on. Nothing had been built.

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

None.
