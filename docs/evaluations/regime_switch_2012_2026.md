# Pre-registration: switching between strategies by market conditions

Written on 2026-12-17, **before the strategy was built or run.** It fixes the rule, the data, the period and the test of success in advance. Any change after a run goes under Amendments at the end, with its reason, and counts as another trial.

**Status:** run on 2026-12-17 (after amendment 1). The verdict is under Results.

## The question

Can a strategy that **predicts which of six strategies will do best next month, from current market conditions**, beat holding SPY, and does the prediction add anything over simply blending the six?

This is the "MuZero Advanced" idea: an agent that changes strategy as the market changes. It's written here as a transparent rule rather than a neural network, so every switch can be explained, and because ~170 months of data are far too few to train a large model without fitting noise.

## What we already know (disclosed so it can't bias the result)

- On these six ETFs from December 2011 to November 2026 (`new_strategies_2011_2026.report.md`), every multi-asset strategy tested had a Sharpe ratio between 0.35 and 0.58, against 0.79 for SPY. Four of the six candidate strategies below were in that comparison, so their behaviour in this period has been seen.
- Strategy Bandit, which shifts money toward the strategies that did best recently (without looking at market conditions), has been paper trading on these six ETFs; its numbers have been seen.
- Because of the two points above, beating SPY here would need the switcher to pick far better than any of its parts. That is not expected.

## The rule (`regime_switch`, fixed settings)

