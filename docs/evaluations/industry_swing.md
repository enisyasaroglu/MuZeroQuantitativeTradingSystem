# Pre-registration: Industry Swing

Written on 2026-12-26, **before the strategy was built or run.** It fixes the data, the rules, the test and its pass marks.

**Status:** agreed on 2026-12-26 and fixed from then on. Nothing had been built, and the main data had not been downloaded. **Built and run the same day: both versions fail.** See Results.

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

1. **2026-12-26, before any result was seen:** details the rules left open.
   - The library's value-weighted returns are used: larger companies count for more, as in the sector funds.
   - Each period starts from cash. The first check is the last session of the week before it begins. Earlier days are used only for the signals.
   - An empty place is filled only from the three strongest (or weakest) industries, never from the fourth or fifth.
   - Ties in strength go to the industry listed first.
   - "Same timing" gives each industry above its average an equal share of all the money (one twelfth, or one ninth for the funds), and is reset whenever the set changes.
   - A random stand-in stays until the industry it stands for is sold. No industry is held twice, or bought and sold short at once.
   - Doubled trading costs double the fee and slippage, not the borrowing cost.
   - A year is counted as its real number of sessions, because old years had more.
   - The short side's t-statistic uses monthly sums. "Joined" means the three periods' daily returns end to end, period 3 on the sector funds.
   - Library data ends on 30 October 2026, so the repeat of period 3 on 12 industries ends there.

## Results (added 2026-12-26, after the run)

**Both versions fail.** Picking strong industries worked until 1998. Since 2000, on funds that could really be bought, it did worse than holding all nine, and worse than most random picks.

| Sharpe ratio after costs | 1927-1963 | 1963-1998 | 2000-2026 |
|---|---:|---:|---:|
| **Long** | 0.79 | **0.59** | 0.24 |
| **Long and short** | 0.76 | 0.35 | 0.02 |
| All industries | 0.53 | 0.53 | **0.46** |
| Same timing, no picking | **0.82** | 0.55 | 0.43 |
| US market (SPY from 2000) | 0.48 | 0.48 | 0.40 |

| Return a year (worst fall) | 1927-1963 | 1963-1998 | 2000-2026 |
|---|---:|---:|---:|
| **Long** | 13.8% (-70.5%) | 13.4% (-35.1%) | 4.5% (-36.6%) |
| **Long and short** | 12.7% (-59.0%) | 9.8% (-40.2%) | 1.2% (-36.8%) |
| All industries | 10.1% (-83.7%) | 12.8% (-46.9%) | 8.9% (-53.3%) |
| Same timing, no picking | 10.7% (-44.9%) | 11.3% (-29.0%) | 5.9% (-18.1%) |
| US market (SPY from 2000) | 9.0% (-84.1%) | 12.2% (-48.2%) | 8.1% (-55.2%) |

**Did it beat SPY on return since 2000? No:** 4.5% a year for Long and 1.2% for Long and short, against 8.1%.

### The pass marks

| Mark | Long | Long and short |
|---|---|---|
| 1. Beats both controls in each period | **No:** only in 1963-1998 | **No:** in no period |
| 2. The same with costs doubled | **No:** in no period (0.73, 0.50, 0.17) | **No** (0.66, 0.20, -0.09) |
| 3. Beats 95% of random portfolios, periods joined | **Yes:** 99.6% | **Yes:** 99.5% |
| 4. Beats SPY since 2000 on Sharpe ratio and worst fall | **No:** smaller fall, lower Sharpe ratio | **No:** the same |
| 5. Beats Long in each period | - | **No:** in no period |
| 6. Short sales make money, t of at least 2 | - | **No:** -2.6% a year, t -2.96 |

"Promising, not proven" needed marks 1, 3 and 4, so neither version is that either.

### What it shows

- **The pattern was real, then went away.** Long beat 99.8% and 99.5% of the random portfolios in the two older periods, but only **7.2%** since 2000. Mark 3 passes only because 71 old years outweigh 27 recent ones.
- **The 12 library industries say much the same since 2000:** Long 0.39, all industries 0.47, same timing 0.52. So the sector funds are not the reason.
- **The 200-day rule did much of the work again.** Without any picking it had a higher Sharpe ratio than Long in two of the three periods. But since 2000 it returned less than SPY (5.9% against 8.1% a year), with a far smaller worst fall. It was a control, so this is not a passed test.
- **Short sales lost in all three periods:** -1.2%, -3.5% and -3.3% a year. They gained in long crashes and gave much back in the rebounds:

| Short side, daily results added up | |
|---|---:|
| Sep 1929 to Jun 1932 | +78.2% |
| Jul 1932 to Dec 1933 | -53.1% |
| 1937 | +18.6% |
| 1973-1974 | +22.2% |
| 1987 | -7.9% |
| 2000-2002 | +4.2% |
| 2008 | +19.2% |
| 2009 | -8.3% |
| 2020 | -5.5% |
| 2022 | +2.7% |

- **None of the three strength measures alone** beat either control since 2000 (0.18, 0.26 and 0.27).
- **Over all years joined,** Long's Sharpe ratio was 0.57, against 0.50 for all industries and 0.63 for same timing. Neither gap is clear: the 95% ranges are -0.08 to +0.22 and -0.15 to +0.04.
- **Alpha of Long:** +7.3% a year in 1927-1963 (t 3.7), +2.2% in 1963-1998 (t 1.7), -0.5% since 2000 (t -0.3).
- **Trading:** Long traded about 9 times its value a year, and Long and short about 13. **Cautious Kelly since 2000** is 0% for both, meaning no money. A five-year loss came up in 24% and 42% of the Monte Carlo runs, against 14% for SPY.

### Predictions, checked

- Long beats both controls in periods 1 and 2: **half wrong.** In period 1 it lost narrowly to same timing.
- Long beats at least 95% of the random portfolios over all years: **right.**
- Long fails in period 3 and overall: **right,** and below both controls and SPY.
- Short sales lose overall, gain in 1929-32 and 2008, and lose in the rebounds: **right.**
- Long and short is below Long in at least two periods: **right,** in all three.

### How it was checked

The strategy was first run on made-up prices: with nothing planted it sat in the middle of the random portfolios (49%), and with real trends planted it beat all of them. The two strategies and two controls were then recalculated for every period with separate code. All Sharpe ratios, returns, worst falls and short results matched.

### What happens now

As agreed, no setting is changed to rescue it, it is not added to the platform, and no short selling feature is built.
