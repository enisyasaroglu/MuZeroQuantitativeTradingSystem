# Pre-registration: MuZero version four

Written on 2026-12-25, **before version four was built or run.** It fixes the stocks, the rules, the two checks and their pass marks.

**Status:** rules agreed on 2026-12-26 and fixed from then on, before anything was built. **Finished the same day: check 1 passed by the linear model, check 2 failed by both candidates.** Results are at the end.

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

### 1. Details the rules left open (2026-12-26, before check 1 and before any real result)

The rules above are unchanged. These are the choices needed to turn them into code.

- **Position sizes:** a position is set to its size when it opens and then left to grow or shrink. A stock kept after four weeks is set back to its size, and its stop starts again from that price.
- **If kept positions have grown,** new ones are made smaller rather than borrowing.
- **The control** is reset to equal weights each week.
- **After a stop,** the stock cannot be shorted again until the first weekly check at least four weeks later. The stop belongs to the plain rule only.
- **The model's forecast** is made of four weekly ones, and the best and worst 30 are ranked on their sum. A scored stock without a full year of history is held at the average forecast.
- **What a short costs on average:** the planner assumes the average stock keeps rising as it did in the training years, so a short must be forecast to do worse than that, plus the borrowing fee, to be worth it.
- **Fake markets:** drawn from stocks with a full price history that were scored at least once. This leaves out QUBT, a penny stock with unusable old prices; it was never scored, so it cannot be traded on real data either. The made-up value scores match the real ones in average, spread and month-to-month correlation (0.94).
- **Planted strength:** 0.065 (straight) and 0.068 (by market) of a stock's daily volatility per unit of signal, which gave the rule-knowing trader +0.29 and +0.30 on markets 2000-2039. In a falling market the bad half's push is three times as strong and the good half has none.
- **One stock is missing:** IBN, as the SEC has no usable file for it. 564 stocks remain.

**Tuned on markets 1000-1009 only, then frozen:**

| Setting | Before | Frozen |
|---|---:|---:|
| Network's weight decay | 80 | 30 |
| Linear model's weight decay | 80 | 80 |
| Trust | the slope on left-out years | the slope x (1 - 6 / t²), never below zero |

The new trust is cut when the slope could be luck. On the practice markets it reduced the loss with nothing planted from -0.06 to -0.02 for the linear model, and left its planted gains as they were.

## Results (2026-12-26)

Code: `src/agents/muzero_v4.py`, `scripts/muzero_v4_data.py`, `scripts/muzero_v4_checks.py`. Each check was run once.

### Check 1: passed

Gain in Sharpe ratio over the control, on markets 0-39:

| | Straight | By market | None |
|---|---:|---:|---:|
| Knows the rule | +0.286 | +0.322 | 0 |
| **Linear** | **+0.204** (t 8.8) | +0.238 | -0.017 |
| Network (MuZero-style) | +0.178 (t 8.2) | +0.215 | -0.021 |
| Network minus linear | -0.026 (t -3.8) | -0.024 (t -2.9) | -0.004 |

Both pass, with at least half of the rule-knowing trader's gain and almost no loss when nothing is planted. The network is slightly *worse* than the linear model, so **the linear model went on and nothing here is called MuZero.**

### Check 2: failed

January 2015 to 24 December 2026, after costs. Market down on 113 of 626 weeks.

| | Sharpe | First half | Second half | Double costs | A year | Worst fall | Alpha (t) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Plain rule | 0.35 | 0.20 | 0.49 | 0.23 | 6.7% | -33.7% | +4.0% (0.8) |
| Linear model | 0.75 | 0.75 | 0.76 | 0.71 | 11.0% | -18.0% | +4.0% (1.4) |
| Control: same timing, no picking | 0.75 | 0.75 | 0.76 | 0.71 | 11.0% | -18.0% | +4.0% (1.4) |
| SPY | 0.67 | 0.69 | 0.65 | – | 13.2% | -33.7% | – |

- **Plain rule: fails all five.** Its Sharpe ratio is below the control's with 95% confidence (difference -0.76 to -0.05).
- **Linear model: fails.** Its trust was zero in every year, so it held the control exactly and never shorted. It gained nothing over it.

**Zero trust was checked, as a fault could look the same.** The inputs have no gaps, and the same code trades on the fake markets. On the real left-out years its forecasts' slope had a t-statistic between -2.0 and +2.1, negative in six of twelve years and zero in one. Trust needs about 2.4. The model refused to bet on noise, as designed. It would also refuse a real but weak edge.

**The long and short sides of the plain rule,** a year above cash:

| | |
|---|---:|
| Long side | +9.2% (control +9.0%, with far less trading) |
| Short side | **-3.5%** |
| Short side without 2022 | -4.4% |

The short side made money in one year of twelve: 2022, +6.5%. It lost most in 2019 (-9.9%), 2023 (-8.5%) and 2020 (-7.8%), when prices rebounded.

**Also reported**
- **Kelly:** cautious size 0% for the plain rule and for its short side, 94% for the control, 43% for SPY.
- **Kelly-sized from 2018:** worse for the control (Sharpe 0.20 against 0.68) and SPY (0.19 against 0.63); the plain rule stayed in cash. The sizes start from three years of results, too few for a range that does not include zero, so they sit in cash for long stretches.
- **Monte Carlo, 5 years:** chance of a 20% fall 78% for the plain rule, 24% for the control, 64% for SPY. Chance of a loss 16%, 2% and 4%.
- **Trading:** the plain rule trades 15 times its value a year, the control 4.
- **Plain rule from 2012:** Sharpe 0.55, SPY 0.79.
- **Steady Core, January 2015 to 8 December 2026,** from its saved report, so roughly comparable: Sharpe 0.83, 11.2% a year, worst fall about -17%. SPY measured the same way: 0.73.

### The predictions

| Predicted | Happened |
|---|---|
| Linear passes check 1; the network does not clearly beat it | Right. The network was worse |
| Both fail check 2 | Right |
| Plain rule within 0.15 of the control's Sharpe | **Wrong:** 0.41 below |
| Plain rule below SPY | Right |
| The short side loses, 2022 its best year | Right |
| The short side's cautious Kelly size is 0% | Right |

### What follows

- **No version four portfolio, and no short selling in the paper portfolios,** as the rules say.
- **The control is not a discovery.** Holding every scored stock above SPY's 200-day average beat SPY's Sharpe ratio with half the worst fall, but it holds only companies that survived to today, was not a candidate, and earned less than SPY.
- **Four MuZero-style designs have now failed to beat a simple alternative.** A fifth on daily prices and valuations is not worth building.

### Correction, 2026-12-26: both verdicts stand

Yahoo's prices were wrong on two spin-off days: Danaher (5 July 2016, a false +61%) and Ventas (18 August 2015, a false -24%). They are now corrected in the price loader. Only those two daily returns were changed in this test's saved data, and both checks were rerun with the same code and settings. The tables above are the original run.

| | Original | Corrected |
|---|---:|---:|
| Check 1, linear: straight / by market / none | +0.204 / +0.238 / -0.017 | +0.204 / +0.238 / -0.017 |
| Check 1, network: straight / by market / none | +0.178 / +0.215 / -0.021 | +0.181 / +0.216 / -0.020 |
| Check 2, plain rule's Sharpe | 0.346 | 0.346 |
| Check 2, linear model's and control's Sharpe | 0.751 | 0.751 |
| Linear model's trust | 0 every year | 0 every year |
| Plain rule's short side, a year above cash | -3.45% | -3.44% |

No Sharpe ratio in the check 2 table moves by more than 0.002.
