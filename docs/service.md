# The trading service

A daily paper-trading system on real market data, with portfolio management, risk management, backtests and a web front end.

After every US session it fetches prices, asks each portfolio's strategy for target weights, checks them against that portfolio's risk rules, places orders with a simulated broker and records everything in a database. The web app shows portfolios, risk analytics, trades, risk events, strategies, backtests and the research results (MuZero, PPO, SAC).

No real money: the broker is simulated, and a real one is a separate, deliberate step (see "Next steps").

## Run it

Locally, with a SQLite file:

```bash
pip install -e ".[service]"
(cd frontend && npm ci && npm run build)            # the web app (Node 22)
export TRADING_API_TOKEN=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
python -m src.service backfill --start 2025-01-02   # replay past sessions as a simulation
python -m src.service serve                         # http://127.0.0.1:8000 (app), /docs (API)
                                                    # Settings > Trading > "Trade automatically" makes it paper-trade
python -m src.service run-daily                     # or trade the latest finished session once, from cron
python -m src.service evaluate docs/evaluations/etf_strategies_2023_2026.json --out docs/evaluations
                                                    # compare strategies; JSON and Markdown report
```

Paste the token into the app's Settings page to create portfolios, change risk limits, use the kill switch and run backtests. Without a token the app is read-only.

Front-end development with hot reload: run `serve` as above, then `cd frontend && npm run dev` and open http://127.0.0.1:5173 (API calls are proxied to port 8000).

With Docker (PostgreSQL, API with the built app, and the scheduler):

```bash
cp .env.example .env                                # set POSTGRES_PASSWORD and TRADING_API_TOKEN
docker compose up -d --build
docker compose run --rm scheduler python -m src.service backfill --start 2025-01-02
```

## The web app

The sidebar has six sections: **Dashboard**, **Portfolios**, **Risk**, **Strategies**, **Data sources** and **Settings**. Risk is a section of its own rather than part of Portfolios, because limits are set and enforced independently of the strategy that trades. Old addresses (`/library`, `/backtests`, `/evaluations`, `/research`, `/operations`) redirect to their new place.

| Page | What it shows |
|---|---|
| Dashboard | One period selector (1D, 5D, 1M, 3M, 6M, 1Y, 5Y, YTD) for the whole page. Market cards you choose (indices, VIX, commodities, FX, sectors); your portfolios with total equity, profit and loss and return for the period; chart (its range is the period) and watchlist; sector heatmap; breadth and volatility curve; movers; news; economic data. Sections can be hidden and reordered; the choice is kept in the browser |
| Portfolios | Each portfolio's equity and drawdown, positions, target vs approved weights, risk (with tracking error and information ratio against SPY), trades with turnover, commission, slippage, cost drag and profit by asset (value now minus net cash paid; these minus commission add up to the portfolio's profit), risk events and settings (limits, rebalancing, pause, kill switch, audit log); new portfolio form |
| Risk | Every portfolio at once: how much of each limit is used (loss limits flagged from 75%; allocation limits, enforced before each trade, only if holdings drift past them), VaR and volatility, exposure by asset class, today's holdings under shocks and past crises, all risk events, pause and kill switch with a reason, and an emergency stop for all portfolios |
| Strategies | **Library**: every strategy with what it does and its logic (built-ins as editor code, MuZero's decision steps, your code), settings and saved configurations; **Editor**: write a strategy in Python, from scratch, a template or a copy of a built-in (tested to give the built-in's weights), with versions; **Backtest**: one strategy over past prices; **Compare**: evaluate one or several strategies under identical conditions; **Agent research**: pre-registered results of MuZero, PPO and SAC against the baselines, with bootstrap intervals, and training progress of every run |
| Data sources | Data and broker providers: Yahoo and FRED active; others listed with the keys they need |
| Settings | **System**: health, data freshness and every job run; **Trading**: automatic daily trading (on/off, how often, last result, "Run now"), the Alpaca paper account's status, and the defaults a new portfolio starts with (cash, costs, fills, risk limits); **Access**: the API token for changes, kept in this browser |

## How a day is processed

