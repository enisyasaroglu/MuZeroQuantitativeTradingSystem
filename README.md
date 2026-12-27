# QMind: rule-based trading with the discipline built in

QMind is a daily trading platform for running systematic portfolios by their rules rather than by impulse. Each portfolio has a strategy that proposes target weights. An independent risk engine approves, trims or blocks those weights. Orders go to a simulated broker or to an Alpaca paper account, and every decision is recorded with the reason for it. Strategies are judged with out-of-sample tests that allow for luck, not with flattering backtests.

It began as my final-year project at the University of Greenwich, a study of whether DeepMind's MuZero can plan its way to better trades. It didn't, and that study is now one research section of the platform ([findings](docs/findings.md)).

**Status:** paper trading only, no real money. On the evidence so far, no strategy here beats simply holding SPY on return (see [Results](#results)). The platform is built to find that out honestly.

## How a trading day works

```
prices (Yahoo, after the close) ─▶ strategy: target weights
                                        │
                                        ▼
                     risk engine: approve / trim / block, with reasons
                                        │
                                        ▼
        orders ─▶ simulated broker (next close)  or  Alpaca paper (next open)
                                        │
                                        ▼
         ledger: positions, fills, income, risk events, run log ─▶ web app and alerts
```

1. After each NYSE session (the calendar includes early closes and holidays), the service downloads prices. It waits up to four hours for a late session before giving up and sending an alert.
2. Each active portfolio's strategy returns target weights, using only data up to that close.
3. The risk engine applies the portfolio's limits in a fixed order: kill switch, maximum drawdown, daily loss, trailing stops, per-asset and asset-class caps, volatility target, gross exposure, rebalancing schedule and band. Every rule that fires is stored as a risk event.
4. Orders are filled at the next session, never at the price the decision was made on. Alpaca orders are whole-share opening-auction orders. Fills are read back by client order ID, and the broker account is the source of truth.
5. The day is written in one transaction and is idempotent: running it twice does nothing the second time.
6. Urgent problems go to Telegram and a run summary goes by email. After a run that traded, the service makes a backup.

## What's in it

| Area | What it does |
|---|---|
| **Strategies** | 20 built-in strategies in ten families: benchmark, risk-based allocation (risk parity, HRP, minimum variance, inverse volatility, volatility-managed), momentum (momentum, dual momentum), trend following (trend filter, MA crossover, vol-scaled trend), hedging with an inverse S&P 500 fund (market hedge, trend with hedge), mean reversion, a factor stock ranker over 102 large caps, Black-Litterman, a blend, and machine learning (a walk-forward gradient-boosted ranker, an online exponentiated-gradient learner, and a bandit that picks between strategies). Every setting is editable and saved as a preset. You can also write your own in a sandboxed Python editor, with versioning, and two trained RL agents, MuZero and PPO, run as learned agents. |
| **Risk** | Independent of the strategy, with editable limits per portfolio (each change needs a reason and is audited). It also shows VaR and CVaR, stress tests against past crises, exposure by asset class, a kill switch per portfolio and an emergency stop for all of them. |
| **Execution** | A simulated broker with fees, slippage, dividends, interest on cash and stock splits, plus an Alpaca paper adapter with retries and order reconciliation. |
| **Evaluation** | Walk-forward tests, comparison of many strategies at once, Sharpe over T-bills with bootstrap confidence intervals, deflated Sharpe that counts every configuration tried, rolling windows, regime analysis, stress tests and sensitivity. Reports are reproducible from a code hash and a data snapshot. |
| **Operations** | Alembic migrations on SQLite or PostgreSQL, verified backups with rotation, Docker Compose, and CI on GitHub Actions (Python 3.11 and 3.13, PostgreSQL 16, frontend type-check). |
| **Web app** | React and TypeScript, with the project on one page (Summary), then the Dashboard, Portfolios, Risk, Trade planner, Valuation, Strategies, Data sources and Settings. |

## Results

Six ETFs (SPY, EFA, EEM, IEF, TLT, GLD), rebalanced monthly, with next-close fills, 0.1% fees and 0.02% slippage, from December 2011 to November 2026 ([full report](docs/evaluations/new_strategies_2011_2026.report.md)):

| Strategy | CAGR | Sharpe (95% CI) | Max drawdown | 12-month windows beating SPY |
|---|---|---|---|---|
| SPY buy and hold | 14.4% | 0.79 (0.33 to 1.29) | -33.7% | – |
| Momentum (top 3) | 7.1% | 0.51 (0.06 to 0.96) | -27.7% | 27% |
| Black-Litterman | 5.9% | 0.58 (0.07 to 1.08) | -20.8% | 7% |
| Blend | 5.5% | 0.53 (0.05 to 1.00) | -13.9% | 13% |
| Equal weight | 6.0% | 0.48 (-0.02 to 0.99) | -24.1% | 7% |

How to read this:

- Over these 15 years, diversifying away from US equities cost return. No strategy beat SPY's return or Sharpe.
- What the strategies did offer was shallower falls. The blend's worst drawdown was 14%, against 34% for SPY.
- With 65 configurations tried, the best Sharpe that luck alone would produce is about 0.61, so none of these numbers is evidence of skill.

**MuZero.** It was tested once on a pre-registered test split with three seeds, then again inside the platform on later data it had never seen. Its Sharpe was 0.40, against 0.95 for equal weight and 1.11 for SPY. Its tree search changed nothing measurable, and two of the three seeds collapsed to a fixed allocation. Details are in [docs/findings.md](docs/findings.md).

## Engineering guarantees

- **No look-ahead.** A decision for day *t* uses data up to the close of *t-1*. Tests check this for every strategy, the indicators, the macro data and the regime model: changing day *t* must not change day *t*'s decision.
- **Realistic fills.** Orders fill at the next session, with costs, dividends, interest on cash and stock splits.
- **One code path.** Backtests and evaluations run the same daily engine that trades.
- **Everything is recorded.** Each day stores the strategy's weights, the approved weights, the orders, the fills, the risk events and the income. Configuration changes are audited.
- **Safe schema changes.** Starting the server never alters the database. `migrate` backs up first and runs in one transaction.
- **Tests.** More than 700 tests run on synthetic data, with no download or trained model needed. CI also runs them against PostgreSQL.

## Run it

```bash
pip install -e ".[service]"
(cd frontend && npm ci && npm run build)
export TRADING_API_TOKEN=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
python -m src.service migrate
python -m src.service backfill --start 2025-01-02    # replay past sessions as a simulation
python -m src.service serve                          # http://127.0.0.1:8000, API docs at /docs
```

To change things in the app, paste the token into Settings › Access; without it the app is read-only. To trade on Alpaca's paper account, set `TRADING_ALPACA_KEY_ID` and `TRADING_ALPACA_SECRET_KEY`, then turn on Settings › Trading › Trade automatically. With Docker (PostgreSQL, the API and the scheduler), run `cp .env.example .env && docker compose up -d --build`.

The full guide, with every risk rule, the API, the data model and the known limitations, is in [docs/service.md](docs/service.md).

## Repository layout

```
src/service/     The platform: daily engine, strategies, risk, brokers, evaluation, API, store, migrations
frontend/        The web app (React, TypeScript, Vite)
src/portfolio/   Portfolio optimisers used by the strategies (risk parity, HRP, Black-Litterman, ...)
src/pipeline/    Data download, validation, features and dataset splits
src/env/, src/agents/, src/networks/
                 Research: trading environments and the MuZero, PPO and SAC agents
main_*.py, evaluate.py
                 Research: training and pre-registered evaluation
cpp/             Optional C++ version of the backtest loop, with a guide and a benchmark
docs/            service.md (the platform), findings.md (the research), evaluations/ and results/ (reports)
tests/           Automated tests
```

## Limitations

- Paper trading only. The Alpaca adapter has been tested against a fake account and has not yet run a supervised live paper session.
- Prices come from Yahoo Finance, which is free and unofficial. That's fine for paper trading, not for real money.
- The stock universe is today's large caps, so stock backtests have survivorship bias.
- The service runs on one machine until it is hosted. If the laptop is asleep, it misses Alpaca's order window.
- Read endpoints have no authentication, so the API should sit on localhost or behind a login proxy.

## Roadmap

1. A supervised first week on Alpaca paper, then a few months of unattended paper trading measured against SPY.
2. Hosting on AWS: ECS for the API, a scheduled task for the daily run, RDS PostgreSQL and Secrets Manager.
3. A daily "what happened and why" view, explaining each portfolio's decision and flagging anything unusual.
4. A survivorship-free stock universe before any stock strategy is trusted.

## License

MIT
