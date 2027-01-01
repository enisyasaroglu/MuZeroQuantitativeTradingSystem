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

1. **2026-12-27, after tuning on practice markets 1000-1009 only, before any new market or any real result after June 1963.** The design is frozen with these details:
   - **What the learned model predicts:** the two things every reward is made of, the market's return above cash and its variance, for each of the next eight weeks. The reward of each holding follows from them by arithmetic.
   - **The search is exact.** Prices do not react to the agent and there are only five holdings, so every path of the eight weeks can be compared. This replaces MuZero's sampled search and its policy and value networks. As with version two, what is left is a forecaster with a learned hidden state and a planner.
   - **What it holds now** goes into the search, where it decides the cost of changing, and not into the network.
   - **Trust:** its forecasts of return count only as far as they were right on years left out of training. Where they have no value, it uses the average return so far.
   - **The five-year peak** is used for "its last peak".
   - **Fake markets:** 37 years to learn and 20 to trade. Wild periods last as long as in real data before July 1963. Gains are measured against holding 100%.
   - **Settings:** 16 hidden units, 45 training rounds, weight decay 1.0. Eleven combinations were tried. Longer training made the forecasts worse. On the practice markets it gained 0.069, against 0.099 for the trader who knows the true risk.
   - **The simple rule** uses the last 21 days and the same five holdings.
   - **Accounts:** a holding is left alone until the choice changes or it has drifted by more than 12.5 points. The same goes for the fixed comparison, whose holding is the agent's average in that period.
   - **Retraining** is every third July from 1963. Both periods are traded by agents trained on the library's US market only.
   - Mark 3 repeats marks 1 and 2 with doubled trading costs, known to the planner. The cost of borrowing is not doubled.

## Results (2026-12-27, each check run once)

**Verdict: version five fails.** It passes check 1 and two of the five marks of check 2. It is not added as a portfolio.

**Check 1, 40 new fake markets: passes.** Gain in Sharpe ratio over the market:

| | With the pattern | Nothing planted |
|---|---|---|
| Knows the true risk | +0.080 | |
| **Version five** | **+0.054** (t 3.8) | −0.003 |
| Simple rule | +0.061 (t 3.8) | −0.080 |

**Check 2, real markets:**

| | Return a year | Sharpe | Worst fall | Average holding |
|---|---|---|---|---|
| **July 1963 to 1999: version five** | **10.0%** | **0.39** | **−41.8%** | 90% |
| Market | 12.6% | 0.50 | −48.2% | 100% |
| Same holding, never changed | 12.3% | 0.51 | −44.2% | 94% |
| Simple rule | 10.8% | 0.42 | −40.0% | 102% |
| **2000 to 2026: version five** | **7.0%** | **0.45** | **−31.4%** | 78% |
| SPY | 8.3% | 0.41 | −54.1% | 100% |
| Same holding, never changed | 7.6% | 0.43 | −46.0% | 83% |
| Simple rule | 6.6% | 0.41 | −33.8% | 85% |

| Mark | Result |
|---|---|
| 1. Higher return than the market in both periods | **Fails** in both |
| 2. Worst fall no deeper in both | Passes |
| 3. The same with doubled trading costs | **Fails** (10.1% and 7.0% a year) |
| 4. Higher Sharpe than the same holding, never changed | **Fails**: 0.420 against 0.466, interval −0.153 to +0.052 |
| 5. Higher Sharpe than the simple rule | Passes, but only just: 0.420 against 0.416, interval −0.059 to +0.066, so no real difference |

**Why it failed.** It learned what it was asked to learn. Its forecasts of the next week's risk were better than last month's volatility in both periods (correlation 0.62 against 0.57, and 0.66 against 0.62). But lower risk did not come with better pay:

| Weeks sorted by its own forecast | Market above cash, 1963-1999 | It held | Market above cash, 2000-2026 | It held |
|---|---|---|---|---|
| Calm third | +2.7% a year | 126% | +3.7% a year | 111% |
| Middle third | +2.5% | 89% | +9.9% | 73% |
| Wild third | +14.4% | 58% | +10.7% | 51% |

The wildest weeks paid the most, and it held the least in them. The rebound of 2009 (+14.9% against +27.9%) and 2020 (+8.2% against +20.3%) show it. The fake markets paid the same in calm and wild weeks, which was kinder than the real ones.

**What it did do:** from 2000 to 2026 it cut the worst fall from −54% to −31%, with a slightly higher Sharpe ratio than SPY. That is lower risk, not a higher return, and it did not repeat in period 1. The planning added nothing clear: looking one week ahead instead of eight gave 0.416.

**Predictions:** right on check 1, mark 2, mark 5 and the overall failure. Mark 1 failed in both periods; only period 2 was predicted.

**Checked again** with separate code for the inputs, the network's arithmetic, the path search and the account: the same returns, Sharpe ratios and worst falls. The trained weights were shared.

As agreed, no setting is changed to rescue it, and there is no version six on price data alone.
