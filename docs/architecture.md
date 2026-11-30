# Architecture

This document explains how the system is put together, why it is put together that way, and where each guarantee (no look-ahead, reproducibility, identical accounting) is enforced. The README covers what the project found; this file covers how the code works.

## Scope

A research system for **daily** trading decisions on exchange-traded assets, with a paper-trading path. One Python package, one process per job, files and SQLite for state. It is not a low-latency system. This document covers the research code. The trading platform built on top of it (daily engine, risk engine, simulated and Alpaca paper brokers, PostgreSQL, web app) is described in [service.md](service.md).

## Components

```mermaid
flowchart LR
    subgraph Data["Data (src/pipeline)"]
        YF[Yahoo Finance<br/>data_fetcher.py] --> VAL[validation.py]
        FRED[FRED macro<br/>macro.py] --> PROC
        VAL --> PROC[processor.py<br/>indicators, splits,<br/>train-only scaling]
        HMM[regime_detector.py<br/>forward-filtered HMM] --> PROC
        PROC --> DS[(datasets.py<br/>base / extended /<br/>multi_asset)]
    end
    subgraph Env["Environments (src/env)"]
        COST[costs.py<br/>CostModel] --> SA[trading_env.py<br/>one asset]
        COST --> MA[multi_asset_env.py<br/>ETF menu]
        OPT[src/portfolio<br/>optimisers] --> MA
        FAC[factory.py] --> SA & MA
    end
    subgraph Agents["Agents (src/agents, src/networks)"]
        MZ[MuZero<br/>networks + MCTS + replay]
        PPO[PPO<br/>actor-critic]
        SAC[SAC<br/>continuous weights]
    end
    DS --> FAC
    FAC --> TRAIN[main_muzero.py<br/>main_ppo.py]
    TRAIN --> MZ & PPO
    MZ & PPO --> EVAL[evaluate.py]
    STRAT[src/strategies<br/>rule baselines] --> EVAL
    OPT --> EVAL
    RISK[src/risk<br/>kill switch] --> EVAL
    EVAL --> AGG[scripts/<br/>aggregate_results.py<br/>analysis_extras.py]
    MZ & PPO & STRAT --> PAPER[paper_trade.py]
    subgraph Exec["Execution (src/execution)"]
        PT[paper_trader.py] --> BRK[broker.py<br/>SimulatedBroker]
        PT --> LED[(ledger.py<br/>SQLite)]
    end
    PAPER --> PT
```

| Layer | Modules | Responsibility |
|---|---|---|
| Data | `src/pipeline/` | Download and cache prices (Yahoo) and macro series (FRED), validate them, compute features, split chronologically with an embargo, scale with training statistics, and save the three datasets. |
| Regimes | `src/regime/regime_detector.py` | Fit a 3-state Gaussian HMM on training returns; give forward-filtered state probabilities for any day. |
| Environments | `src/env/` | Turn a dataset into a Gymnasium environment: observations, actions, accounting and costs. One cost model serves both environments. |
| Agents | `src/agents/`, `src/networks/`, `src/utils/replay_buffer.py` | MuZero (representation, dynamics and prediction networks, tree search, n-step value targets), PPO (LSTM actor-critic, GAE) and SAC (twin critics, automatic entropy tuning; chooses continuous ETF weights). |
| Baselines | `src/strategies/`, `src/portfolio/` | Rule-based single-asset strategies; portfolio optimisers (risk parity, mean-variance, HRP, CVaR, PSO, ...). |
| Evaluation | `evaluate.py`, `src/utils/metrics.py`, `scripts/` | Play any agent or baseline through the same environment, record everything, aggregate seeds with bootstrap intervals. |
| Execution | `src/execution/`, `paper_trade.py` | Orders and fills, a simulated broker, a SQLite ledger and an idempotent daily runner for the research agents. The platform reuses the orders and the simulated broker; its own daily engine (`src/service/daily.py`) replaces this runner for paper trading. |

The daily trading service, its risk engine, backtests and the web app are described in [service.md](service.md).

## The timing model

