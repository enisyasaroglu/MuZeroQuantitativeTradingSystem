# Pre-registration: MuZero version three

Written on 2026-12-25, **before version three was built or run.** It fixes the funds, the inputs, the two checks and their pass marks.

**Status:** check 1 passed, **check 2 failed** on 2026-12-25. See Results.

## The question

Can a model that ranks many funds against each other, using prices and economic data, beat holding the same funds equally, after costs?

Version two found no reliable forecast in six funds and held equal weight throughout ([muzero_v2.md](muzero_v2.md)). This version gives it more to choose from and more to go on, and stops asking it to guess the direction of the whole market.

## What was looked at before writing this

- **Start dates, gaps and 2007 trading volume** of 52 candidate funds, and the start dates of 11 economic series.
- **How the funds move together since 2008** (not which ones made money). This includes the test period, so it is a small leak, used only to choose the design:

| | Funds | Independent bets | Independent bets relative to the average fund |
|---|---:|---:|---:|
| Version two | 6 | 2.7 | 1.8 |
| Version three | 34 | 3.3 | **6.9** |

More funds barely help to time the market, but give almost four times as many ways to rank funds. That is why this version ranks.

## The funds

**The rule:** from a list of 52 well-known US-listed funds, those that began trading before 2007, traded at least $5 million on a median day in 2007, and are not a mix of the others (SPY, EFA, EEM, AGG) or close to cash (SHY). No fund is added or dropped after seeing a result.

| Group | Funds |
|---|---|
| US stocks (12) | MDY, IWM, XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY, IYR |
| Countries (13) | EWJ, EWG, EWU, EWC, EWA, EWH, EWZ, EWY, EWT, EWW, EWS, EWQ, EWP |
| Bonds (4) | IEF, TLT, LQD, TIP |
| Commodities and currency (5) | GLD, SLV, DBC, USO, FXE |

A fund joins once it has a year of history, so training starts in 2000 with the oldest ones.

**Known weakness:** the list was made from funds that exist today, so funds that closed are missing. Both sides of the comparison hold the same funds, which limits the effect but does not remove it.

## What it knows (ten inputs per fund)

1. **Five from prices, as in version two:** return over 1, 3, 6 and 12 months in units of the fund's volatility, and its volatility trend.
2. **Four from the economy:** the 10-year Treasury yield (`DGS10`), the yield curve (`T10Y2Y`), the credit spread (`BAA10Y`) and expected stock volatility (`VIXCLS`). These are the same for every fund, so each is turned into *this fund's sensitivity to it over the last year x its move over the last three months*.
3. **One from income:** the fund's payouts over the last 12 months divided by its price.

Every input is compared with the average fund on that day. Economic data is used from the session after its date, as it is published later. These four series all start in 1999 and come from market prices, so they are not rewritten afterwards as growth or jobs figures are. The usual high-yield spread is left out: FRED now only gives three years of it. Fund valuations are left out: no free source shows what was known on each past day.

## How it decides

- **Two forecasters** with the same inputs, training and planner:
  - **Linear:** a plain linear model. The one to beat.
  - **Network:** version two's MuZero-style network (hidden state, learned model stepped forward three months).
- **Trust,** as in version two: forecasts count only as far as they were right on years left out of training.
- **Five choices each month:** equal weight, or moving 25%, 50%, 75% or 100% of the money into the third of funds with the best forecasts. There is no cash choice, as it does not try to time the market.
- **The planner** checks every path of the five choices over three months, after costs and a charge for the risk of differing from equal weight.
- Decisions at the first session of each month, filled at the next close, 0.10% fee and 0.02% slippage. No borrowing and no short positions.

## Check 1: fake data

**Fake markets:** real days since May 2006, returns and economic data together, shuffled in 21-day blocks. Each fund's average return is set to the same value, so no fund is a built-in winner. 15 years to learn, ten to trade. Two kinds of pattern are planted:
- **Straight:** funds with a stronger last three months drift up slightly against the others.
- **Bent:** the same, but only while the credit spread is below its one-year average, and reversed otherwise. A linear model cannot fully learn this one; it is the network's chance to show its worth.