```
after 16:15 New York time, for the newest complete session d, for each active portfolio:

  prices up to d (Yahoo, cached in the database) ── checks: all assets, no gaps, positive, fresh
        │
  income ── dividends going ex on d, paid on what was held at d-1's close; interest on idle cash
            at the 3-month T-bill rate (FRED DTB3); a resumed portfolio is paid for the days it missed
        │
  pending orders from session d-1 ── filled at d's close (next_close portfolios)
        │
  strategy ── target weights (sees prices up to d only)
        │
  risk engine ── kill switch, drawdown, daily loss, stops, caps, class limits, volatility target
        │
  rebalancing schedule and band ── trade only on the schedule's days and when drift is large enough
                                   (neither blocks a protective sale)
        │
  orders ── sells first, small trades skipped, costs held back
        │
  simulated broker ── next_close: orders stay pending until d+1's close
                      same_close: filled at d's close; either way the portfolio's fee and slippage
        │
  database ── one transaction: equity, positions, targets, risk events, orders, fills
```

| Guarantee | How |
|---|---|
| Never trades an unfinished day | Waits until 16:15 New York time; ignores bars where any asset has no close yet (Yahoo shows those for hours after the close) |
| Runs each day once | `(portfolio, date)` is the primary key of the equity table; the job can run hourly, after a crash, or twice by mistake |
| No look-ahead | Strategy and risk rules see prices up to the decision day only. Tested: a backfill gives exactly the same ledger as running live every day, and a backtest the same as a backfill |
| One failure does not stop the rest | Each portfolio runs separately; a failure is logged and the job exits with status 1 for alerting |
| All or nothing | Each portfolio-day is one database transaction |
| Changes are audited | Strategy, money and costs are fixed at creation; risk-limit changes, pauses and kill-switch use are recorded with a reason |
| Stale data is noticed | A run fails if the newest complete bar is more than 5 days old; `/health` reports `stale` |
| Old databases are refused | A schema version is stored; a mismatch stops the service with a clear message instead of failing later |

## Strategies

The contract (`src/service/strategies.py`): adjusted prices up to the decision day in, long-only target weights out (summing to at most 1; the rest is cash). A strategy never sees risk limits. The one exception to "never sees positions" is a strategy with `uses_context = True` (MuZero): it also gets the full price history with daily bars and its current holdings, because the agent was trained to observe its own portfolio.

| Strategy | Rule | Settings (default, range) |
|---|---|---|
| `muzero` | The trained multi-asset MuZero agent (below) picks cash, equal weight, one ETF, or risk parity | none (a trained model) |
| `equal_weight` | An equal share in each asset | none |
| `risk_parity` | Equal risk contribution from recent covariance | `window` 60 (20–252) |
| `momentum` | An equal share in each of the k assets with the best return over the window, cash for any with a negative return | `k` 3 (1–20), `window` 126 (21–252) |
| `trend_filter` | An equal share in each asset above its moving average, cash for the rest (Faber, 2007) | `window` 200 (20–300) |
| `inverse_volatility` | Weights proportional to 1 / recent volatility | `window` 60 (20–252) |
| `ma_crossover` | An equal share in each asset whose fast average is above its slow one | `fast` 50 (5–100), `slow` 200 (20–300), fast below slow |
| `hrp` | Hierarchical risk parity: cluster assets by correlation, split risk between and within clusters (López de Prado, 2016) | `window` 60 (20–252) |
| `min_variance` | The long-only weights with the lowest volatility from recent covariance, capped per asset | `window` 126 (20–504), `max_weight` 0.4 (0.1–1; raised to 1/N if lower) |
| `reversal` | Short-term mean reversion: an equal share in each of the k assets with the lowest return over the window | `k` 2 (1–20), `window` 5 (1–21) |
| `stock_ranker` | Score = momentum weight x rank on 12-1 momentum + low-volatility weight x rank on low volatility; with the trend rule on, only assets above their trend average; an equal share in the best k. Starts on monthly rebalancing | `k` 10 (1–50), `momentum_weight` 1 (0–1), `lowvol_weight` 0 (0–1), `trend` on (switch), `window` 252 (63–252), `vol_days` 63 (21–252), `trend_days` 200 (20–300) |
| `vol_trend` | Volatility-scaled trend following (Moskowitz, Ooi and Pedersen, 2012), long-only: each asset with a positive return over the window gets target volatility / N / its volatility, capped per asset, scaled down if over 100%. Starts on monthly rebalancing | `window` 252 (21–252), `vol_days` 63 (20–252), `target_vol` 0.10 (0.02–0.4), `max_weight` 0.4 (0.05–1) |