Every number in this project depends on one rule:

> A decision for day *t* uses information up to the **close of day t-1** and earns the return from the close of *t-1* to the close of *t*.

Where it is enforced:

| Place | How |
|---|---|
| Environment observation | `observation_at(step)` returns rows `[step - 60, step)`; the step earns row `step`'s return. |
| Technical indicators | Computed from prices up to and including the row's own close; tested to be unchanged when later data is appended. |
| Macro data | A FRED value dated *d* is only usable from the next trading day (`align_to_trading_days`), so the agent at *t-1* sees values dated *t-2* or earlier. Tested. |
| Regime probabilities | Forward algorithm only (`filtered_probabilities`), never Viterbi; tested to be unchanged when later data is appended. |
| Normalisation | Mean and standard deviation from the training split only, saved to `normalisation_stats.json` and copied into every run record. |
| Splits | Chronological, with a 60-day embargo gap between train, validation and test. |
| Rule baselines | Decide from the signal at row *t-1*; tested by changing day *t*'s return and checking the action does not change. |
| Portfolio optimisers | `Portfolio.propose_weights(t)` sees returns strictly before *t*; tested the same way. |
| Paper trader | Decides after the close of *d* from rows up to *d*, fills at that close, earns the next day. Its replay matches the environment. |

The execution assumption behind the rule is a market-on-close order: the decision is made at the close and filled at the same close. This is optimistic for live trading (a real order must be sent before the close), and is stated as a limitation.

## Accounting

`src/env/costs.py` holds the only cost model. Per step, with weights *w* (negative = short):

- gross return = Σ wᵢ·Rᵢ (simple returns)
- plus idle cash × daily risk-free rate (only under profiles that pay interest)
- minus short notional × daily borrow rate
- minus (fee + slippage) × turnover, charged in log space

The `baseline` profile (0.1% per unit traded, nothing else) reproduces every October result exactly. `realistic` and `high` add slippage, borrow costs and cash interest. When cash earns interest, Sharpe ratios are measured against the same daily T-bill rate, so cash itself scores zero.

The single-asset environment holds an exact daily-rebalanced position of -1, 0 or +1 times equity. The multi-asset environment lets weights drift with prices and measures turnover from the drifted weights. The paper trader trades shares; for long and cash positions it matches the environment to within 0.01% (commission is charged in simple rather than log terms), and for shorts it also pays to rebalance the short back to -100% each day, which the environment does not.

## Interfaces (the replaceable parts)

| Seam | Defined in | Implementations | What it lets you change |
|---|---|---|---|
| Dataset | `src/pipeline/datasets.py` | base, extended, multi_asset | Feature sets and universes without touching scripts |
| Environment factory | `src/env/factory.py` | single-asset, multi-asset | Which environment a dataset uses |
| Cost model | `src/env/costs.py` | `COST_PROFILES` | Trading assumptions, in one place |
| Portfolio optimiser | `PortfolioOptimizerProtocol` in `src/portfolio/portfolio.py` | 9 methods in `src/portfolio/methods/` | The allocation behind the multi-asset "optimiser" action, and the baselines |
| Rule strategy | `SignalStrategy` in `src/strategies/base_strategy.py` | momentum, mean reversion, trend following | Baselines, with the one-day lag applied once in the base class |
| Service strategy | `Strategy` protocol in `src/service/strategies.py` | MuZero (`muzero_strategy.py`), equal weight, risk parity, momentum | What the live service and backtests trade; everything downstream (risk, orders, ledger, UI) is shared |
| Broker | `Broker` protocol in `src/execution/broker.py` | `SimulatedBroker` | Where orders are filled; a paper-trading API would implement the same two methods |
| Macro source | `FredSource` in `src/pipeline/macro.py` | FRED CSV endpoint; a fake in tests | Data provider |

Adding a new agent means: a training script that writes a checkpoint plus config, and a `build_<agent>(env, ckpt)` function in `evaluate.py` returning an `action_fn(observation)`. Everything downstream (evaluation, aggregation, paper trading) then works unchanged.

