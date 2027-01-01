# Pre-registration: four new strategies

Written on 2026-12-19, **before any of them was built or run.** It fixes the rules, data, periods and pass marks. Any change after a run goes under Amendments, with its reason, and counts as another trial.

**Status:** run on 2026-12-19 (see amendment 1). The verdicts are under Results.

Four strategies tested at once means four chances to pass by luck, on top of the many already tried in this project. One narrow pass among them would be weak evidence.

Common to all: prices from Yahoo adjusted for dividends; 0.10% fee and 0.02% slippage on every trade; decisions after a close, filled at the next close; no borrowing; cash earns the 3-month T-bill rate (FRED DTB3) unless stated. "**The SPY test**" means a higher Sharpe ratio than SPY **and** a smaller worst fall, both still true with costs doubled.

## 1. MuZero Advanced (`muzero_ensemble`)

**Idea:** the three trained copies differ only by luck of training, so averaging them should cancel some of that luck. Nothing is retrained.

**Rule, every day:**
- Ask each of the three trained copies (150 searches each, as trained) for its portfolio, given the current holdings, and average the three.
- Multiply by min(1, 10% ÷ the mix's annualised volatility over the last 21 days). The rest is cash.

**Test:** SPY, EFA, EEM, IEF, TLT, GLD; 1 November 2023 to 8 December 2026 (after the copies' training and selection data); daily. Compared with today's agent (copy 1), equal weight and SPY.

**Pass mark:** the SPY test. **Is it an improvement?** Only if its Sharpe ratio beats both today's agent and equal weight.

**Already seen:** to November 2026, the copies' Sharpe ratios were 0.40, 0.75 and −0.15, equal weight 0.95, SPY 1.11. So this is not a fresh test.

**Prediction:** fails the SPY test, with a Sharpe ratio around 0.5–0.8. Better than copy 1, worse than equal weight, with a smaller worst fall than either.

## 2. Downtrend Short (custom code, `downtrend_short`)

**Idea:** make money when the market falls, only in confirmed downtrends, without short selling.

**Rule, every day:** if SPY is below its 200-day average **and** its 50-day average is below its 200-day average, hold 100% SH (a fund that moves opposite to the S&P 500 each day). Otherwise hold cash.

**Test:** 1 June 2007 to 30 December 2011 (SH started in June 2006) and 3 January 2012 to 8 December 2026. Compared with always holding SH, and SPY.

**Pass mark:** over both periods joined, the average monthly return above T-bills is positive with a t-statistic of at least 2. Beating SPY isn't the aim: this strategy is meant to earn when SPY loses.

**Also reported:** 2008, 2020 and 2022; how often it was invested; each period alone.

**Already seen:** Market Hedge, which holds SH below a trend line and SPY above it, has trailed SPY since 2020. SPY's crashes and their dates are known.

**Prediction:** fails. It gains in 2008, loses in the sharp rebounds of 2009, 2020 and 2022–23, and loses slightly overall since 2012.

## 3. Swing Pullback (custom code, `swing_pullback`)

**Idea:** buy short dips inside longer uptrends and sell the recovery days or weeks later.

**Rule, every day, for each of the nine original sector funds (XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY):**
- **Buy** when it's above its 200-day average and its 5-day RSI is below 30.
- **Sell** when its 5-day RSI is above 60, it closes below its 200-day average, or it has been held for 20 trading days.
- Each open position gets 20% of the money; with more than five open, all are scaled to total 100%. The rest is cash.

The code sees prices, not its own positions, so it works out which trades are open by replaying the rule over the last 120 trading days.

**Test:** 1 March 2000 to 30 December 2011 and 3 January 2012 to 8 December 2026.

**Pass mark:** the SPY test in **both** periods.

**Also reported:** the t-statistic of monthly returns above T-bills, number of trades, average holding time, share of days invested, costs.

**Already seen:** sector momentum on these funds failed (Sharpe 0.51 in 2012–2026). This rule hasn't been tried here.

**Prediction:** fails. It's in cash most of the time, so its worst fall is small, but costs and the one-day delay eat the bounce: 2–5% a year and a Sharpe ratio below SPY's in 2012–2026. It may pass in 2000–2011, when SPY went nowhere.

## 4. Quality Value (`quality_value`)

**Idea:** cheapness alone didn't work here. Cheap companies that are also profitable, not overloaded with debt and not collapsing in price might.

**Rule, every month-end, among today's S&P 500 members with a cheapness score** (the valuation agent's, `valuation-v1.1`, unchanged):
- **Profitable:** after-tax return on capital of at least 10%. Financials: net income ÷ equity of at least 10%.
- **Debt:** net debt at most 3 times operating profit. Financials are exempt, because debt is their business.
- **Not collapsing:** 12-month return, skipping the latest month, of at least −10%.
- Hold the 20 highest cheapness scores that qualify, at most 5 from one sector, 5% each. Unfilled places stay in cash (earning nothing in the historical test). A missing figure counts as not qualifying.

**Test:** monthly from January 2012 to the last finished session, from SEC figures as first filed and prices up to each date, bought at the close of the next session.

**Control:** an equal share of every S&P 500 stock scored that month. It has the same survivorship bias and equal weighting, so any difference comes from the picks.

**Pass mark:** the monthly return above the **control**, after costs, is positive with a t-statistic of at least 2.

**Also reported:** against SPY (Sharpe ratio and worst fall, monthly), by year, the number qualifying, turnover.

**Already seen:** the cheapest 30 of 565 stocks made 18.3% a year in 2012–2026 (Sharpe 0.95, worst fall −37.4%), the most expensive 30 made 16.7%, SPY 14.2% (0.98). These are the same stocks and years, so only the added filters are new.

**Known weakness:** only today's S&P 500 members are included. Companies that failed or were removed are missing, so the raw return looks better than reality. Firms with negative equity can be left out wrongly.

**Prediction:** beats SPY on raw return, because of the bias, and fails the pass mark: within 2 points a year of the control, t-statistic below 1.5.

## If one passes

Paper trade it unchanged for at least six months before deciding anything else.

## If one fails

The result is written plainly and shown in its library entry. It stays available to study and paper trade. No variation is tried to rescue it.

## Amendments

1. **2026-12-19, before any Swing Pullback result was looked at:** its early run stopped while loading prices. The rule needs 320 trading days of history and the sector funds started in December 1998, so the early period starts on 1 May 2000 instead of 1 March 2000. Nothing else changes.

## Results (added 2026-12-19, after the runs)

**All four fail their pass marks.** All figures are after costs.

### 1. MuZero Advanced: fails, and is no improvement

| Nov 2023 – Dec 2026 | Per year | Volatility | Sharpe | Worst fall | Sharpe at 2× costs |
|---|---:|---:|---:|---:|---:|
| MuZero Advanced | +6.0% | 5.2% | 0.31 | −6.0% | 0.20 |
| MuZero Agent (copy 1) | +7.9% | 12.8% | 0.32 | −14.0% | 0.30 |
| Equal weight | +14.0% | 11.0% | 0.86 | −11.6% | 0.84 |
| SPY | +20.5% | 15.8% | 0.98 | −18.8% | – |

It took less than half of copy 1's risk, with a much smaller worst fall, but earned barely more than cash (4.3% a year). Averaging steadied the agent; it didn't make it smarter. Report: `muzero_ensemble_2023_2026.report.md`.

Prediction: fails, better than copy 1, worse than equal weight, Sharpe 0.5–0.8, smallest worst fall. **Right** on failing, equal weight and the worst fall; **wrong** on the Sharpe ratio (0.31) and on beating copy 1.

### 2. Downtrend Short: fails

Over both periods (235 months) it lost **3.5% a year** against T-bills on average, t-statistic **−1.53**.

| | Per year | Sharpe | Worst fall | Time invested |
|---|---:|---:|---:|---:|
| Jun 2007 – Dec 2011 | −2.2% | −0.02 | −49.3% | 40% |
| Jan 2012 – Dec 2026 | −2.6% | −0.54 | −37.6% | 10% |
| Always holding SH, 2012–2026 | −12.7% | −0.83 | −87.7% | 100% |

It made +35.0% in 2008 (SPY −36.8%) but lost 20.3% in 2020, because the signal came after the crash and it was short in the rebound, and made only +3.0% in 2022. Its monthly returns had a correlation of −0.58 with SPY's. Reports: `downtrend_short_2007_2011.report.md`, `downtrend_short_2012_2026.report.md`.

Prediction: fails, gains in 2008, loses in the rebounds of 2009, 2020 and 2022–23, loses slightly since 2012. **Right**, except that 2022 was slightly positive.

### 3. Swing Pullback: fails in both periods

| | Per year | Sharpe | SPY's Sharpe | Worst fall | Sharpe at 2× costs | Sharpe before costs |
|---|---:|---:|---:|---:|---:|---:|
| May 2000 – Dec 2011 | +3.7% | 0.26 | 0.03 | −12.7% | **−0.05** | 0.57 |
| Jan 2012 – Dec 2026 | +4.1% | 0.37 | 0.79 | −11.0% | 0.01 | 0.74 |

In the early period it beat SPY at normal costs but not with costs doubled, which the pass mark requires. In the recent one it trailed clearly. Monthly returns above T-bills had t-statistics of 1.03 and 1.69. It made 476 and 753 trades, held for about 7 trading days each, with 21% and 28% of the money invested on average. **Costs took 2.1% and 2.5% a year**, about half of what it earned over cash before costs. Reports: `swing_pullback_2000_2011.report.md`, `swing_pullback_2012_2026.report.md`.

Prediction: 2–5% a year, below SPY recently, costs eat the bounce, might pass early. **Right**; the early period came close and failed on doubled costs.

### 4. Quality Value: fails

| Feb 2012 – Dec 2026, monthly | Per year | Volatility | Sharpe (over 0%) | Worst fall |
|---|---:|---:|---:|---:|
| Quality Value | +15.1% | 18.2% | 0.87 | −38.2% |
| Control: every scored S&P 500 stock | +17.4% | 15.5% | 1.12 | −27.4% |
| SPY | +14.2% | 14.8% | 0.98 | −23.8% |

It trailed the control by **1.5 points a year** on average, t-statistic **−0.82**. It beat SPY's return but with more risk, and the control, with no picking at all, beat both; that gap over SPY is survivorship and equal weighting, not skill. It lagged by 4.8 points a year in 2012–2020 (t −2.21) and led by 3.5 since 2021 (t 1.09, not distinguishable from luck). On average 192 of 431 scored stocks qualified and 32% of the portfolio changed a month. One of 565 SEC files was unavailable (ICICI Bank, not an S&P 500 member). Report: `quality_value.report.md`.

**Correction, 2026-12-26: nothing changes.** Yahoo's prices were wrong on two spin-off days: Danaher (5 July 2016, a false +61%) and Ventas (18 August 2015, a false -24%). They are now corrected in the price loader and this test was rerun with the same rules. Quality Value held neither company, so its result is identical; the control moves by less than 0.01 points a year. A scan of every stock's prices since December 2007 found no other clear error of these two kinds.

Prediction: beats SPY on raw return, within 2 points of the control, t below 1.5, fails. **Right.**

### Check

A separate recalculation without the platform's trading code matched the two custom strategies: Downtrend Short −2.1% and −2.6% a year, Swing Pullback +3.8% and +4.1%.

### What this says

- **MuZero:** a steadier version of an agent without an edge still has no edge. Better training data or a different question would be needed, not more averaging.
- **Shorting:** waiting for a confirmed downtrend gives up the crash and catches the rebound.
- **Swing trading:** there may be a small effect before costs, but frequent trading hands it to fees.
- **Undervalued stocks:** adding quality filters didn't rescue the valuation score.

This is research on past data, not investment advice.
