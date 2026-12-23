# Pre-registration: Steady Core (volatility-managed SPY plus gold)

Written on 2026-12-19, **before the strategy was built or run.** It fixes the rule, the data, the periods and the pass mark. Any change after a run goes under Amendments, with its reason, and counts as another trial.

**Status:** run on 2026-12-19 (see amendment 1). The verdict is under Results.

## The question

Does 80% volatility-managed SPY plus 20% gold give more return per unit of risk than SPY, with smaller falls? The aim is **not** a higher raw return.

## What we already know (disclosed so it can't bias the result)

This is a weak out-of-sample test, because both parts were chosen after seeing how they behaved:
- Volatility-managed SPY, with these settings, had a Sharpe ratio of 0.82 against SPY's 0.79 in 2012–2026, and a worst fall of −22.7% against −33.7% (`beat_spy_2012_2026.md`).
- GLD's return, volatility and worst fall have been seen since 2004, 2012 and 2021. Since November 2004 its monthly correlation with SPY was 0.09, and it rose about 24% in the 2007–2009 crash.
- The mix itself, its fixed-weight version and volatility-managed SPY before 2012 have not been tested here.

## The rule (`steady_core`, fixed settings)

- **Gold:** 20% in GLD, always.
- **Core:** 80% × min(1, 15% ÷ SPY's annualised volatility over the last 21 days) in SPY. This is the same volatility rule and settings as candidate B.
- **Cash:** whatever the core doesn't invest, earning the 3-month T-bill rate.
- **Rebalancing:** monthly, on the first session of each month. No borrowing, shorting or stock picking.

80/20 was chosen as a round number. No other split or volatility setting will be tried.

## Conditions (identical for every series)

| Run | File | Period | Contains |
|---|---|---|---|
| Recent | `steady_core_2012_2026.json` | 3 Jan 2012 to 8 Dec 2026 | A strong stock market and a poor spell for gold |
| Early | `steady_core_2005_2011.json` | 1 Apr 2005 to 30 Dec 2011 | The 2008 crash and a strong spell for gold |

- Two runs, because the platform allows 15 years a run. The early one starts once GLD (from November 2004) has enough warm-up.
- $100,000; fee 0.10% and slippage 0.02% of each trade; orders filled at the next day's close; no risk rules beyond the strategy.
- **Compared with:** SPY; plain 80% SPY and 20% gold (the same strategy with the volatility rule off); and the volatility rule with no gold (gold 0%, core 100%), to show what each part adds.

## What counts as working

**Primary.** In **both** periods, after costs, Steady Core must have:
1. a higher Sharpe ratio than SPY,
2. a smaller maximum drawdown than SPY,
3. both still true with costs doubled.

**Strong evidence:** the 95% bootstrap interval of the Sharpe difference against SPY lies above zero in both periods.

**Does the volatility rule earn its place?** It does if Steady Core has a higher Sharpe ratio than the plain 80/20 mix in both periods. If not, the simpler mix is the better choice, whatever the primary verdict.

**Reported, not part of the verdict:** annual return, results by year, costs and turnover. The platform's sensitivity check is off, because it would try other splits.

## Known weaknesses

- Gold's low correlation with stocks isn't guaranteed, and it pays no income.
- The volatility rule reacts late to sudden crashes and can miss rebounds.
- Two periods are only two samples, and the early one was unusually good for gold.

## Prediction (made before running)

It **passes** the primary test in both periods, easily in 2005–2011 and narrowly in 2012–2026. It doesn't reach strong evidence in 2012–2026. It returns about 11% a year in 2012–2026, below SPY's 14.3%, and more than SPY in 2005–2011. The volatility rule beats the plain mix in the early period but makes little difference in the recent one.

## If it passes

Paper trade it unchanged for at least six months. Six months can show that it behaves as expected, not that it has an edge.

## If it fails

The result is written plainly and no other split is tried to rescue it.

## Amendments

1. **2026-12-19, after the first 2005–2011 results were seen:** FRED refused the T-bill download (HTTP 403), so that run, and three identical repeats, used a 0% rate: cash earned nothing and Sharpe ratios weren't over T-bills as planned. They are invalid. The valid run uses the same FRED series (DTB3) from a file this project had saved on 17 December, on identical prices (same data SHA-256). No rule, setting or pass mark changed. The invalid run also met the primary test (Sharpe 0.66 against 0.25 for SPY). The 2012–2026 run had the correct rate from the start.

## Results (added 2026-12-19, after the runs)

**Steady Core passes the primary test in both periods.** It is not strong evidence, because the recent Sharpe advantage can't be told apart from luck. It made less money than SPY in 2012–2026. Full reports: `steady_core_2012_2026.report.md` and `steady_core_2005_2011.report.md`.

| 2012–2026, after costs | Per year | Volatility | Sharpe | Worst fall | Sharpe at 2× costs | Sharpe minus SPY's, 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| **Steady Core** | +11.4% | 11.4% | **0.85** | **−19.1%** | 0.84 | −0.13 to +0.25 |
| Plain 80% SPY, 20% gold | +12.8% | 13.8% | 0.82 | −27.9% | 0.82 | −0.09 to +0.15 |
| Volatility rule, no gold | +12.5% | 13.4% | 0.82 | −22.7% | 0.81 | −0.11 to +0.18 |
| SPY | +14.3% | 16.6% | 0.79 | −33.7% | – | – |

| 2005–2011, after costs | Per year | Volatility | Sharpe | Worst fall | Sharpe at 2× costs | Sharpe minus SPY's, 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| **Steady Core** | +8.0% | 12.8% | **0.51** | **−26.4%** | 0.50 | +0.02 to +0.67 |
| Plain 80% SPY, 20% gold | +7.0% | 19.2% | 0.34 | −44.4% | 0.34 | +0.02 to +0.36 |
| Volatility rule, no gold | +4.4% | 15.0% | 0.23 | −35.8% | 0.22 | −0.18 to +0.34 |
| SPY | +3.1% | 23.4% | 0.16 | −55.2% | – | – |

**Strong evidence: no.** The interval lies above zero in 2005–2011 but includes zero in 2012–2026.

**Does the volatility rule earn its place? Yes, by the rule set in advance:** its Sharpe ratio beat the plain mix in both periods, clearly in the early one (0.51 against 0.34) and barely in the recent one (0.85 against 0.82). Its steadier benefit is the smaller worst fall.

**Where it helped and hurt:** 2008 −17.8% (SPY −37.7%) and 2022 −11.0% (SPY −18.7%). In 2020 it made +8.4% against +17.9%, because it cut back after the crash and missed part of the rebound; in 2013, when gold fell, +17.2% against +32.3%. The volatility rule cut SPY in 54 of 180 months in the recent period and 45 of 81 in the early one.

**Predictions, checked:** all right: passes both, easily in the early period and narrowly in the recent one; no strong evidence in 2012–2026; about 11% a year there (11.4%); more than SPY in 2005–2011; the volatility rule matters early and little recently.

**Check:** a separate recalculation without the platform's trading code gave 11.3% a year, Sharpe 0.85 and −19.1% for 2012–2026, and 8.2%, 0.52 and −26.1% for 2005–2011 (it uses one average cash rate, so small differences are expected).

**What this says:** the mix delivered its aim, a smoother ride. It isn't proof of an edge: both parts were chosen knowing how they had behaved, and gold was unusually strong in 2005–2011. Next step, as set out above: paper trading, unchanged.

This is research on past data, not investment advice.