## Reproducibility

| Artefact | Where | What it pins down |
|---|---|---|
| Seeds | `--seed`, `set_seed()` in `src/utils/run_utils.py` | Python, NumPy and PyTorch RNGs, and the environment's window sampling. Tested: same seed, identical weights. |
| Data fingerprint | SHA-256 of the training CSV in every run config | Which data a model was trained on |
| Normalisation statistics | `normalisation_stats.json`, copied into every checkpoint config | The exact input scaling |
| Run configuration | `*_config.json` next to MuZero checkpoints, `run_config.json` for PPO | Every hyperparameter, dataset name and feature list |
| Training history | `training_history.csv` per run | Losses (including MuZero's reward loss) per episode |
| Evaluation log | `logs/evaluation/evaluation_log.csv` (tracked in git) | Every evaluation ever run, including every use of the test split |
| Pre-registration | `docs/preregistration.md` | Which models and analyses were fixed before results were seen |
| Locked dependencies | `requirements.lock.txt` | Exact package versions from a clean install |
| Container | `Dockerfile` | The whole environment (built and tested in CI) |

Raw Yahoo prices are adjusted retroactively when dividends are paid, so the raw download is fingerprinted but not archived; FRED data is cached under `data/raw/alternative/`.

## Testing strategy

| Kind | Examples |
|---|---|
| Unit | MCTS selection and backup, replay-buffer targets, GAE, cost model, metrics, every optimiser |
| Look-ahead | Indicators, macro features and regime probabilities unchanged when later data is appended; baseline actions unchanged when the current day's return changes; optimiser weights unchanged when the day they are paid on changes |
| Accounting | Exact short returns, cost formulas, drifted weights, multi-asset value by hand, paper replay equals the environment |
| Reproducibility | Same seed gives identical MuZero and PPO weights |
| Contract | Window ends are truncated, never terminated; every step reports `net_return` |
| Learning (slow, opt-in) | Both agents learn a sine-wave rule an oracle can exploit |
| Operations | Paper trader is idempotent, resumes after a stop, refuses a reused run id with new settings |

All tests use synthetic data, so they run offline in about a minute. CI runs lint and tests on Python 3.11 and 3.13 and builds the Docker image.

## Design decisions

| Decision | Choice | Alternatives | Trade-off | Status |
|---|---|---|---|---|
| Architecture | One package, modular by layer | Microservices | A daily job has no need for network boundaries; modules give the same separation without the operations cost | Keep |
| Language | Python + NumPy + PyTorch | C++/Rust | The bottleneck is MuZero's per-simulation network calls, a research cost, not a latency requirement | Keep |
| Data tooling | pandas | Polars | Data is a few thousand rows; pandas is what every dependency expects | Keep |
| State for paper trading | SQLite (standard library) | Postgres | One writer, small data, zero setup; the schema would move to Postgres unchanged if several processes needed it | Keep |
| Multi-asset actions | Menu of 9 portfolios | Continuous weights | Keeps MuZero's search small and actions interpretable; excludes most weightings | Keep, documented |
| Universe | 6 broad ETFs | Individual stocks | Avoids hindsight selection (NVDA, TSLA) and survivorship bias | Keep |
| Macro timing | 1-day publication lag | Same-day values | Conservative; slightly stale data | Keep |
| Regime labels | Forward filter | Viterbi | Causal; noisier labels | Keep |
| MuZero reward scale | Constant ×100 | Value/reward transform (as in the paper) | Simple, but untested sensitivity | Open question |
| Evaluation honesty | Pre-registration, one test pass, append-only log | Report the best run | Fewer impressive numbers, more credible ones | Keep |

## Deliberately not built

- **A live-money broker connection.** The platform trades an Alpaca *paper* account only (see [service.md](service.md)); no strategy has beaten a simple benchmark, so real money is not a goal.
- **News sentiment.** No free, reliable, timestamped source; a paid API key would be required.
- **Kubernetes, message queues.** One daily job and one API server do not need them; the platform runs under Docker Compose and is planned for AWS ECS.
