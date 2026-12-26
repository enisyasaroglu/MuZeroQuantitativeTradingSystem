# Pre-registration: Industry Swing

Written on 2026-12-26, **before the strategy was built or run.** It fixes the data, the rules, the test and its pass marks.

**Status:** agreed on 2026-12-26 and fixed from then on. Nothing had been built, and the main data had not been downloaded.

## The question

Can a rule swing between industries, buying the ones likely to rise and short selling the ones likely to fall, and beat simply holding them all? And do the short sales add anything?

## Why test it again

Picking strong sectors has failed here twice ([2000-2011](sector_ranker_2000_2011.md) and [2012-2026](beat_spy_2012_2026.md)), and short selling has lost money in every test. Those tests had only sector funds, which began in December 1998.

**What is new: about 71 years nobody here has looked at.** [Kenneth French's data library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) has daily returns for [12 US industries since July 1926](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_12_ind_port.html), made from all companies listed on the US exchanges at the time. **Companies that later failed are included,** unlike in our last three stock tests.

## Looked at before writing this

- **Sector Ranker** (12-month strength, 200-day rule) had a Sharpe ratio of 0.19 in 2000-2011 against 0.18 for all nine sectors, and failed with costs doubled. **Six-month sector momentum** had 0.51 in 2012-2026 against 0.79 for SPY.
- **The 200-day rule did more than the picking:** in 2000-2011, holding every sector above its average had a Sharpe ratio of 0.36. The test below is built so that rule cannot take credit for the picking.
- **Swing Pullback** (buying dips in sectors) failed, with about half its earnings above cash lost to costs.
- **Short selling** lost in all three tests here: [stretched stocks](short_overextended.md) (-6.3% a year), [Downtrend Short](four_strategies_2026_12.md) (-2.6% a year in 2012-2026) and [version four's](muzero_v4.md) short side (-3.4% a year above cash).
- **Published research** found that strong industries kept rising over the following months ([Moskowitz and Grinblatt, 1999](https://econpapers.repec.org/RePEc:bla:jfinan:v:54:y:1999:i:4:p:1249-1290)). Their data covers July 1963 to July 1995. Later studies disagree on whether it survives trading costs. So 1963-1998 is unseen by this project, but not by the world.
- I counted how often the rule trades on the nine sector funds, **without looking at any profit.** Keeping an industry while it is in the best five, instead of the best three, more than halves the trading, to about nine times the portfolio's value a year. An industry is then held for about ten weeks.

## The rules

Checked on the last session of every week. Orders fill at the next session's close.

**Strength score:** the average of three rankings of the industries, by their return over the past **1, 6 and 12 months** (21, 126 and 252 trading days). Using all three avoids choosing the one that worked best.

**Buy: likely to rise**
- The three strongest industries, each only if it is above its 200-day average, with one third of the money each.
- Kept while it is among the five strongest and above its 200-day average.

**Sell short: likely to fall**
- The three weakest industries, each only if it is below its 200-day average, at one sixth of the money each.
- Kept while it is among the five weakest and below its 200-day average.
- Shorts are half the size of the purchases, because a short sale can lose more than was put in.

**Both**
- Empty places stay in cash, which earns the Treasury bill rate. Money from short sales earns nothing.
- Each place is set back to its size when anything is bought or sold, and otherwise left alone.
- **Costs:** 0.10% fee and 0.02% slippage on every trade, and 0.5% a year to borrow what is sold short.

**Two versions are judged separately:** **Long** (purchases only) and **Long and short.**

## The test

Run once, over three periods:

| Period | Data | Why |
|---|---|---|
| **1. July 1927 to June 1963** | 12 industries | Before the published study's data. Unseen here |
| **2. July 1963 to December 1998** | 12 industries | The study's years. Unseen here |
| **3. January 2000 to 24 December 2026** | The nine original sector funds | What could really be bought. Partly seen here |

**The controls, both with the same costs:**
- **All industries,** held equally, reset each month.
- **Same timing, no picking:** every industry above its 200-day average, each with an equal share of the money, the rest in cash. Checked weekly.

**The random portfolios:** 1,000 copies in which each industry bought is swapped for a random one that is also above its 200-day average that day. They buy and sell on the same days. This asks whether the *picking* mattered.

### Long passes if all four hold

1. a higher Sharpe ratio than **both** controls in **each** of the three periods;
2. the same with trading costs doubled;
3. a higher Sharpe ratio than at least 95% of the random portfolios, over the three periods joined;
4. in period 3, a higher Sharpe ratio **and** a smaller worst fall than SPY.

### Long and short passes if Long's four marks hold for it, and also

5. a higher Sharpe ratio than Long in each period;
6. the short sales alone make money after costs over the three periods joined, with a t-statistic of at least 2.

For mark 3, its random copies swap the shorts too, for random industries below their 200-day average.

**"Promising, not proven":** marks 1, 3 and 4 hold but mark 2 does not. This is not a pass.

**How small an edge could be noticed:** three of twelve industries may drift about 8% a year from the average (a guess before running). Over 98 years that makes anything above about 1.6% a year noticeable. **This is the most sensitive test in this project so far.**

## Reported, not part of the verdict

- **Did it beat SPY on return in period 3?** In one line. In periods 1 and 2, against the whole US market from the same library.
- The short side by itself: a year above cash, by period, and in the big crashes (1929-32, 1937, 1973-74, 1987, 2000-02, 2008, 2020, 2022).
- Period 3 repeated on the 12 industries, to see whether the funds and the library agree.
- Each of the three strength measures alone. No version is chosen from this.
- Alpha and beta, bootstrap intervals, Monte Carlo, Kelly, returns by decade, and how much is traded.

## Prediction (made before building)

- **Long** beats both controls in periods 1 and 2, because industry strength is well documented there, and beats at least 95% of the random portfolios over all years joined.
- **Long fails in period 3,** below the "same timing" control, SPY or both. So it fails overall.
- **The short sales lose money** over all years joined. They make money in 1929-32 and 2008 and lose in the rebounds after.
- **Long and short** has a lower Sharpe ratio than Long in at least two of the three periods, so it fails too.

## Afterwards

- **If Long passes,** it is added to the platform and paper traded, with its verdict shown. Three years of live results are needed before they count as evidence.
- **If Long and short passes,** the paper portfolios first need a short selling feature, which would be agreed separately.
- **If either fails,** no setting is changed to rescue it. If it works only in the old years, that is written plainly: it worked once and has stopped.

## What this cannot show

- **Nobody could trade industries this cheaply before about 1999.** Real costs were far higher, so periods 1 and 2 ask whether the pattern exists, not what anyone would have earned.
- Until 1952 US exchanges also opened on most Saturdays, so 200 "days" was a slightly shorter time then.
- More than 40 strategies have been tried here, so one good result can be luck, though three periods make that less likely.

This is research on past data, not investment advice.

## Data to download

From Kenneth French's library at Dartmouth College, both free:
- `12_Industry_Portfolios_daily_CSV.zip` (1.1 MB)
- `F-F_Research_Data_Factors_daily_CSV.zip` (0.2 MB), for the whole market and the Treasury bill rate

The nine sector funds and SPY come from Yahoo, as in earlier tests.

## Amendments

None.
