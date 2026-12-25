# Pre-registration: Minimum Variance with Ledoit-Wolf shrinkage

Written on 2026-12-25, **before the option was built or run.** It fixes the rule, the data, the periods and the pass mark. Any change after a run goes under Amendments, with its reason, and counts as another trial.

**Status:** run on 2026-12-25 (see amendment 1). **It failed.** The verdict is under Results.

## The question

Does estimating risk with Ledoit-Wolf shrinkage, instead of the plain sample covariance, make the Minimum Variance strategy better? Nothing else changes between the two.

Minimum Variance is used because it relies on the covariance more than any other strategy here.

## What we already know (disclosed so it can't bias the result)

- On five ETFs, Ledoit-Wolf forecast the next month's covariance about 5% better (`docs/planning/reference_repositories_2026_12.md`). No portfolio was built from it.
- Plain Minimum Variance on six ETFs has been run here before. On the 14 ETFs below it has not.

## The rule (`min_variance` with `shrink` on, fixed settings)

- **Estimate:** the covariance of the last 126 daily returns, pulled towards a matrix with equal variances and no correlations. The formula sets how far (Ledoit and Wolf, 2004, the version in scikit-learn and PyPortfolioOpt's default).
- **Weights:** the long-only mix with the lowest estimated volatility, at most 40% in one ETF, always fully invested.
- **Rebalancing:** monthly. 126 days and 40% are the strategy's existing defaults. No other setting will be tried.
- **Assets (14):** the nine original US sector funds (XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY), EFA, EEM, IEF, TLT and GLD. All existed by November 2004, so none was picked for surviving or for later success as a stock would be. Shrinkage matters more with more assets, so six would be a weak test.

## Conditions

| Run | File | Period |
|---|---|---|
| Early | `ledoit_wolf_2005_2011.json` | 1 Jun 2005 to 30 Dec 2011 |
| Recent | `ledoit_wolf_2012_2026.json` | 3 Jan 2012 to 8 Dec 2026 |

$100,000; fee 0.10% and slippage 0.02% of each trade; orders filled at the next day's close; no other risk rules. Compared with plain Minimum Variance (the control), equal weight in the same 14 ETFs, and SPY.

## What counts as working

**Primary: is shrinkage better?** In **both** periods, after costs, against the plain version:
1. lower volatility (what the strategy tries to minimise),
2. a Sharpe ratio at least as high, also with costs doubled.

**Worth using:** volatility is also at least 2% lower in relative terms (for example 6.00% to 5.88%) in both periods. A smaller gain passes but makes no practical difference.

**Secondary: is it a useful portfolio?** In both periods, a higher Sharpe ratio and a smaller worst fall than SPY.

**Reported only:** annual return, turnover, costs, and the 95% interval of the Sharpe difference against SPY. The sensitivity check is off, because it would try other settings.

## Prediction (made before running)

The gain is tiny: volatility within 2% of the plain version in both periods, with lower turnover. With 126 days for 14 assets and a 40% cap, the plain estimate is already decent. I expect "worth using" to **fail**. It earns less than SPY in 2012-2026, with much smaller falls.

## Whatever the result

One paper portfolio is created with this rule, because it was asked for, and it is labelled with the verdict. If shrinkage fails, no other window, cap or asset list is tried to rescue it.

## Amendments

1. **2026-12-25, before any 2012-2026 result was seen:** the first two attempts at the recent run stopped with an error and gave no result. The price cache held the sector funds' first and last years but not those between, and it was treated as complete. `load_history` now downloads again when cached prices have a hole. No rule, setting, asset or pass mark changed. Every earlier report in this folder has the full number of trading days, so none was affected.

## Results (added 2026-12-25, after the runs)

**Shrinkage fails the primary test.** It was slightly worse in 2005-2011, and its gain in 2012-2026 is too small to matter. Full reports: `ledoit_wolf_2005_2011.report.md` and `ledoit_wolf_2012_2026.report.md`.

| After costs | Per year | Volatility | Sharpe | Worst fall | Sharpe at 2x costs | Turnover a year |
|---|---:|---:|---:|---:|---:|---:|
| **2005-2011: Ledoit-Wolf** | +8.7% | 6.5% | 1.02 | -12.2% | 0.99 | 1.87 |
| Plain | +9.0% | 6.4% | 1.08 | -11.1% | 1.04 | 2.00 |
| Equal weight, same ETFs | +7.0% | 18.4% | 0.36 | -43.3% | - | 0.50 |
| SPY | +2.7% | 23.6% | 0.15 | -55.2% | - | - |
| **2012-2026: Ledoit-Wolf** | +5.4% | 6.4% | 0.58 | -18.1% | 0.54 | 2.01 |
| Plain | +5.3% | 6.5% | 0.57 | -18.3% | 0.53 | 2.20 |
| Equal weight, same ETFs | +10.1% | 12.1% | 0.72 | -27.5% | - | 0.37 |
| SPY | +14.3% | 16.6% | 0.79 | -33.7% | - | - |

- **Primary: fail.** Volatility and Sharpe were both worse in 2005-2011.
- **Worth using: fail.** A separate recalculation without the trading code gives volatility 1.6% higher in 2005-2011 (95% interval -0.4% to +4.0%) and 0.3% lower in 2012-2026 (-0.6% to -0.1%), against the 2% needed.
- **Secondary: fail.** Minimum Variance beat SPY's Sharpe in 2005-2011 but not in 2012-2026, with or without shrinkage. Its worst falls were much smaller in both.
- **Turnover** was 7-9% lower with shrinkage: real, but worth about 0.02% a year in costs.

**Predictions, checked:** right on the tiny gain, lower turnover, "worth using" failing and less money than SPY after 2012. I had not predicted that it would do worse in 2005-2011.

**What this says:** better covariance forecasts did not become a better portfolio. 126 days for 14 funds is already enough data, and the 40% cap limits the damage a noisy estimate can do. Shrinkage is meant for many more assets than days, such as hundreds of stocks; that would be a different test.

**The portfolio:** `min_variance_lw` was created on 2026-12-25 as an experiment and replayed from 2 January 2020. It is a comparison, not a recommendation. The option stays off by default.

This is research on past data, not investment advice.
