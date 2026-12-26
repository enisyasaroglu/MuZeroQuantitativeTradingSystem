# Pre-registration: Quality Compounders, a Buffett and Munger style strategy

Written on 2026-12-26, **before the strategy was built or run.** It fixes the companies, the rules, the test and its pass marks.

**Status:** agreed on 2026-12-26 and fixed from then on. Nothing had been built.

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

None.
