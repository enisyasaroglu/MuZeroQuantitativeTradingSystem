# Pre-registration: half Steady Core, half Multi-Speed Trend

Written on 2026-12-25, **before the mix was built or run.** It fixes the rule, the data, the periods and the pass mark. Any change after a run goes under Amendments, with its reason, and counts as another trial.

**Status:** run on 2026-12-25. **It failed.** The verdict is under Results.

## The question

Does adding trend following to Steady Core give more return per unit of risk than Steady Core alone? A lower return than SPY is expected and is not a failure.

## What we already know (disclosed so it can't bias the result)

- Steady Core has been tested in both periods: Sharpe 0.51 in 2005-2011 and 0.85 in 2012-2026, against 0.16 and 0.79 for SPY (`steady_core.md`).
- Multi-Speed Trend on these six ETFs returned 4.2% a year with 4.4% volatility and a Sharpe of 0.31 in 2020-2026 (`all_strategies_2020_2026.md`). It has not been run on them before 2020.
- The mix has not been run in any period. So this is a weak out-of-sample test: both parts were chosen knowing some of their results.

**Why beating SPY is not enough:** Multi-Speed Trend holds a lot of cash. Mixing it in will make falls smaller even if it adds nothing, just by holding less. Holding cash does not raise the Sharpe ratio, so the comparison that matters is the Sharpe ratio against Steady Core alone.

## The rule (`blend` with only `steady_core` and `multi_trend` on)

- **Half the money, Steady Core:** 20% GLD; 80% SPY, cut when SPY's 21-day volatility is above 15%.
- **Half the money, Multi-Speed Trend:** SPY, EFA, EEM, IEF, TLT and GLD, each held by how many of its 1, 3 and 12-month trends are up, sized to 10% volatility, at most 40% each, long only.
- **Cash:** whatever is not invested, earning the 3-month T-bill rate.
- **Rebalancing:** monthly. Both parts keep their default settings. No borrowing or shorting.

50/50 is the plain equal split. No other split, setting or asset list will be tried.

## Conditions

| Run | File | Period |
|---|---|---|
| Early | `core_trend_2005_2011.json` | 1 Dec 2005 to 30 Dec 2011 (GLD starts in November 2004 and the trend rule needs a year) |
| Recent | `core_trend_2012_2026.json` | 3 Jan 2012 to 8 Dec 2026 |

$100,000; fee 0.10% and slippage 0.02% of each trade; orders filled at the next day's close; no other risk rules. Compared with Steady Core alone, Multi-Speed Trend alone and SPY.

## What counts as working

**The mix passes only if both hold in both periods, after costs, and with costs doubled:**
1. **Against SPY:** a higher Sharpe ratio, and a smaller worst fall.
2. **Against Steady Core alone:** a higher Sharpe ratio. If this fails, trend does not earn its place and Steady Core alone is the better choice.

**Strong evidence:** the 95% bootstrap interval of the Sharpe difference against Steady Core lies above zero in both periods.

**Reported, not part of the verdict:** yearly return, worst fall against Steady Core, costs, turnover. The sensitivity check is off, because it would try other settings.

## Prediction (made before running)

It **fails** overall. It beats SPY on both counts in 2005-2011, and beats Steady Core there. In 2012-2026 its worst fall is much smaller than SPY's, at about 12%, but its Sharpe ratio is about 0.75, below Steady Core's 0.85. It returns about 8% a year there.

## If it passes

A paper portfolio is created and left unchanged for at least six months. That can show it behaves as expected, not that it has an edge.

## If it fails

The result is written plainly. No portfolio is created and no other split is tried to rescue it.

## Amendments

None.

## Results (added 2026-12-25, after the runs)

**The mix fails.** It passed in 2005-2011, but in 2012-2026 its Sharpe ratio was below Steady Core's and no better than SPY's. Full reports: `core_trend_2005_2011.report.md` and `core_trend_2012_2026.report.md`.

| After costs | Per year | Volatility | Sharpe | Worst fall | Sharpe at 2x costs |
|---|---:|---:|---:|---:|---:|
| **2005-2011: the mix** | +6.3% | 7.6% | 0.61 | -12.9% | 0.58 |
| Steady Core | +7.1% | 13.2% | 0.45 | -26.4% | 0.44 |
| Multi-Speed Trend | +5.3% | 4.4% | 0.77 | -3.8% | 0.68 |
| SPY | +2.0% | 24.4% | 0.13 | -55.2% | - |
| **2012-2026: the mix** | +7.1% | 7.0% | 0.78 | -10.0% | 0.74 |
| Steady Core | +11.4% | 11.4% | 0.85 | -19.1% | 0.84 |
| Multi-Speed Trend | +2.8% | 4.1% | 0.29 | -8.8% | 0.18 |
| SPY | +14.3% | 16.6% | 0.79 | -33.7% | - |

- **Against SPY: fail.** The worst fall was much smaller in both periods, but in 2012-2026 the Sharpe ratio was 0.78 against 0.79 (0.74 with costs doubled).
- **Against Steady Core: fail.** Better in 2005-2011 (0.61 against 0.45), worse in 2012-2026 (0.78 against 0.85).
- **Strong evidence: no.** The 95% interval of the Sharpe difference against Steady Core is -0.03 to +0.33 in 2005-2011 and -0.21 to +0.06 in 2012-2026.

**Was the smaller fall only from holding cash?** Mostly, in 2012-2026. Steady Core diluted with cash to the same volatility would have made 7.7% a year with a worst fall of -11.9%, against 7.1% and -10.0% for the mix.

**Why trend did not help after 2012:** it made only 1.1% a year above cash, and trading costs took about a quarter of its Sharpe ratio (0.40 before costs, 0.29 after). Being long only, it could not profit from falling bonds in 2022.

**Predictions, checked:** right on failing overall, on passing in 2005-2011, and on a Sharpe below Steady Core's after 2012 (predicted 0.75, was 0.78). Its return was lower than predicted (7.1%, not 8%) and its worst fall smaller (-10.0%, not -12%).

**Check:** a separate recalculation without the platform's trading code gave the same Sharpe ratios to within 0.01, and the same returns and worst falls to within 0.1 percentage points.

**What follows, as set out above:** no portfolio is created and no other split is tried. Steady Core alone remains the better choice of the two.

This is research on past data, not investment advice.
