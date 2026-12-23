# Pre-registration: short crypto pumps while Bitcoin is in a downtrend

Written on 2026-12-17, **before** any crypto data was downloaded or any code was written. It fixes the rules, the data and the test of success in advance, so the result can't be steered by looking at it. Any change after a run goes under Amendments at the end, with its reason, and counts as another trial.

**Status:** fixed. Nothing has been built, downloaded or run.

## Where the idea comes from

The trades @hirozaki2020 posts from October to December 2026, and his tweets, describe a style rather than rules: mostly short ("8 of 10 positions"), because he expects crypto's bear phase to deepen; short coins that pump, especially while Bitcoin falls; a stop about 16% above entry; and leverage of 10× to 54×. His posted results are dominated by one trade (UNI, +238,587 USDT) and one loss (ZEC, −119,428 USDT), and they are the trades he chose to post. This test takes the two ideas that can be written as rules and tests them without leverage:

1. **Short a coin after a sharp pump.**
2. **Only while Bitcoin is in a downtrend.**

His listing-day shorts (for example after an Upbit listing) are left out: a reliable history of listing announcements isn't available, and guessing them would bias the test.

## What we already know (disclosed so it can't bias the result)

- Published research finds **momentum** in crypto over days to weeks: coins that rose tend to keep rising for a while (Liu, Tsyvinski and Wu, 2022, *Journal of Finance*). That works against shorting pumps.
- Extreme pumps in small coins often reverse, but the evidence is mostly anecdotal or about outright pump-and-dump schemes.
- No setting below was chosen by looking at crypto results; this platform has never loaded crypto data.

## The question

From 2020 to 2026, did shorting coins that rose sharply over three days, only while Bitcoin was below its 200-day average, make money after trading costs and funding, without leverage? And did picking the pumps add anything beyond simply being short in a downtrend?

## Data

- **Source:** Binance USDT-margined perpetual futures, daily bars (open, high, low, close, volume in USDT) and the 8-hourly funding rates, from Binance's public data archive (`data.binance.vision`). The archive keeps contracts that were later **delisted**, so coins that collapsed and were removed are included, not just today's survivors.
- **Period:** signals from 2020-01-01 to 2026-11-30. Bitcoin's 200-day average needs history before that; BTCUSDT perpetual data starts in September 2019, so the first months use spot BTCUSDT daily closes for the average.
- **Days:** UTC days. A "close" is the 00:00 UTC daily close.
- Downloads are saved under `data/crypto/` with their checksums, and the test records a fingerprint of the data, so it can be rerun on exactly the same data.

## Rules

