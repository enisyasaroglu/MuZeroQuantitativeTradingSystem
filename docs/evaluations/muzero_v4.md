# Pre-registration: MuZero version four

Written on 2026-12-25, **before version four was built or run.** It fixes the stocks, the rules, the two checks and their pass marks.

**Status:** agreed on 2026-12-26 and fixed from then on. Nothing had been built.

## The question

Does it pay to buy underpriced stocks while the market is rising and short overpriced ones while it is falling, holding each for one to four weeks? And does a MuZero-style model do it better than a plain if-then rule?

## Why this is not the same test again

Version three ended with "a version four would need a new source of information, not new settings". This one adds **company valuations** and **500+ single stocks**. What is new is the combination: shorting expensive stocks *only* in a falling market, and only when their price is already weak.

The parts have been tested here before, and **all failed on their own**:

| Test | Result after costs |
|---|---|
| Short stocks that ran up and look expensive ([short_overextended.md](short_overextended.md)) | -6.3% a year |
| Buy cheap, short expensive ([valuation_long_short.md](valuation_long_short.md)) | -1.6% a year, t -0.03 |
| Switch strategies by market condition ([regime_switch_2012_2026.md](regime_switch_2012_2026.md)) | Sharpe 0.43, SPY 0.79 |
| Hold an inverse fund in downtrends ([four_strategies_2026_12.md](four_strategies_2026_12.md)) | -2.6% a year, 2012-2026 |
| Buy dips and sell the recovery (same file) | Sharpe 0.37, SPY 0.79 |

**Looked at before writing this:** those results, and how often SPY was below its 200-day average: 113 of 625 weeks since 2015, in 18 spells. Only 8 spells lasted more than five weeks, and 43 of the 113 weeks were in 2022. **So the short side rests on very few separate cases, one year above all.**

## The stocks

Every stock in `src/service/stock_list.py` with a valuation score that day.

**The main weakness:** these are *today's* index members. Companies that failed or dropped out are missing. That flatters every long basket, makes shorting look worse than it was, and probably flatters cheap stocks most, as cheap stocks are the ones that go bust. The control below holds the same stocks, which removes part of this, not all.

## The plain rule

Checked on the last session of each week, filled at the next close.

1. **Market:** *up* if SPY closed above its 200-day average, otherwise *down*.
2. **Value:** the valuation agent's cheapness score (`valuation-v1.1`), computed at the latest month-end from filings public by then.
3. **Trend:** the stock's return over the last six months, leaving out the latest month.
4. **Score:** the average of the stock's percentile on value and on trend.

| Market | Trade | Which stocks | Unused slots |
|---|---|---|---|
| Up | Buy up to 30, 1/30 of the money each | Highest scores, if in the better half on **both** value and trend | SPY |
| Down | Short up to 30, 1/60 of the money each, so at most half the money is short | Lowest scores, if in the worse half on **both** | Cash |

**Closing a position:** when the market state changes, when the stock leaves the right half on either measure, or after four weeks. A stock that is still among the best 30 after four weeks is kept and starts a new four weeks. A short that closes 20% above its entry is bought back at the next close and cannot be reopened for four weeks.

**Costs:** 0.10% fee and 0.02% slippage on every trade, 2% a year to borrow shorted stocks, and short sellers pay the dividends. The portfolio's own cash earns the T-bill rate; money from short sales earns nothing. No borrowing to buy.

## The MuZero version

**It knows, for each stock:** its value score and how that changed over three months; its returns over 1 week and 1, 3, 6 and 12 months in units of its volatility; its volatility trend; and its distance from its 200-day average. **For the market:** SPY's distance from its 200-day average, SPY's volatility, the credit spread (`BAA10Y`) and expected volatility (`VIXCLS`), each against its one-year average.

**It forecasts** each stock's return over the next four weeks above the average scored stock, in units of its own volatility. Two forecasters use the same inputs:
- **Linear:** a plain linear model.
- **Network:** version three's MuZero-style network, stepped forward one week at a time.

**It then plans.** Each week it checks every path of three choices over the next four weeks, after costs and a charge for risk:

| Market | Choices |
|---|---|
| Up | All scored stocks equally; half in the best 30 forecasts; everything in the best 30 |
| Down | Cash; 25% short in the worst 30 forecasts; 50% short |

**Trust** works as before: forecasts count only as far as they were right on years left out of training. With no trust, it holds the first choice in each row. The market state is given, not forecast, as timing the market failed in versions one and two.

