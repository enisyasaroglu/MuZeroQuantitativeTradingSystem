# The trading service

A daily paper-trading system that runs on real market data. After every US session it fetches prices, asks each strategy for target weights, checks them against risk limits, places orders with a simulated broker and records everything in a database. A REST API and a dashboard show equity, positions, orders, risk events and job runs.

No real money: the broker is simulated, and a real one is a separate, deliberate step (see "Next steps").

## Run it

Locally, with a SQLite file:

```bash
pip install -e ".[service]"
python -m src.service backfill --start 2025-01-02   # replay past sessions as a simulation
python -m src.service run-daily                     # trade the latest finished session
python -m src.service serve                         # http://127.0.0.1:8000 (dashboard), /docs (API)
```

With Docker (PostgreSQL, API and scheduler):

```bash
cp .env.example .env                                # set POSTGRES_PASSWORD and TRADING_API_TOKEN
docker compose up -d --build
docker compose run --rm scheduler python -m src.service backfill --start 2025-01-02
```

Engage or release a kill switch:

```bash
python -m src.service kill-switch on --portfolio momentum_top3 --reason "manual review"
curl -X POST localhost:8000/api/portfolios/momentum_top3/kill-switch \
     -H "Authorization: Bearer $TRADING_API_TOKEN" -H "Content-Type: application/json" \
     -d '{"engaged": false, "reason": "reviewed"}'
```

## How a day is processed

```
after 16:15 New York time, for the newest complete session d:

  Yahoo prices up to d ── checks (all assets, no gaps, positive, fresh)
        │
  strategy ── target weights (sees prices up to d only)
        │
  risk engine ── kill switch? drawdown? daily loss? weight caps?
        │
  orders ── sells first, small trades skipped, costs held back
        │
  simulated broker ── fills at d's close, 0.1% fee + 2 bp slippage
        │
  database ── one transaction: equity, positions, targets, risk events, orders, fills
```

| Guarantee | How |
|---|---|
| Never trades an unfinished day | Waits until 16:15 New York time; ignores bars where any asset has no close yet (Yahoo shows those for hours after the close) |
| Runs each day once | `(portfolio, date)` is the primary key of the equity table; the job can run hourly, after a crash, or twice by mistake |
| No look-ahead | The strategy gets prices up to the decision day only. Tested: a backfill gives exactly the same ledger as running live every day |
| One failure does not stop the rest | Each portfolio runs separately; a failure is logged in `run_log` and the job exits with status 1 for alerting |
| All or nothing | Each portfolio-day is one database transaction |
| Settings cannot drift | A portfolio's settings are stored; changing them is refused (start a new portfolio instead) |
| Stale data is noticed | A run fails if the newest complete bar is more than 5 days old; `/health` reports `stale` |

## Strategies

The contract (`src/service/strategies.py`): adjusted prices up to the decision day in, long-only target weights out (summing to at most 1; the rest is cash). A strategy never sees positions or limits.

| Strategy | Rule |
|---|---|
| `equal_weight` | 1/6 in each ETF |
| `risk_parity` | Equal risk contribution from the last 60 days' covariance |
| `momentum_top3` | One third each in the three ETFs with the best 6-month return, cash for any with a negative return |

Universe: SPY, EFA, EEM, IEF, TLT, GLD. A learned agent (MuZero, PPO) joins by wrapping its policy so it returns weights.

## Risk rules

In order; the first that fires decides (`src/service/risk.py`):

| Rule | Default | Effect |
|---|---|---|
| Kill switch engaged | – | All cash until released by hand |
| Max drawdown | 15% from peak | All cash, kill switch engaged |
| Max daily loss | 4% | No trades that day |
| Invalid targets | negative or not finite | No trades that day |
| Max weight | 40% per asset | Capped, excess in cash |
| Max gross exposure | 100% | Scaled down |

Every rule that fires is stored in `risk_events`, so the record shows why the portfolio differs from what the strategy asked for.

## Data model

`portfolios`, `equity` (one row per day; `source` is `backfill` or `live`), `positions`, `targets` (strategy vs approved weight), `risk_events`, `orders`, `fills`, `run_log`. SQLAlchemy Core, so the same code runs on SQLite and PostgreSQL.

## Known limitations

- **Market-on-close fills.** The decision uses the close and fills at the same close. A real order must be sent before the close; the honest version is to decide on the previous close and fill at the next open or close.
- **Yahoo Finance** is free and unofficial; fine for paper trading, not for real money. The `MarketData` protocol is where a paid feed plugs in.
- **Backfilled days are a simulation**, chosen strategies over a period that is known now. The dashboard marks where live trading starts.
- **No exchange calendar.** Holidays are handled by the data (no bar, nothing to trade).
- **The API's read endpoints are unauthenticated.** It binds to localhost; put it behind a login proxy before exposing it.

## Next steps

1. A broker adapter for a paper-trading API (for example Alpaca), behind the existing `Broker` protocol, sending orders before the close.
2. Deploy to AWS: the API as an ECS service, `run-daily` as an EventBridge-scheduled ECS task, PostgreSQL on RDS, the token in Secrets Manager, alarms on failed runs.
3. Move the research backtests onto the same strategy contract, and add the stock-ranking baseline for MuZero to beat.