- **Universe on each day:** USDT-margined perpetuals other than BTC, ETH and stablecoins, with at least 60 days of history and an average daily volume over the past 30 days of at least $10 million. This leaves out the smallest coins, where real positions can't be sized (he says position limits stop him there too).
- **Regime filter:** Bitcoin's daily close is below its 200-day simple average on the signal day.
- **Pump signal:** the coin's 3-day return to the signal day's close is at least +30%.
- **Entry:** short at the **next day's open**, never at a close already used.
- **Stop:** if the price reaches 16% above entry (the day's high), the short is bought back at 16% above entry, or at that day's open if it opened above the stop (a gap).
- **Exit:** otherwise bought back at the close of the 10th day after entry.
- **Size:** 10% of capital per trade, at most 10 open shorts, so at most 100% of capital short: **1×, no leverage.** If more coins signal than there are free slots, the biggest 3-day pumps are taken. A coin already held isn't shorted again until it's closed.
- **Costs:** 0.05% taker fee and 0.05% slippage on each side (0.20% per round trip), and the actual **funding** paid or received while the short is open (shorts receive funding when it's positive, pay when it's negative).
- **Idle money:** earns nothing (USDT held on an exchange).
- **Returns:** daily, marked to market at each close; reported monthly. Months with no position count as 0%.

## Control (the comparison that matters)

**Short everything in a downtrend:** on the same days the regime filter is on, short an equal-weight basket of every coin in the universe, 1×, with the same costs and funding, rebalanced daily, and no pump signal or stop. If the pump strategy only matches this, the pumps added nothing: the gain came from being short while crypto fell.

## What counts as working

**Primary:** the strategy's return after costs and funding is positive, with a t-statistic of at least 2 on the monthly returns. Both are needed.

**Strong evidence:** it also beats the control, with a t-statistic of at least 2 on the monthly difference.

**Secondary (reported, not part of the verdict):**
- **Without the regime filter** (shorting pumps in any market, including 2020–21).
- **Holding 5 and 20 days** instead of 10.
- **Without the stop.**
- **A long-only control:** holding BTC over the same period, for context.
- **By year**; the share of trades that hit the stop; the best and worst trades; the largest share of the total profit from a single trade (to show whether a few trades carried it, as in his posted results).
- **What his leverage would have done:** the same trades at 10× and 20×, with a trade counted as liquidated when the price moves against it by 1 ÷ leverage (10% at 10×, 5% at 20×) before the stop or exit. At 10×, his 16% stop is beyond the liquidation point, so the stop could never be reached. Shown to explain the risk, not as a strategy.

## Known biases (written down now so they can't be explained away later)

- **Survivorship, reduced but not gone:** delisted Binance contracts are included, but coins that were never listed on Binance futures, often the most extreme pumps, are not.
- **Daily bars:** the stop is checked against the day's high. A real stop can fill worse inside the day, and exchanges sometimes freeze or close positions automatically in a squeeze (auto-deleveraging). The gap rule is a partial fix.
- **Exchange risk:** exchanges can fail (FTX, 2022) or freeze withdrawals; the test assumes Binance always pays out.
- **Funding and fees:** fees are taken at Binance's base rate; VIP discounts and spread spikes in thin markets are ignored.
- **One market phase:** 2020–2026 contains two crypto bear markets (2022 and 2025–26) and two bull markets. The regime filter means most trades fall in the two bear markets, so the sample of independent episodes is small.

## Prediction (made before running)

Before costs, shorting pumps in downtrends makes a little money, because pumps in falling markets fade more often than they continue. After costs and funding it's roughly flat to +5% a year, with a t-statistic below 2, so it **fails** the primary test. It doesn't beat the control: most of any gain comes from being short while crypto fell. Without the regime filter it loses clearly, through 2020–21. The stop is hit on roughly a third of trades. At 10× leverage, most of the trades that hit the stop would have been liquidated first.

## If it passes

A forward test: the rules are applied each day to live Binance data and the signals are recorded, without trading, for six months. The platform has no crypto broker, and no real or leveraged trading follows from this test.

## If it fails

The result is written plainly: "shorting crypto pumps in Bitcoin downtrends did not pay, without leverage, in 2020–2026." No variations are tried afterwards to rescue it, apart from those listed as secondary above.

## Before running: the code

- `src/service/crypto_data.py`: downloads and caches daily bars and funding rates from `data.binance.vision`, including delisted contracts, with checksum checks.
- `src/service/crypto_pump_backtest.py`: the rules above, the control and the secondary variants.
- A command, `python -m src.service crypto-pump-backtest`, writing `short_crypto_pumps.report.md` and `.report.json` next to this file.
- Tests on made-up prices, written before the real run, that check: entry at the next open, the stop and gap rule, the slot limit, costs and funding signs, the regime filter, and the liquidation calculation.

## Amendments

1. **2026-12-17, before any run (made while writing the code, recorded before the data was used):** three details the rules above left open. (a) "The 10th day" counts the entry day as day 1, so a trade entered at a day's open is bought back at the close nine days later. (b) On a day a stop is hit, no funding is counted, because the exit time within the day is unknown. (c) A trade still open when the data ends (30 November 2026, the last full month in the archive) is bought back at the last close.
2. **2026-12-17, after the first full run (the verdict was already seen):** the report showed "nan" annual returns for the 10× and 20× rows. The account's balance had gone below zero, and the code let it carry on trading from a negative balance. A real account can't: once it reaches zero it is wiped out. The code now stops an account at zero and ends its trading (with a test). No trading rule changed. The primary result, the control and the 5- and 20-day rows came out the same; the no-stop row changed from −26.2% a year to −100%, because without a stop the account had in fact been wiped out and its later "recovery" was impossible.

## Results (added 2026-12-17, after the run)

**The test fails.** Shorting crypto pumps while Bitcoin was below its 200-day average lost **−22.6% a year** after costs and funding, from January 2020 to November 2026 (t-statistic −1.23, worst fall −89.9%). It also didn't beat the control: shorting every coin in the same periods lost −27.5% a year, and the difference (+3.9 points a year in the strategy's favour) is indistinguishable from chance (t 0.27). Full report: `short_crypto_pumps.report.md`, trades in `short_crypto_pumps.trades.csv`.

Data: 935 Binance USDT-M perpetuals including delisted ones, all downloaded and checksum-verified (data SHA-256 `e6b5356217f425ac…`).

| Series | Annual return | t-stat | Worst fall |
|---|---:|---:|---:|
| Primary (1×) | −22.6% | −1.23 | −89.9% |
| No Bitcoin filter | −44.9% | −1.50 | −99.0% |
| Hold 5 days | −13.0% | −0.58 | −82.6% |
| Hold 20 days | −19.1% | −0.87 | −87.4% |
| No stop | −100% (wiped out) | – | −100% |
| 10× leverage | −100% (wiped out) | – | −100% |
| 20× leverage | −100% (wiped out) | – | −100% |
| Control: short every coin | −27.5% | −1.31 | −91.1% |
| Bitcoin, bought and held | +31.1% | 1.91 | −73.0% |

Only 2022 was a good year (+54.4%). 61% of trades hit the 16% stop and 36% made money. Shorts **paid** funding worth 33% of the starting account in total: in falling markets funding is often negative, so shorts pay longs. Costs took another 10.8%.

**The predictions, checked:**
- Fails the primary test: **right**.
- "Roughly flat to +5% a year": **wrong**. It lost −22.6% a year.
- Doesn't beat the control: **right**, though the control lost too: being short crypto in its downtrends did not pay either.
- Loses clearly without the regime filter: **right** (−44.9% a year).
- The stop is hit on about a third of trades: **wrong**. It was hit on 61%; pumped coins kept pumping more often than expected.
- At 10×, most stopped trades would have been liquidated first: **right**, and worse. 64% of 10× trades were liquidated and the account was wiped out, as it was at 20×.

**What this says about the posted trades:** the rules that can be read from @hirozaki2020's style lost money without leverage over seven years, and wiped out the account at the leverage he uses. His posted profits can't be told apart from a few lucky trades chosen for posting. As the pre-registration says, no variations will be tried to rescue this.

This is research on past data, not investment advice.