`momentum_top3`, the name used before strategies had settings, still works and means `momentum` with k 3 and window 126, so existing portfolios are unchanged.

**Explanations.** Every built-in strategy and MuZero carry an `About` (in `strategies.py`): the principle, strengths, weaknesses, the market conditions it suits, how professional investors use the idea, and published references. Each setting has a `help` text (what it does, what changing it tends to do) and a `source` for its default. No default is called recommended: none has been shown here to work better out of sample. The Library shows all of it; `/api/strategies` returns it as `about` and in `param_spec`.

**Settings.** Each built-in strategy declares its settings with a default and a range (`Param` in `strategies.py`); anything else (an unknown name, a value out of range, a fraction where a whole number is needed) is refused when a portfolio, backtest or configuration is created. A portfolio stores every setting, defaults included, and they are fixed at creation like the strategy itself, so a later change to a default never changes what a running portfolio trades. Saved backtests store them the same way.

**Switches and schedules.** A setting declared with `switch=True` (the stock ranker's trend rule) is an on/off toggle in the app, stored as 1 or 0. A strategy that should not trade daily declares `REBALANCE = "monthly"`; the new-portfolio form then starts it on that schedule (it can be changed). Ranked daily, the stock ranker turned its portfolio over about 56 times a year and fees took most of its return (docs/findings.md).

**Saved configurations.** A named set of settings for a built-in strategy (`strategy_presets` table), created, replaced and deleted in the Strategy Library or through the API. Forms can load one; the portfolio copies the settings, so changing or deleting a configuration does not affect portfolios made from it.

Universe (`src/service/universe.py`): the six ETFs (SPY, EFA, EEM, IEF, TLT, GLD) and about a hundred US large-cap stocks. The stock list is today's large caps, so backtests over past years are optimistic (survivorship bias). On first start the service creates one portfolio per strategy (MuZero first) plus `momentum_managed` (momentum with every risk rule switched on, to show them at work).

## MuZero, the learned agent

`src/service/muzero_strategy.py` trades the multi-asset MuZero models in `models/muzero_multi_asset/seed_<k>/`: the final (episode 500) model of each of the three pre-registered training seeds. Another folder of seed folders can be set with `TRADING_MUZERO_MODEL`. Two settings, validated and pinned like a built-in strategy's:

- **seed** (1-3, default 1): which training run to trade. Seed 1 is the default because it had the best validation Sharpe at baseline costs, chosen without looking at the test split.
- **simulations** (0-400, default 150, the value used in training): searches per decision. 0 skips the search and takes the network's most likely action before any search, the ablation that shows what planning adds.

Portfolios created before these settings existed trade seed 1 with 150 searches, as before.

- **Same inputs as in training.** Every day it rebuilds the agent's observation from daily bars: fully adjusted open, high, low and close (as Yahoo's auto-adjust, which the training data used), volume, the same eight indicators, z-scored with each ETF's training-split statistics saved in the model config, plus its current weights. Tested against the processed dataset: the largest difference is under 0.001 standard deviations.
- **Deterministic.** Tree search with temperature 0 and no exploration noise; indicators are computed on a fixed 250-day window, so live, backfill and backtest give identical decisions (tested).
- **Fixed assets.** It only knows EEM, EFA, GLD, IEF, SPY and TLT; a portfolio or backtest with other assets is refused. Picking it in the app fills in those assets.
- **Daily bars.** It needs open, high, low and volume, which the price cache now stores (`bars` table). A backtest downloads them when the cache lacks them.
- **Risk rules still apply.** Its "all in one ETF" actions are cut by the per-asset cap (40% by default), with the rest in cash. Raise `max_weight` for that portfolio to let it hold one ETF fully.
- **No demonstrated edge.** In the pre-registered evaluation (`docs/results/`) the multi-asset MuZero seeds did not beat equal weight, and they rarely changed position. Its training data ends on 2021-03-12. It is traded as an experiment, not because it is expected to make money.
- **The search adds nothing measurable** (`docs/evaluations/muzero_search_2023_2026`, Nov 2023 to Nov 2026, unseen by every seed; same costs, income and fills for all). Seed 1: Sharpe 0.40 with search, 0.39 without; holdings differed on 22% of days and the paired 95% interval for the difference is -0.37 to +0.40. Seed 2: identical with and without search, because it picks risk parity every day (its results equal the risk-parity strategy's). Seed 3: without search the network always holds cash (+14.0%, the T-bill interest); with search it takes some exposure and ends at +10.7%. Two of three seeds collapsed to one fixed portfolio, so what a MuZero portfolio does depends mainly on which training run it uses, not on planning. Equal weight (Sharpe 0.95) beat every variant.

## Strategies written in the Strategy Builder

A strategy is Python code defining `target_weights(context, data)` (and optionally `initialize(context)`), returning long-only weights that add up to at most 1. It runs once per day after the close and sees prices up to that day only. A function library (momentum, moving averages, RSI, volatility, ranking, weighting helpers) and four templates are built in; `src/service/strategy_library.py` documents them.

- **Versions.** Saving creates a new version (identical code does not). Portfolios and backtests name a version, `user:<name>@<version>`, so editing never changes what an existing portfolio trades or what a saved backtest ran.
- **Checked before saving.** Code is saved only after it compiles, initialises and runs on the latest prices; errors are reported with their line.
- **Same engine.** A code strategy goes through the same risk rules, orders, fills and ledger as the built-in ones; a backtest computes all its days in one run. Tested: a backtest of a code strategy reproduces the ledger of a portfolio trading it.
- **Isolation.** Code runs in a separate process with CPU and memory limits and a timeout, only safe built-ins, imports limited to math, statistics, numpy and pandas, and no names or attributes starting with an underscore. This protects against mistakes, not a determined attacker: Python cannot be sandboxed from inside Python. Fine for a single-user app on your machine; a hosted version must run user code in a locked-down container.

## Risk rules

Per portfolio, editable in the app. In order (`src/service/risk.py`):

| Rule | Default | Effect |
|---|---|---|
| Kill switch engaged | – | All cash until released by hand |
| Max drawdown | 15% from peak | All cash, kill switch engaged |
| Max daily loss | 4% | No trades that day, except stop-loss sales |
| Invalid targets | negative or not finite | No trades that day |
| Trailing stop | off (e.g. 8%) | Sell an asset that far below its highest close since it was bought; keep it out for the cooldown (10 days) |
| Max weight | 40% per asset | Capped, excess in cash |
| Asset-class caps | off (e.g. equity 70%) | Scale the whole class down |
| Volatility target | off (e.g. 10%) | Scale exposure down when expected volatility (60-day covariance) is above it; never up |
| Max gross exposure | 100% | Scaled down; no leverage |
| Rebalancing schedule | every session | Weekly or monthly: trade only on the first session of each week or month (and on a portfolio's first day, or when it holds nothing); targets are still recorded daily. Kill switch, drawdown and stop-losses act on any day |
| Rebalancing band | off (e.g. 5%) | Skip the day's rebalance when no weight is that far from target |

Every rule that fires is stored in `risk_events`, so the record shows why the portfolio differs from what the strategy asked for.

## Risk analytics

`src/service/analytics.py`, shown on each portfolio's Risk tab.

- Realised, from the portfolio's own daily equity: 95% one-day VaR and CVaR (historical), worst and best day, beta and correlation to SPY, rolling volatility, drawdown history.
- Expected, from today's holdings and the last 60 days of asset returns: volatility, parametric VaR (in % and dollars), each asset's share of total risk, exposure by asset class, correlation matrix. Available from the first day.

## When orders are filled

Each portfolio and backtest has an `execution` setting, fixed at creation:

| Setting | Decided | Filled | Use |
|---|---|---|---|
| `next_close` (default) | after day d's close, on prices up to d | at day d+1's close | Realistic: an order decided after the close can only reach the market the next session |
| `same_close` | after day d's close | at day d's own close | Optimistic: it trades at a price that is already gone by the time the decision is made. Portfolios and saved backtests created before the option existed use it, so their ledgers stay as they were |

A portfolio can instead send its orders to **Alpaca's paper-trading account** (`broker: alpaca_paper`, chosen at creation; see below). Its orders fill at the next session's open, at Alpaca's prices.

With `next_close`, an order is stored as `pending` and settled at the next session before the new decision: sells first, buys cut to the cash available if prices rose (`partial`). It is `cancelled` if the next recorded day is not the next session (the portfolio was paused, so the decision is stale) and, for buys, if the kill switch is engaged. Protective sales (drawdown, stops) therefore also happen a day later, as they would in reality. The Trades tab shows the decision day and each order's status.

## Automatic trading and the Alpaca paper account

**Automatic trading.** With "Trade automatically" on (Settings › Trading, stored in the `app_settings` table), `serve` runs the daily trade in a background thread every `check_minutes` (5 to 1440, default 30); "Run now" runs it at once. One run at a time; a session is only traded once, so frequent checks are safe. In Docker the `scheduler` container does the same job: leave the setting off there so only one process trades. `run-daily` from cron or EventBridge remains the alternative.

**Alpaca paper account** (`src/service/alpaca.py`). Set `TRADING_ALPACA_KEY_ID` and `TRADING_ALPACA_SECRET_KEY` (from a free Alpaca paper account) in the server's environment and restart; then create a portfolio with broker "Alpaca paper account". Only the paper endpoint (`paper-api.alpaca.markets`) is ever called; there is no setting for live trading. Rules:

- One active portfolio per paper account, created only when the account is flat; its starting cash is the account's equity.
- Decided after day d's close as usual, but only inside Alpaca's window for opening-auction orders, 7pm to 9:28am ET (orders sent between 9:28am and 7pm are rejected); until then the portfolio shows "waiting for Alpaca's order window".
- Orders are whole-share market orders for the next opening auction (`time_in_force: opg`; the auction takes no fractions). Buys are sized on 97% of equity so a higher open does not need margin.
- At the next decision each order's fill (quantity and average price) is read back by its id; orders Alpaca did not fill, or that failed to send, are recorded as `cancelled`, and open ones are withdrawn. Cash and positions are then taken from the account, which applies dividends and splits itself; any difference from what the ledger expected is recorded as a `reconcile` event.
- Backfills skip it: Alpaca can only trade live sessions.

## Backtests

`src/service/backtest.py` trades a throwaway portfolio in an in-memory database with `trade_portfolio_day`, the same function the live service uses, with the backtest's `execution` setting. Prices come from the database cache, downloading what is missing. Results are saved and compared with buy-and-hold of SPY and a daily-rebalanced equal-weight portfolio; orders still pending on the last day are listed but not filled.

## Evaluation

`src/service/evaluation.py` compares strategies fairly: every one is traded by the live trading code (`simulate` in `backtest.py`) on one loaded price history, over the same days, assets, money, costs, risk rules and fill timing. Only the strategy differs.

| Analysis | What it shows |
|---|---|
| Summary | Return, CAGR, volatility, Sharpe, Sortino, Calmar, max drawdown, VaR and CVaR, beta, alpha, tracking error and information ratio against SPY, costs paid, turnover, average exposure; deflated Sharpe (below); 95% circular block-bootstrap intervals (20-day blocks) for Sharpe and for the Sharpe difference against SPY and against the first strategy, from the same resampled days (paired) |
| Rolling windows | Consecutive windows (12 months by default), each on its own: share positive, share beating SPY and the first strategy, worst and best |
| Walk-forward | For strategies with settings: in each window, the settings with the best Sharpe over the preceding training period (24 months), joined over all windows, against keeping the chosen settings. Candidates come from continuous runs, so switching settings is not charged a rebalancing cost |
| Regimes | Up- and downtrend (SPY above or below its 200-day average) and calm or volatile (SPY's 20-day volatility against its one-year median), each known at the previous close |
| Stress | Named crises inside the period (2008, 2011, 2015, 2018, 2020, 2022, 2025) and each strategy's worst 20 trading days |
| Costs | The same runs with fees and slippage multiplied (0x is before costs) |
| Sensitivity | Each setting changed on its own (x0.5, 0.75, 1.25, 1.5, within its range) |

Choices that keep it honest:

- **Strategy-only risk by default.** With the portfolio defaults, a 15% drawdown engages the kill switch and the strategy holds cash for the rest of the period, so the comparison mostly shows which strategy hit -15% first. Evaluations therefore default to no kill switch, daily-loss freeze or per-asset cap; any rules can be applied, to every strategy alike, and a kill switch that fires is reported.
- **The same rebalancing for every strategy.** Every session by default, or weekly or monthly (`rebalance_frequency` in the request, the Rebalance field in Compare), with or without portfolio risk rules.
- **Sharpe over cash, and cash that earns it.** Sharpe, Sortino and alpha are measured over the 3-month Treasury bill rate (FRED `DTB3`, the rate known at the previous close), in evaluations and backtests alike, and idle cash earns that rate in the runs. If FRED cannot be reached the rate is 0% and the report says so. Portfolio pages and the dashboard measure it the same way.
- **Dividends included, as for the benchmark.** Holdings are valued at real closing prices and dividends are paid in cash on each ex-date, so a strategy's return includes its income just as SPY's dividend-adjusted benchmark does.
- **Deflated Sharpe for the search.** Trying many strategies and settings makes the best one look better than it is. Every report counts the distinct configurations (strategy, settings, assets) ever tested in this database, from saved backtests and completed evaluations including their sensitivity variants; neither can be deleted, so the count only grows. For each strategy it reports the deflated Sharpe ratio (Bailey and López de Prado, 2014): the probability that its Sharpe beats the expected best Sharpe of that many strategies with no skill, allowing for skew and fat tails. The no-skill strategies' Sharpe estimates are assumed to vary by about 1/√days, the noise of the estimate itself.
- **Warnings in every report:** in-sample settings, MuZero before the end of its validation data (2023-10-30), survivorship bias with stocks, short periods, a missing risk-free rate.
- **Reproducible.** The report stores the full request with every setting written out, the git commit (marked `+local-changes` if the code was edited), a SHA-256 of the prices used, and the bootstrap seed. The prices and rates it used are saved as a snapshot (Parquet, in `data/service/snapshots/`, or `TRADING_SNAPSHOT_DIR`), because Yahoo recomputes adjusted prices after every dividend and the same history changes over time. **Rerun on the same data** (or `evaluate --snapshot <id>`) repeats the request on that snapshot with the current code and gives the same results (tested); only the trial count can differ.

Evaluations run in a background thread, one at a time, with progress in the `evaluations` table; one left running by a stopped server is marked failed at the next start. From the command line, `python -m src.service evaluate <request.json> --out <folder>` writes `<name>.report.json` and `.report.md`; `docs/evaluations/` holds an example.

## API

Interactive documentation at `/docs`. Reads are open; changes need `Authorization: Bearer <TRADING_API_TOKEN>`.

| Method and path | Purpose |
|---|---|
| `GET /api/portfolios`, `POST /api/portfolios` | List, create |
| `GET /api/portfolios/{id}` and `/equity`, `/positions`, `/targets`, `/orders`, `/risk-events`, `/changes`, `/risk` | One portfolio |
| `PUT /api/portfolios/{id}/risk` | Change risk limits (with a reason) |
| `POST /api/portfolios/{id}/active`, `/kill-switch` | Pause or resume; engage or release |
| `GET /api/strategies`, `/api/universe`, `/api/providers` | Catalogue (with each built-in's settings and ranges), tradable assets, data providers |
| `GET /api/strategies/{name}/code?params=` | A built-in strategy's logic as editor code, with the given settings |
| `GET /api/risk` | Limit usage, measures, scenarios and events of every portfolio |
| `GET /api/market/performance?symbols=` | 1D, 5D, 1M, 3M, 6M, 1Y, 5Y and YTD returns (dividends included), distance from the 52-week high, 30-day volatility |
| `GET /api/presets`; `PUT`, `DELETE /api/presets/{name}` | Saved strategy configurations: list, create or replace, delete |
| `GET /api/code-strategies[/{name}]`, `/api/code-strategies/library`; `POST /api/code-strategies`, `/check` | Strategy Builder: list, read, function library; save a version, dry run |
| `POST /api/backtests`, `GET /api/backtests[/{id}]` | Run and list backtests |
| `POST /api/evaluations`, `GET /api/evaluations[/{id}]`, `/api/evaluations/{id}/report.md` | Start an evaluation (202; one at a time), list them and read progress, download the Markdown report |
| `POST /api/evaluations/{id}/rerun` | The same request on the evaluation's data snapshot (202) |
| `GET /api/research`, `/api/research/{dataset}/{cost}/{split}`, `/api/research/training` | Research results and training progress |
| `GET /health`, `/api/runs` | Health and job runs (Settings › System) |
| `GET /api/settings`, `PUT /api/settings` | Automatic trading and new-portfolio defaults, with the auto-trader's last result |
| `POST /api/run-daily` | Trade the latest finished session now (409 if a run is going, or the server was not started with `serve`) |
| `GET /api/broker` | The Alpaca paper account: configured, account cash and equity, linked portfolio, whether the order window is open |

## Data model

`portfolios` (configuration as JSON, including its broker; active flag, kill switch), `app_settings` (the Settings page), `portfolio_changes` (audit log), `code_strategies` and `strategy_versions`, `strategy_presets`, `evaluations`, `equity` (one row per day; `source` is `backfill` or `live`), `positions`, `targets`, `risk_events`, `orders` (status `pending`, `filled`, `partial` or `cancelled`), `fills` (dated the day they execute), `run_log`, `income` (dividends per asset and interest on cash, per day), `prices` and `bars` (cache: adjusted and raw close, the cash dividend going ex that day, NULL where not known so the day is downloaded again; raw open, high, low, volume), `backtests`, `schema_info`. SQLAlchemy Core, so the same code runs on SQLite and PostgreSQL.

## Known limitations

- **Simulated fills are at a close.** `next_close` fills at the next session's closing price with a fixed slippage; there is no partial liquidity or market impact. `same_close` remains for older portfolios and is optimistic. The Alpaca paper account fills at the next open, at its simulator's prices.
- **The Alpaca adapter is tested against a fake account**, not end to end: the first live paper session should be watched (Settings › Trading shows each run's result). Exchange holidays are not modelled: an order sent before one is rejected or queued by Alpaca, and the next run records what happened.
- **Yahoo Finance** is free and unofficial; fine for paper trading, not for real money. The `MarketData` protocol is where a paid feed plugs in.
- **Backfilled days are a simulation**, with strategies chosen in hindsight. The app marks where live trading starts.
- **No exchange calendar.** Holidays are handled by the data (no bar, nothing to trade).
- **Simple schema migrations only.** Adding tables and nullable columns migrates automatically (version 6 to 7 added `prices.dividend`, 7 to 8 `app_settings`); any other change needs a fresh database until Alembic is added.
- **Income is simplified.** Dividends are credited on the ex-date (in reality they are paid weeks later) and capital-gain distributions are ignored; idle cash earns the full T-bill rate, as a money-market sweep roughly would. Days recorded before version 7 have no income.
- **Stock splits are detected from prices.** Each day the ledger compares the close it recorded on its last day with that day's close in the new data; Yahoo rescales earlier closes after a split, so a gap of more than 9% either way is taken as a split and the shares (and any pending order) are rescaled to keep the same value, with a `split` event. A download that contains a split drops that stock's older cached closes so they are fetched again on the new basis.
- **Read endpoints are unauthenticated.** The API binds to localhost; put it behind a login proxy before exposing it.
- **Only MuZero of the research agents is traded**, and none has shown an edge over simple baselines (see above).

## Next steps

1. Train MuZero as an allocator over the stock ranker (`--dataset stock_allocator`; src/env/stock_allocator_env.py) and compare it with fixed top-k rules.
2. Deploy to AWS: the API as an ECS service, `run-daily` as an EventBridge-scheduled ECS task, PostgreSQL on RDS, the token in Secrets Manager, alarms on failed runs.
3. A point-in-time stock universe (without survivorship bias) before trusting any stock backtest.