- **Candidates:** the same six built-in strategies as Strategy Bandit, with default settings: equal weight, risk parity, momentum, trend filter, volatility-scaled trend and minimum variance. Using the same six makes the comparison with Strategy Bandit fair.
- **Market conditions** on each decision day, from the prices of the six ETFs only (nothing that wasn't known that day):
  - **Trend:** is the equal-weight mix of the six ETFs above its 200-day average? (up or down)
  - **Volatility:** is the mix's volatility over the last 21 days above its median over the training window? (calm or wild)
  - That gives four conditions: up-calm, up-wild, down-calm, down-wild.
- **Prediction:** over the previous 5 years (60 months), each candidate is simulated, rebalanced on the first session of each month. For every past month, the condition on its first session is recorded with each candidate's return that month. The predicted return of a candidate today is its average return in the past months that had today's condition.
- **Decision:** hold the candidate with the highest predicted return, at its own weights. If fewer than 6 past months had today's condition, hold an equal blend of all six instead.
- **Rebalancing:** monthly, on the first session of each month.

## Conditions (identical for every series)

- **Assets:** SPY, EFA, EEM, IEF, TLT, GLD (the platform's six-ETF universe).
- **Period:** 3 January 2012 to 8 December 2026, daily prices from Yahoo, adjusted for dividends. The switcher needs about seven years of history before its first decision (its strategies' own look-back, five training years and the 200-day average), loaded as warm-up; all six ETFs trade from November 2004.
- **Money and costs:** $100,000; fee 0.10% and slippage 0.02% of each trade; orders filled at the next day's close.
- **Risk rules:** none beyond the strategy (no drawdown kill switch, no daily freeze, weights up to 100%).
- **Cash** earns the 3-month T-bill rate.
- One evaluation run, `regime_switch_2012_2026.json`, with: the switcher; Strategy Bandit (default settings); an equal blend of the six (Strategy Bandit with learning rate 0); equal weight of the six ETFs. The platform compares every series with SPY.

## What counts as working

**Primary: beats SPY on a risk-adjusted basis** (the same test as `beat_spy_2012_2026.md`). All three are needed:
1. A higher Sharpe ratio than SPY.
2. A smaller maximum drawdown than SPY.
3. Both still hold with costs doubled.

**Does the prediction add anything?** Reported, and the main thing to learn here: the switcher's monthly returns minus the equal blend's, with a t-statistic. A t-statistic of at least 2 with a positive difference would mean the conditions predict which strategy wins. Also against Strategy Bandit.

**Secondary (reported, not part of the verdict):** how often each condition occurred and which candidate was picked; the number of switches a year; costs; results by year; the platform's walk-forward, bootstrap and deflated-Sharpe figures.

## Known weaknesses (written down now so they can't be explained away later)

- **Small sample:** 60 training months split four ways leaves about 15 months per condition, and fewer for the rarer ones. Averages of so few months are noisy.
- **One period:** 2012–2026 had few long bear markets, so the down conditions are rare.
- **Winner-takes-all:** holding one candidate concentrates the bet; a wrong pick costs a whole month.
- **Settings:** 200 days, 21 days and 5 years are standard choices, fixed now. No other settings will be tried for the verdict.

## Prediction (made before running)

The switcher **fails** the primary test: its Sharpe ratio is about 0.4–0.6, below SPY's, because its candidates all hold bonds, gold and non-US stocks, which lagged. Against the equal blend the difference is small and not significant (t-statistic well below 2), and it trades more, so after costs it is slightly worse. It switches six or more times a year.

## If it passes

It goes on paper trading for six months next to Strategy Bandit and the equal blend, with no changes, before anything else is decided.

## If it fails

The result is written plainly. The strategy stays in the library, marked as tested and failed, so it can still be studied and paper traded, but no variation is tried to rescue it.

## Amendments

1. **2026-12-17, before any result was seen:** the first run stopped while loading prices, before any simulation. The platform's sensitivity check also runs each strategy with its settings varied, and the switcher's 8-year training variant needs prices from 2002, before GLD and EEM existed. The run is repeated with the sensitivity check off (`"sensitivity": false`). That check and the walk-forward figures that depend on it were secondary and are dropped. Nothing in the rule, the data or the verdict test changes.

## Results (added 2026-12-17, after the run)

**The test fails.** From January 2012 to December 2026, after costs, the switcher's Sharpe ratio was **0.43** against SPY's **0.79**. Its worst fall was smaller (−24.8% against −33.7%), but the primary test needs both, and with costs doubled its Sharpe falls to 0.36. Full report: `regime_switch_2012_2026.report.md`.

| 2012–2026, after costs | Per year | Volatility | Sharpe | Worst fall | Turnover a year |
|---|---:|---:|---:|---:|---:|
| Market-conditions switcher | +5.7% | 10.1% | 0.43 | −24.8% | 6.1 |
| Strategy Bandit | +5.9% | 7.4% | 0.58 | −13.2% | 1.7 |
| Equal blend of the six strategies | +5.6% | 7.2% | 0.56 | −14.8% | 1.5 |
| Equal weight of the six ETFs | +6.2% | 9.5% | 0.50 | −24.1% | 0.3 |
| SPY | +14.3% | 16.6% | 0.79 | −33.7% | – |

**Did the prediction add anything? No.** On monthly returns, the switcher minus the equal blend averaged +0.25 points a year with a t-statistic of **0.23**; against Strategy Bandit, −0.05 points (t −0.05). It earned about the same as the blend while taking 40% more risk and trading four times as much, so its Sharpe ratio was lower. Against SPY it trailed by 8.5 points a year (t −2.98).

What it did: the four conditions occurred in 84 (up-calm), 52 (up-wild), 14 (down-calm) and 30 (down-wild) of 180 months. It picked momentum in 67 months, risk parity in 51, equal weight in 29, minimum variance in 12, volatility-scaled trend in 4 and the trend filter in 2, and held the equal blend in 15 because a condition was too rare. It switched 6.1 times a year. Its worst year was 2022 (−17.7%), when stocks and bonds fell together and the past averages pointed the wrong way.

**The predictions, checked:**
- Fails the primary test with a Sharpe ratio of about 0.4–0.6: **right** (0.43).
- Small, insignificant difference from the equal blend: **right** (t 0.23).
- Slightly worse than the blend after costs: **right** on risk-adjusted terms (Sharpe 0.43 against 0.56); its annual return was about the same.
- Six or more switches a year: **right** (6.1).

**What this says:** knowing whether the market is trending and calm didn't tell which of these strategies would win the next month. The same strategies won and lost in every condition, so switching added trading costs and concentration without adding return. As pre-registered, the strategy stays in the library marked as tested and failed, and no variation is tried to rescue it.

This is research on past data, not investment advice.