**Walk-forward:** a new model every January from 2015, trained only on forecasts whose four weeks had ended by the previous December. Training starts in January 2012.

## Check 1: fake data

**Fake markets:** 150 random stocks' real daily returns, with SPY and the economic data, shuffled together in 21-day blocks. Each stock gets a made-up value score that drifts as slowly as the real ones and has nothing to do with returns, and every stock's average return is set to the same value. Five years to learn, ten to trade.

- **Straight:** stocks that are cheap and rising drift up against the rest.
- **By market:** the same while the market is up, and stronger on the expensive and falling side while it is down. The linear model cannot fully learn this one.
- **None:** nothing planted.

The patterns are set so that a trader who knows the rule gains about 0.3 of Sharpe ratio over the control, on markets 2000-2039. **All tuning is done on markets 1000-1009.** The design is then frozen and scored once on markets 0-39.

**A forecaster passes if:**
1. on the straight pattern, its average gain is at least half of the rule-knowing trader's, with a t-statistic above 2; **and**
2. with nothing planted, its average gain is between -0.05 and +0.05.

**Which one goes on:** the network, if it passes and also beats the linear model on the by-market pattern (t above 2). Otherwise the linear model, if it passes, and it will not be called MuZero. If neither passes, only the plain rule goes on.

## Check 2: real data

**January 2015 to 24 December 2026, 12 years.** Run once, for the plain rule and the forecaster that went on.

**The control: the same timing without picking.** Market up: all scored stocks equally. Market down: cash. Same days and same costs. Beating it means the choice of stocks, or the shorting, added something. It has the same missing companies, so beating SPY alone would prove little.

**Each one passes if all five hold, after costs:**
1. a higher Sharpe ratio than the control over the whole period;
2. the same with trading costs and borrowing fees doubled;
3. a higher Sharpe ratio than the control in both halves (to December 2020, and after);
4. the 95% bootstrap interval of the Sharpe difference from the control lies above zero. This is stricter than version three's 90%, as two candidates get a chance to be lucky;
5. a higher Sharpe ratio **and** a smaller worst fall than SPY. This is needed to be worth holding, but is not evidence of skill.

**"Promising, not proven":** 1 to 3 and 5 hold, but not 4. This is not a pass.

**The model must also beat the plain rule's Sharpe ratio.** If it does not, the plain rule is the one kept, even if both pass.

**How likely a real edge is to be noticed** (yearly gain over the control divided by how much it varies):

| Information ratio | Chance of passing rule 4 |
|---:|---:|
| 0.3 | 18% |
| 0.5 | 41% |
| 0.7 | 68% |
| 1.0 | 93% |

So a fail would not prove there is no edge, only that none could be shown.

## Reported, not part of the verdict

- **The long side and the short side apart,** and the short side without 2022.
- **Alpha, beta and t-score** against SPY.
- **Monte Carlo:** 2,000 futures over 1, 3 and 5 years, with the chances of a loss and of a 20% fall.
- **Kelly:** full Kelly with its range, and the cautious size: half of the range's low end, never above 100%.
- **Kelly-sized version:** each January from 2018, the money put to work is the cautious size from the strategy's own results since 2015; the rest is cash. It is not a second chance to pass.
- The plain rule from January 2012, SPY, Steady Core, trades a year and average trust.

## Prediction (made before building)

- **Check 1:** the linear model passes. The network passes on the straight pattern but does not clearly beat it on the by-market one.
- **Check 2:** both fail. The plain rule ends within 0.15 of the control's Sharpe ratio and below SPY's.
- **The short side loses money** after costs, with 2022 its best year. Sharp rebounds do the damage.
- **The cautious Kelly size of the short side is 0%.**

## Afterwards

- **Short selling is added to the paper portfolios only if** one version passes **and** its short side alone made money after costs. If it passes without that, only the long side is paper traded.
- **If it passes,** it is paper traded for at least three years before its live record is taken as evidence.
- **If it fails,** the result is written plainly and nothing is tuned on real data to rescue it.

## What this cannot show

These years and stocks have been used in earlier tests, and I know broadly how they did. More than 40 strategies have been tried here, so one good result can be luck. A clean historical answer needs lists of who was in the index at the time, with prices for the companies that left. Without them, only live paper trading from now on is clean.

This is research on past data, not investment advice.

## Amendments

None.
