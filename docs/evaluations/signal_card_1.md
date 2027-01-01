# Signal card 1: country yield curves

**Status:** written and approved on 2026-12-31, before the signal was scored, and fixed from then on. Until then only its data, coverage and trading had been looked at. Rules: [signal_test.md](signal_test.md).

## The idea

A country's yield curve is steep when its long-term interest rate is well above its short-term one. Lending is then profitable and money is cheap, which often comes before stronger growth. **A curve steeper than usual for that country should mean higher share returns next month than in the other countries.**

**Who loses if it works:** investors who sell a country's shares while its economy still looks weak, before the recovery shows in the news.

## The formula

1. **Slope** = 10-year government bond rate minus overnight rate, both monthly averages.
2. **Signal** = slope minus its own average over the last 60 months, that month included.
3. **Direction:** high means higher returns.

## The data

- **Source:** OECD monthly rates from FRED, series `IRLTLT01xxM156N` and `IRSTCI01xxM156N`.
- **Funds (8):** Japan EWJ, Germany EWG, UK EWU, Canada EWC, Australia EWA, South Korea EWY, France EWQ, Spain EWP.
- **Treated as public** on the last day of the following month: January's average is first used at the start of March. The market rates behind it were known by the end of January.
- **Period:** 311 months, January 2001 to November 2026. South Korea joins once it has 60 months of rates.

## Choices made before seeing any result

| Choice | Why |
|---|---|
| **Compared with its own average** | With the plain slope, Spain was in the best third 79% of the time and Germany 4%. Euro countries share one overnight rate, so that mostly measured Spain's risk of not repaying, not growth. Now every country is there 27% to 49% of the time |
| **Overnight rate, not three-month** | The three-month series starts in April 2002 for Japan and stops in January 2026 for the UK |
| **Five countries left out** | Hong Kong, Singapore and Taiwan have neither series, and Brazil has no long-term rate. Mexico's long-term rate has 60 gaps |

## Checked without looking at performance

- **Trading:** 2.4 times the money a year more than holding all eight. The limit is 10.
- **Later changes to the data:** in copies saved in 2014, 2018, 2022 and 2025, most series match today's to within 0.05 points. The main exception is Canada's overnight rate, where 28 to 36 months were later changed, by up to 0.51 points. Today's figures are used, so this is a small flaw.

## What the test could see

On made-up signals for these eight funds, average score against how often the signal passes:

| Average score | Passes |
|---:|---:|
| 0 | 0% |
| 0.06 | about 33% |
| 0.09 to 0.10 | 86% to 89% |
| 0.12 to 0.13 | 99% |

With eight funds instead of 34, a signal must be stronger to be noticed.

## Known weaknesses

- **Published evidence is mixed and not quite the same question.** [Hjalmarsson (2010)](https://www.federalreserve.gov/econres/ifdp/predicting-global-stock-returns.htm) found the slope a fairly robust predictor in developed markets, but an [earlier version](https://swopec.hhs.se/gunwpe/abs/gunwpe0161.htm) found nothing consistent for OECD countries. Both ask when a market will rise, not which country will do best.
- **Risk of not repaying still leaks in,** above all for Spain in 2010 to 2013.
- **The funds are priced in dollars,** so currency moves add noise.

## Prediction

**It fails,** most likely on mark 1: the effect, if there is one, is probably too weak for eight funds to show.

## Result (2026-12-31, run once): fails

**The signal does not help tell which country's shares will do better next month.**

| Mark | Needed | Result | |
|---|---|---|---|
| 1. Real | t of at least 3 | average score 0.003, **t 0.12** | **Fails** |
| 2. Steady | Right in both halves and 60% of years | −0.031, then +0.037; **50%** of years | **Fails** |
| 3. Worth trading | A gain with costs doubled | +0.1% a year | Passes, but means nothing here |
| 4. New | t of at least 2 | **−0.10** | **Fails** |

- **It is not a near miss.** The 95% range for the true average score is −0.05 to +0.05, so a strong effect in these funds is unlikely. A weak one could still exist.
- **Mark 3 is luck:** a signal with no forecasting skill can still end slightly ahead. That is why all four marks are needed.
- **It does no better later:** the average score is 0.012, 0.009 and −0.012 in the second, third and sixth month.
- **By year** it swung from −0.27 (2007) to +0.30 (2020), with no lasting pattern.
- **Prediction, checked:** right that it would fail, and that mark 1 would be among the reasons.

**Checked again** with separate code: the same average score and t-statistic. The data file was also worked out a second way before the run.

As agreed, nothing is changed and it is not tried again. Full figures: [signals/country_yield_curve.json](signals/country_yield_curve.json). Data: [signal_cards/country_yield_curve.csv](signal_cards/country_yield_curve.csv), built by `scripts/signal_data.py`.
