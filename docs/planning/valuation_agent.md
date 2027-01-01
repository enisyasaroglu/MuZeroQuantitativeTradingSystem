# Valuation agent: plan

Agreed direction (2026-12-09): an evidence-based research assistant that says which stocks look cheap or expensive, and why. It works like a chess engine: evaluate the position, consider moves across possible futures, suggest the best one. MuZero is kept as a research input, not the core. It gives decision support only and never places trades.

## Architecture

```
SEC EDGAR financials + prices + macro, stored with the date each fact became public
        ↓
Evidence engine: valuation, quality, growth and momentum metrics per stock,
  each compared with the stock's own history and with its sector
        ↓
Verdict: cheap / fair / expensive / can't assess, with the reasons ranked by strength
        ↓
Assessment ledger: every verdict saved, never edited, with its numbers
        ↓
(later) LLM write-up · scenario and move engine · scoring and calibration · challenger models
```

## Data: SEC EDGAR (free)

- `data.sec.gov/api/xbrl/companyfacts/CIK##########.json` holds every figure a company has filed, with its period and its **filing date**. That makes point-in-time history possible: on any past date we use only figures already filed by then, so there's no lookahead.
- Tested from this machine on 2026-12-09: Apple's file has 512 reported items, back to 2009, including revenue, net income, operating income, operating cash flow, capex, debt, cash, equity and shares outstanding.
- Ticker to company number (CIK) comes from `www.sec.gov/files/company_tickers.json`.
- **SEC fair-access rules:** at most 10 requests a second, and a User-Agent with a contact. A generic one is used by default. You can set your own with `TRADING_SEC_USER_AGENT`.
- **Known gaps:**
  - Companies label the same item differently (`Revenues` against `RevenueFromContractWithCustomerExcludingAssessedTax`), so each metric tries a list of names.
  - Banks and insurers don't report operating income or capex in a comparable way, so they get "can't assess" on those metrics.
  - The stock list is today's large caps, which means survivorship bias.

## Milestones

### M1: Valuation snapshot (about 1–2 weeks of evenings)

What you see: a **Valuation** page listing about 100 stocks, each marked cheap, fair, expensive or can't assess, with a score. Click a stock to see its metrics and the ranked reasons, for example: "Free-cash-flow yield 2.1%, lower than 85% of its own last 10 years".

Built:
1. `src/service/fundamentals.py`: download and cache EDGAR figures in a new `fundamentals` table (an Alembic migration). Trailing-12-month values come from quarterly filings, point in time.
2. Metrics:
   - **Valuation:** earnings yield (inverse P/E), operating profit ÷ enterprise value, free-cash-flow yield, sales ÷ price.
   - **Quality:** return on capital, operating margin, net debt ÷ operating profit.
   - **Growth:** revenue growth over the year.
   - **Price:** 12-month momentum excluding the last month, volatility, distance from the 52-week high.
3. Comparison: each metric as a percentile against the stock's own last 10 years and against its sector peers.
4. Verdict rules: written down and deterministic, documented in the code, with no machine learning. Each reason is stored with its number and its comparison.
5. `assessments` ledger table, plus API endpoints and the page.
6. Tests using a saved EDGAR file, so they run offline.

Check: unit tests pass, the page shows a believable verdict for every stock, and spot checks against published P/E ratios are within about 10%.

### M2: Does the score work? (an honest historical test)

Point-in-time data back to 2010 means we can ask the score's history whether stocks it called "cheap" beat those it called "expensive" over the next 6 and 12 months. The test is pre-registered first, like the SPY test. If the score shows no edge, the page says so.

### M3: LLM analyst write-ups

Claude writes the investment thesis, the bull and bear cases, the risks, and "what would change this view", using only the numbers in the evidence. A validator rejects any figure that isn't in the evidence. This needs an Anthropic API key and costs a few pence per stock.

### M4: Scenario and move engine

For your portfolio and watchlist: run the candidate moves (hold, add, trim, sell, switch) through simulated futures. Report the expected result, the downside, the costs, and whether each move fits your trade-planner rules.

### M5: Scoring, calibration and challengers

Score every ledger entry once its horizon has passed, show a calibration chart, and run challenger models (MuZero among them) in shadow mode. A challenger replaces the current model only after beating it on unseen data.

## Out of scope

Placing trades; analyst estimates and other paid data; anything that would count as advice to other people (regulated by the FCA in the UK).

## Honest expectations

Valuation is a slow, weak signal. "Cheap" stocks badly trailed "expensive" ones from 2010 to 2020. The value of this agent is disciplined, documented reasoning that challenges your instincts, not a promise to beat SPY. M2 will measure how much signal there is.