Each is set so that a trader who knows the rule gains about 0.3 of Sharpe ratio over equal weight, using markets 2000-2039 and no model. **All tuning is done on markets 1000-1009.** The design is then frozen and scored once on 40 new ones (0-39). Version two used 20 and missed by little; 40 gives a clearer answer.

**A forecaster passes if:**
1. on the straight pattern, its average gain is at least half of the rule-knowing trader's, with a t-statistic above 2; **and**
2. with nothing planted, its average gain is between -0.05 and +0.05: it neither gambles nor sees the future.

**Which one goes on to real data, decided here and only here:** the network, if it passes and also beats the linear model on the bent pattern (average difference above zero, t above 2). Otherwise the linear model, if it passes. If neither passes, the work stops.

If the linear model goes on, it will be called what it is, a linear forecaster with a planner, not MuZero.

## Check 2: real data

The one that goes on is retrained each January on earlier data only, and trades from January 2010 to 24 December 2026, 17 years.

**It passes if all four hold, after costs, against equal weight of the same funds with the same monthly timing:**
1. a higher Sharpe ratio over the whole period;
2. the same with costs doubled;
3. a higher Sharpe ratio in both halves (to June 2018, and after);
4. the 90% bootstrap interval of the Sharpe difference lies above zero. A strategy with no skill passes this one about one time in twenty.

**"Promising, not proven":** 1 to 3 hold but not 4. This is not a pass.

**How likely a real edge is to be noticed:** an edge has to be quite strong to pass rule 4 even in 17 years. The information ratio is the yearly gain over equal weight divided by how much that gain varies.

| Information ratio | Chance of being noticed |
|---:|---:|
| 0.2 | 21% |
| 0.3 | 34% |
| 0.5 | 66% |
| 0.7 | 89% |

So a fail would not prove there is no edge, only that none could be shown.

**Reported, not part of the verdict:** the other forecaster, the linear model with the five price inputs only (does the economic data help?), SPY, Steady Core, and the average trust each year.

## Prediction (made before building)

- **Check 1:** the linear model passes. The network passes on the straight pattern but does not beat it on the bent one, so the linear model goes on.
- **Check 2:** fails, or at best "promising": a Sharpe ratio between 0.05 below and 0.10 above equal weight.
- **SPY:** a higher return than version three over these years.

## Afterwards

- **If check 2 is run,** whatever its result, the strategy is replayed on the dashboard from 2 January 2020 next to the others, labelled an experiment. This is for comparison and is not evidence.
- **If it passes,** it is traded on paper for at least three years before its live record is taken as evidence. Less says very little about an edge this size.
- **If it fails,** the result is written plainly and nothing is tuned on real data to rescue it. A version four would need a new source of information, not new settings.

## What this cannot show

Nothing here is an untouched test. The years 2010 to 2026 have been used many times in this project, for the sector funds, gold and bonds in particular, and I know broadly how these markets did. About 40 strategies have been tried here before, so one good result can be luck. Only live paper trading from now on is clean.

This is research on past data, not investment advice.

## Amendments

1. **2026-12-25, before any code was written or run.** The bent pattern depends on whether the credit spread is above its one-year average, but no input said so, so the network could not have learned it. Both forecasters now also get four inputs that are the same for every fund: how far each economic series is from its one-year average. A linear model cannot use them, as they do not change the ranking of funds.
2. **Same date, a detail left open above:** what is forecast is each fund's return above the average fund's, in units of its own volatility.
3. **Same date, after tuning on practice markets 1000-1009 only, before any new market or real data was tried.** The design is frozen:
   - Weight decay 80 instead of version two's 0.1, with 50 training rounds. Ten combinations were tried, most of them again with trust uncapped. The light setting overfitted: its forecasts pointed the right way but were trusted about three times too little.
   - Trust may go above 1, as heavy weight decay makes forecasts too small.
   - The planted drifts are 0.023 (straight) and 0.034 (bent) daily volatilities a day per unit of trend. The rule-knowing trader gains 0.30 from each on markets 2000-2039.
   - On the practice markets the gains were 0.10 (linear) and 0.14 (network) on the straight pattern, about 0.01 each on the bent one and -0.02 with nothing planted. The rule-knowing trader gained 0.35 on the straight one there, so **a fail of check 1 is likely**.

