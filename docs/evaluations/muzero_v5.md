# Pre-registration: MuZero version five

Written on 2026-12-27, **before version five was built or run.** It fixes the job, the data, the two checks and their pass marks.

**Status:** agreed on 2026-12-27 and fixed from then on. Nothing had been built.

## The question

Can a MuZero agent earn more than SPY, without a deeper worst fall, by deciding each week **how much** of the US market to hold?

## Why this is a different job

Versions two, three and four tried to forecast **which** assets would rise. They learned planted patterns, but found nothing usable in real prices. Two reasons stood out:

| Problem before | What changes now |
|---|---|
| Returns are close to unpredictable | It mainly has to forecast **risk**. Wild weeks tend to follow wild weeks, one of the most reliable patterns in markets |
| About 15 years of data to learn from | **100 years** of daily US market returns (Kenneth French's library, July 1926 to October 2026, already downloaded) |

It also suits MuZero better. Changing the holding costs money and the old holding carries over, so planning several weeks ahead can pay. In the earlier versions planning added nothing.

**To earn more than SPY it must sometimes hold more than 100%.** Holding less in wild markets alone only lowers risk. So in calm markets it may go up to 150%.

## Looked at before writing this

- **Volatility rule, no borrowing, no gold** ([steady_core.md](steady_core.md)): Sharpe ratio 0.82 against 0.79 for SPY in 2012-2026, and 0.23 against 0.16 in 2005-2011. It returned **less** than SPY in 2012-2026 (12.5% against 14.3% a year). So the idea helps a little, and only borrowing could turn that into a higher return.
- **The market's own results** in 1927-1963, 1963-1998 and 2000-2026, from [industry_swing.md](industry_swing.md).
- **Published research disagrees.** Moreira and Muir (2017) found that cutting risk in wild markets paid. Cederburg and others (2020) found it often failed when the rule had to be set in advance, as here. From memory, not re-read.
- No version of this rule with borrowing has been run here.

## The agent

- **What it sees each week:** how wild the market has been over 1, 3, 12 and 52 weeks; its return over 1, 6 and 12 months; its distance from its 200-day average and from its last peak; the Treasury bill rate; and what it holds now.
- **What it can choose:** 50%, 75%, 100%, 125% or 150% of its money in the market. What is not invested earns the Treasury bill rate.
- **How it decides:** a network turns what it sees into a hidden state. A learned model steps that state forward one week at a time and predicts the reward of each choice. A tree search plans eight weeks ahead. These are MuZero's three parts.
- **What it is rewarded for:** the growth of its money after costs, minus a charge for risk. The charge is set once, on data before 1963, so that its average holding there is about 100%.
- **Ten copies** with different random starts, averaged, so that one lucky copy cannot decide the result.

**Costs:** 0.12% of everything traded, filled at the next day's close. The borrowed part costs the Treasury bill rate plus 1.5% a year.

**In a paper portfolio** more than 100% would be held through SSO, a fund that aims for twice the S&P 500's daily move, so nothing is borrowed. SSO started in 2006, so it cannot be used in the older test.

## Check 1: fake markets

It must first show that it can learn, where the answer is known.

- **With a pattern:** made-up markets where wild and calm periods last, as in reality, but the average return is the same in both. A trader who knows the true risk each week gains a known amount.
- **Without:** the same days shuffled, so past risk says nothing about future risk.
- All tuning is done on ten practice markets and on real data before 1963. The design is then frozen and scored once on 40 new markets.

**Pass:** at least half of the knowing trader's gain in Sharpe ratio, with a t-statistic above 2, **and** an average gain between -0.05 and +0.05 when nothing is planted. If it fails, the work stops.

## Check 2: real markets

Trained first on 1926 to June 1963, then retrained every three years on everything up to that date, never on later data.

| Period | Data |
|---|---|
| **1. July 1963 to December 1999** | The whole US market |
| **2. January 2000 to 24 December 2026** | SPY |

**Compared with:**
- **The market itself** (SPY in period 2).
- **The same average holding, never changed.** If the agent holds 115% on average, so does this. Otherwise it could win by borrowing alone.
- **The simple rule:** hold more when the last month was calm and less when it was wild, between 50% and 150%, with its one setting fixed on data before 1963.

### It passes if all five hold, after costs

1. a higher return a year than the market in **both** periods;
2. a worst fall no deeper than the market's in **both** periods;
3. marks 1 and 2 still hold with trading costs doubled;
4. a higher Sharpe ratio than the same average holding, never changed, with the 95% bootstrap interval of the difference above zero, over both periods joined;
5. a higher Sharpe ratio than the simple rule, over both periods joined.

**If marks 1 to 4 hold but not 5,** the AI added nothing to a simple rule. That is not a pass for MuZero.

**If the simple rule itself meets marks 1 to 4,** that is reported as a finding. It would need its own rules and its own test before being used.

**How small an edge could be noticed:** a gain in Sharpe ratio of roughly 0.1 over the 63 years. That is much more sensitive than versions three and four, which had 17 and 12 years.

## Reported, not part of the verdict

- Results by decade and in each crash, average holding, how often it changes, and costs.
- Whether the tree search improves on simply taking the best next week.
- How far the ten copies agree.
- Alpha, beta, Kelly and Monte Carlo.

## Prediction (made before building)

- **Check 1:** passes. Risk is much easier to forecast than return.
- **Mark 2** (the worst fall) is the most likely to hold, although a sudden crash from a calm market, as in October 1987, would hit it while holding 150%.
- **Mark 1 fails in period 2.** SPY was hard to beat, and rebounds came while markets were still wild.
- **Mark 5** is close. The network does about as well as the simple rule, not better.
- **Overall: it fails.** I put the chance of a full pass at about one in ten, which is still better than I would have given versions two to four.

## Afterwards

- **If it passes,** it becomes a paper portfolio. Three years of live results are needed before they count as evidence.
- **If it fails,** no setting is changed to rescue it, and **no version six is built on price data alone.**

## What this cannot show

- Before about 1993 nobody could buy the whole market this cheaply or borrow at these rates. Period 1 asks whether the skill exists, not what anyone would have earned.
- I know how SPY did in period 2, and that crash dates are well known.
- More than 40 strategies have been tried here, so one good result can still be luck.
- Holding more than 100% makes losses larger. A pass would not make this safe for real money.

This is research on past data, not investment advice.

## Amendments

None.
