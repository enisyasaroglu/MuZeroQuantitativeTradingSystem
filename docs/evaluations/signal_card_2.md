# Signal card 2: three-month fund flows

**Status:** written and approved on 2027-01-01, before the signal was scored, and fixed from then on. Until then only its data, coverage, balance and trading had been looked at. Rules: [signal_test.md](signal_test.md).

## The idea

When investors rush into a fund, they can push the prices of what it holds above what they are worth. Those prices then tend to slip back. **Funds with the heaviest inflows over the last three months should do worse next month than funds with outflows.**

**Who loses if it works:** investors who buy what has become popular, and pay too much for it.

## The formula

1. **Daily flow** = the change in the fund's number of shares that day (as a log change). A fund creates shares when money comes in and cancels them when it leaves.
2. **Error rule:** each daily change is limited to between −0.20 and +0.20.
3. **Signal** = the sum of the last 63 daily flows, up to the next-to-last session of the month.
4. **Direction:** low means higher returns (−1).

## The data

- **Source:** daily shares outstanding from the fund companies' own download files: iShares (20 funds) and State Street (11 funds).
- **Funds (31 of 34):** all except DBC, USO and FXE, for which no free daily counts were found.
- **Treated as public** one session later, on the last session of the month. The fund is then chosen on the first session of the new month and bought at the next close.
- **Period:** 311 months, January 2001 to November 2026. It starts with 10 funds, and has 19 at the start of 2005, 29 in 2007 and 31 from 2012.
- **Share splits:** five State Street funds (XLB, XLE, XLK, XLU, XLY) split two for one on 2025-12-05, and their earlier counts are doubled. No other unadjusted split was found.
- **Not shared:** iShares allows personal, non-commercial use only. The data stays in `data/raw/`, which is not in Git. The code, the file's fingerprint (SHA-256) and the result are published.

## Choices made before seeing any result

| Choice | Why |
|---|---|
| **Three months** | One-month flows trade 13.9 times the money a year, over the limit of 10. Twelve months is further from the published study, which used monthly flows |
| **A limit on each day, not removing bad days** | A false drop and its return cancel out, and the rule never needs to know the future. In May 2004 Singapore's count falls from 13.75 to 0.65 million for 12 sessions, then returns. Limited, that month reads −0.22 and the next −0.03 |
| **0.20 as the limit** | It touches 337 days across all funds and years, 293 of them before 2010. Trading is almost the same with 0.10 or with no limit |
| **Next-to-last session** | State Street's sector files were one session behind when checked, so the last day's count may not be out in time |

## Checked without looking at performance

- **Trading:** 7.9 times the money a year more than holding all the funds. The limit is 10.
- **Balance:** every fund is in the chosen third between 25% and 49% of its months, so no fund dominates.
- **Overlap with momentum:** a small one. The average rank correlation with *past* 12-month returns is 0.13. Mark 4 removes it.
- **Accuracy:** gold's counts match all 70 official filings compared, and silver's 48 of 51. The other funds were not compared with filings.

## What the test could see

300 made-up signals for each row, with the same funds, months and speed:

| Average score | Passes |
|---:|---:|
| 0.001 | 0% |
| 0.036 | 15% |
| 0.054 | 52% |
| 0.074 | 86% |
| 0.093 | 99% |

## Known weaknesses

- **The evidence comes from different funds.** [Brown, Davies and Ringgenberg (2021)](https://ideas.repec.org/a/oup/revfin/v25y2021i4p937-972..html) found that funds with high flows later did worse than funds with low flows. An [earlier version](https://aeaweb.org/conference/2018/preliminary/paper/HGzHsdRe) used about 2,200 US funds from 2007 to 2016. These 31 are large and heavily traded, so prices may be pushed around less. Only summaries were read, not the full paper.
- **Three months is slower than their monthly flows,** so part of the slip back may be over before the fund is bought.
- **Their result may already be used by others,** which would weaken it in later years.
- **Smaller errors can remain.** The limit softens large mistakes but cannot spot small ones, and a large real inflow is counted as smaller than it was.
- **Today's files are used,** so later corrections by the fund companies cannot be seen.
- **Unlike things are ranked together:** money may move in and out of bond, gold and country funds for different reasons.

## Prediction

**It fails,** most likely on mark 1. The idea has better support than card 1, but in funds this large the effect is probably below 0.04, where this test would catch it about 15% of the time or less.

## Result (2027-01-01, run once): fails

**Heavy inflows did not tell which of these funds would do worse next month.** It fails all four marks.

| Mark | Needed | Result | |
|---|---|---|---|
| 1. Real | t of at least 3 | average score 0.006, **t 0.45** | **Fails** |
| 2. Steady | Right in both halves and 60% of years | **−0.019**, then +0.031; 65% of years | **Fails** |
| 3. Worth trading | A gain with costs doubled | **−2.2% a year**, and −0.3% before any costs | **Fails** |
| 4. New | t of at least 2 | **0.23** | **Fails** |

- **It is not a near miss.** The 95% range for the true average score is −0.02 to +0.03. An effect of 0.05, which this test would catch about half the time, is unlikely in these funds.
- **It does not contradict the published study,** which used about 2,200 funds, many of them smaller, and monthly flows.
- **The third month scores highest, at 0.032.** It was reported, not tested, and picking it now would be choosing the best of several numbers after seeing them.
- **Prediction, checked:** right that it would fail, and right about mark 1.

**Checked again** with separate code: the same average score and t-statistic. The data file was also worked out a second way before the run.

As agreed, nothing is changed and it is not tried again. Full figures: [signals/fund_flows.json](signals/fund_flows.json). The data is built by `scripts/signal_data.py` and stays out of Git. SHA-256 of `fund_flows.csv`: `eb1d695b3b8d4f6dd5d1bf55e2cdc906cb7add82af68f3cbbe124b6e48ec7ec0`.