## Results

### Check 1: passed (2026-12-25)

Average gain in Sharpe ratio over equal weight on the 40 new fake markets, after costs:

| Pattern | Trader who knows the rule | Linear | Network |
|---|---:|---:|---:|
| Straight | +0.244 | **+0.137 (t 6.0)** | +0.144 (t 6.7) |
| Bent | +0.240 | +0.026 (t 1.8) | -0.006 (t -0.4) |
| None | 0.000 | **-0.024 (t -2.0)** | -0.041 (t -3.1) |

- **Both forecasters pass:** each caught over half of the straight pattern (0.122 was needed) and stayed within 0.05 of equal weight with nothing planted.
- **The network did not beat the linear model on the bent pattern** (difference -0.032, t -2.0). So **the linear model goes on to real data**, as the rules say.
- My warning in amendment 3 that a fail was likely was wrong: the ten practice markets had understated it.


### Check 2: failed (2026-12-25)

**The linear model held equal weight every month for 17 years, so it did not beat it.** January 2010 to 24 December 2026, after costs, returns above cash:

| | Sharpe | To June 2018 | After | Return a year | Worst fall |
|---|---:|---:|---:|---:|---:|
| Equal weight, same 34 funds | 0.506 | 0.518 | 0.497 | 6.2% | -31.9% |
| **Linear (the candidate)** | **0.506** | **0.518** | **0.497** | **6.2%** | **-31.9%** |
| Network | 0.500 | 0.490 | 0.511 | 6.1% | -31.9% |
| Linear, prices only | 0.476 | 0.510 | 0.448 | 5.8% | -34.0% |
| SPY | 0.745 | 0.886 | 0.648 | 12.0% | -33.8% |
| Steady Core, traded monthly | 0.822 | 0.890 | 0.768 | 9.4% | -19.1% |

- **All four conditions fail.** The difference from equal weight is exactly zero, also with costs doubled.
- **Why:** its forecasts were no use on left-out years. Its trust was 0.00 in 15 of the 17 yearly models. In 2017 (0.14) and 2018 (0.44) it had some, but too little to be worth the costs and risk of moving.
- **Economic data:** the model with prices only trusted itself more (2015 to 2019) and did worse for it. The economic data did not find a signal.
- **It is not a fault in the code:** with check 1's straight pattern planted in these same real prices, trust rises to between 0.7 and 1.9 in the four models tested from 2014 on (0.12 in the 2010 one).
- **What it means:** with these inputs, these funds hold no monthly ranking signal even as strong as the weak one planted, or it did not last. A weaker one could still exist and would not be noticed.

**Predictions, checked:** right that the linear model would go on, that check 2 would fail and that SPY would return more.

### On the dashboard

The rules promised a replay from 2 January 2020. As version three chose equal weight at every decision, the portfolio `equal_34_funds` ("34 Funds Equally (version three's choice)") uses the existing equal weight strategy. No trading code was added for a model that failed. It does not retrain, so it is not version three from 2027 on.

It turned $100,000 into $190,481 by 24 December 2026 (9.7% a year, Sharpe 0.49, worst fall -31.6%), against $154,458 for version two, $222,587 for Steady Core and $252,914 for SPY. It is ahead of version two because it holds more stocks (25 of the 34 funds are stock funds), not because of any forecast.

As set out above, nothing is tuned on real data to rescue it. A version four would need a new source of information.
