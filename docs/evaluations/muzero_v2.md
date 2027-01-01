# Pre-registration: MuZero version two

Written on 2026-12-25, **before version two was built or run.** It fixes the three checks and their pass marks. They are taken in order, and the work stops at the first failure.

**Status:** check 1 run on 2026-12-25. **It just missed the mark, so checks 2 and 3 were not run.** See Results. It was later replayed on the dashboard as an experiment, at the owner's request: see Exception.

## Why a version two

The three trained copies of version one were played on their own training data (2010-2021), without search. Each made one fixed choice on every day: cash, risk parity and cash. Holding SPY made 13.9% a year there. So version one did not only lack a signal, it failed to learn. The likely causes:
- Random early choices, traded daily, lose 27% a year to costs, which makes cash look best.
- It learns only from the choice it made, although what all nine would have earned is known.
- One decision a day: the expected gain of a day (about 0.05%) is smaller than the cost of a trade (0.1%).

Its inputs were checked for drift out of the training range, and that is not a cause.

## The design

- **Kept from MuZero:** a network turns the market into a hidden state, a learned model steps that state forward, and the agent plans on the imagined months. The nine portfolios are the same: cash, equal weight, one of six ETFs, risk parity.
- **All nine choices are learned from,** every time, scored against equal weight, after a charge for risk (risk aversion 2.5, the project's existing setting).
- **One decision every 21 trading days,** filled at the next close, 0.12% per unit traded.
- **Exact planning instead of sampled search.** Prices do not react to the agent, so three months of nine choices can be checked completely. This replaces the Monte Carlo search, policy and value networks. What is left is closer to a forecaster with a planner than to the original MuZero, and will be described that way.
- **The network does not know which ETF is which,** so it cannot just memorise the past winner.
- **Ten copies** with different random starts, averaged.

## Data already seen (disclosed)

Every period here has been used by earlier work in this project, and I know how these ETFs did. Nothing below is an untouched test. Only live paper trading is.

## Check 1: can it find a weak pattern in fake data?

- **Fake markets:** real 2005-2021 daily returns of the six ETFs, shuffled in 21-day blocks, which removes any longer pattern but keeps risk and correlation. Then a pattern is planted: funds with a stronger last three months drift up slightly, and the others down.
- **Strength:** set so that a trader who knows the rule beats equal weight's Sharpe ratio by about 0.3. That is weak, and optimistic for a real market.
- **Size:** the same length of training data as in reality, then ten years to trade.
- **Tuning is allowed here, on fake markets 1000-1009 only.** The design is then frozen, and scored once on 20 new ones (0-19).
- **Pass:** on the new markets, its average Sharpe gain over equal weight is at least half of the rule-knowing trader's, with a t-statistic above 2. **And** on the same markets without a planted pattern it finds nothing: the average gain's t-statistic is below 2.

## Check 2: does it learn its training data?

Trained and played on November 2005 to 12 March 2021. **Pass:** a higher Sharpe ratio than the best of the nine fixed choices, after costs. This is an easy, in-sample check that version one failed.

## Check 3: does it beat equal weight on data it has not trained on?

Retrained each January on earlier data only, traded from January 2012 to 30 October 2023. **Pass,** after costs and with costs doubled: a higher Sharpe ratio than equal weight over the whole period, and also from September 2021, the validation period.

**Strong evidence:** the 95% bootstrap interval of the Sharpe difference lies above zero.

**Reported, not part of the verdict:** a plain linear forecaster with the same inputs and planner, to show whether the network adds anything, and SPY.

## Prediction (made before building)

Check 1 is close: it passes, or falls just short, because 15 years of monthly data is little to find a weak pattern in. Check 2 passes. Check 3 **fails**: about the same Sharpe ratio as equal weight.

## Afterwards

If all three pass, a paper portfolio is created and the period after October 2023 is reported once. If one fails, the result is written plainly, no portfolio is created and nothing is tuned on real data to rescue it.

## Amendments

1. **2026-12-25, after tuning on practice markets 1000-1009 only, before any new market or real data was tried.** The design is frozen with these changes:
   - The charge is for the risk of differing from equal weight, not for all risk, so with nothing to expect it holds equal weight. Before this, giving up diversification cost it 0.35 of Sharpe ratio when there was no pattern.
   - Each copy leaves out a fifth of the training years. Forecasts are trusted only as far as they were right there.
   - Forecasts are in units of each fund's own volatility.
   - Eight hidden units, 50 training rounds, weight decay 0.1. About ten combinations of settings were tried.
   - The planted drift is 0.035 daily volatilities a day per unit of trend, set on markets 2000-2039 with the rule-knowing trader only (average gain 0.30).
   - The plain linear forecaster is also run on the fake markets, and both on stronger patterns, to explain the result. These do not count for the verdict.

## Results (added 2026-12-25)

**Check 1 fails, narrowly.** On the 20 new fake markets, version two's gain over equal weight was 0.09 of Sharpe ratio. It needed 0.105, half of the rule-knowing trader's 0.21, and its t-statistic was 1.9 where it needed more than 2. As set out above, the work stops: version two was not run on real data and no portfolio is created.

| Planted pattern | Trader who knows the rule | Version two | Plain linear model |
|---|---:|---:|---:|
| None | -0.15 | -0.05 (t -2.4) | -0.06 (t -2.0) |
| **Weak, the check (0.035)** | +0.21 (t 4.7) | **+0.09 (t 1.9)** | +0.13 (t 2.3) |
| Stronger (0.05) | +0.59 (t 10.3) | +0.55 (t 9.6) | +0.54 (t 8.9) |
| Strong (0.07) | +1.68 (t 15.2) | +1.48 (t 11.0) | +1.50 (t 12.8) |

Average gain in Sharpe ratio over equal weight, after costs, over ten years. The stronger patterns were not part of the check.

- **The learning works.** Given a clear enough pattern it captured about 90% of what was possible.
- **It no longer invents much.** With nothing planted it stayed close to equal weight, at a cost of 0.05. It measured its own reliability as 0.10 there, 0.43 on the weak pattern and 0.96 on the strong one.
- **The limit is the data.** Even a trader who knows exactly where to look sees the weak pattern in 15 years with a t-statistic of only about 3 (practice markets). A model that must also find where to look has less left.
- **The network adds nothing here over a linear model.** The planted pattern is itself close to linear, so this does not show how they compare on a more complicated one. The linear model would have met the marks, but it was a reference, not the candidate, and it is not promoted after the fact.

**Predictions, checked:** right that check 1 would be close and could fall just short. Checks 2 and 3 were not reached.

**What this says about version one:** its collapse into one fixed choice was a training failure that can be repaired. Repairing it does not create a signal: a pattern in these six ETFs would have to be stronger than the weak one planted here to be found reliably from 15 years of data. More independent assets would help more than a cleverer agent.

This is research on past data, not investment advice.

## Exception: a comparison on the dashboard (written 2026-12-25, before the run)

The rules above say that no portfolio is created after a failed check. The project's owner asked to see version two next to the other portfolios anyway. So it is replayed from 2 January 2020 as an **experiment**. This does not reverse the verdict: checks 2 and 3 stay unrun, and the result cannot count as a pass, however good it looks.

- **The frozen design, unchanged.** Same six ETFs, inputs, network, planner and settings. Nothing is adjusted after seeing the result.
- **Walk-forward.** Each year's model is trained only on data up to the end of the year before (2020 to 2026: seven models).
- **As the platform trades:** at the first session of each month instead of every 21 days, filled at the next close, 0.10% fee and 0.02% slippage, no position limits, interest on cash.
- **Compared with** equal weight of the same six ETFs (the fair yardstick, as version two is built to beat it), SPY, version one and the other portfolios, over the same dates.
- **Prediction:** close to equal weight, most likely slightly below it after costs, better than version one, and well behind SPY.

### What happened (added 2026-12-25)

**Version two held equal weight at every one of its 1,755 decisions.** Its forecasts were no use on the years left out of training: it gave them a trust of 0.01 in the 2020 model and 0.00 in all six later ones, where 1 means fully right. So it never backed a forecast.

2 January 2020 to 21 December 2026, the last date all 39 portfolios share. Sharpe ratios are over cash.

| Portfolio | $100,000 became | Return a year | Sharpe | Worst fall |
|---|---:|---:|---:|---:|
| SPY | $249,928 | 14.1% | 0.61 | -33.7% |
| Steady Core | $221,382 | 12.1% | 0.72 | -19.1% |
| Equal weight, same six ETFs | $154,480 | 6.5% | 0.35 | -23.9% |
| **Version two** | **$153,835** | **6.4%** | **0.35** | **-24.1%** |
| MuZero, version one | $117,707 | 2.4% | -0.12 | -7.8% |
| MuZero Advanced (three copies averaged) | $115,807 | 2.1% | -0.12 | -11.6% |

- **Rank:** 13th of 39 by final value. Version one is 34th.
- **It beats version one, but not by forecasting.** The gain comes from staying invested in all six funds instead of sitting mostly in cash. Version one also had a 40% limit on each fund, and version two has none.
- **The predictions held:** close to equal weight and slightly below it, better than version one, well behind SPY.
- **Checked independently:** monthly equal weight computed from prices alone gives $153,913 on 24 December 2026, against the platform's $154,458 (0.4% apart; the simple version ignores interest on cash and the timing of dividends).

These are simulated days on data used many times before in this project. The portfolio `muzero_v2` stays on the dashboard as an experiment. It needs a new model each January: `python -m scripts.train_muzero_v2 2027`. Until then it uses the 2026 one. Run it after the last session of the year: each model saved from now on records the dates and a fingerprint of the data it learned from, and the service warns once if the model in use is old or incomplete.
