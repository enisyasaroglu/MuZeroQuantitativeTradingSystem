# MuZero-Style Trading Agent

A research project that asks a simple question: can an agent that plans ahead trade better than one that only reacts?

I built it as my final-year project at the University of Greenwich. It adapts DeepMind's MuZero to daily SPY trading and compares it with a PPO baseline and three simple benchmarks. The project is a finished research study, still being tidied, and this page is clear about what works and what is not yet established.

## Key findings

- On synthetic sine-wave prices with a known pattern, both agents learned to trade profitably, so the learning code works.
- MuZero needed its rewards rescaled by 100 to learn. At raw scale the reward loss stayed flat and the policy locked onto one action.
- Daily SPY features carried no detectable linear signal: a logistic regression scored 50.4% on validation against 50.2% for always predicting "up".
- On the SPY validation window, no agent beat doing nothing, and MuZero's small lead over buy-and-hold came from one badly timed position change.

## Project status

In October 2026 I found and fixed two bugs in the planning code. The tree search ignored the immediate reward when choosing between actions, and the value targets left out the bootstrap term. I then rebuilt the training and evaluation so that every result can be traced to a configuration, a data fingerprint and a checkpoint. Results from the earlier version of this work cannot be reproduced from this repository, so I don't quote them.

The test split (January 2024 to December 2025) has not been evaluated. I will evaluate it once, on models chosen in advance from validation results.

## What the project explores

A reactive agent (PPO) maps what it sees today to an action. A planning agent (MuZero) first learns a small model of how the market moves, then uses that model to imagine what each action might lead to before choosing one.

Board games give MuZero a clean setting, and markets don't: prices are noisy, the rules drift, and the agent's own trades don't change the price. So the interesting question is whether planning helps at all, and an honest answer includes the case where it doesn't.

## How it works

```
Yahoo Finance data -> features and splits -> trading environment -> agent -> evaluation
```

**Data.** Daily SPY prices from Yahoo Finance, January 2010 to December 2025. Training uses 2010 to March 2021, validation uses June 2021 to October 2023, and test uses January 2024 to December 2025, with a 60-day gap between splits. The first 60 rows of each split serve only as lookback, so trading starts a little later. The features are volume, eight technical indicators (MACD, RSI-14, RSI-30, CCI, DX, ATR and two Bollinger bands) and the normalised log return. The agent also sees its current position.

**Environment.** The agent sees the previous 60 days and chooses Short, Neutral or Long. It earns that position multiplied by the next day's return, minus a 0.1% fee for each unit of position change, so switching from Short to Long costs 0.2%. It decides after one close and trades at that same close, which assumes a market-on-close order.

**MuZero agent.** Three networks work together: one encodes the last 60 days into a latent state, one predicts the next state and reward for a chosen action, and one outputs a policy and a value. A tree search over the learned model scores each action as its predicted reward plus the discounted value of where it leads. Training rewards are multiplied by 100, because raw daily returns are too small for the learned model to use.

**PPO baseline.** A standard actor-critic agent with its own LSTM encoder, trained in the same environment on unscaled rewards.

**Benchmarks.** Buy-and-hold, always-cash, and a 50-day moving average (long when the previous close was above its average).

## Guarding against look-ahead bias

- Splits are chronological, with a 60-day gap between them.
- Normalisation statistics come from the training split only.
- Indicators measured in price units are divided by the close, so they stay on the same scale as the index rises.
- The observation window ends the day before the return it is paid on, and tests prove this for the environment, the portfolio code and the strategy base class.

Still to add: a test that features at time *t* don't change when later data is appended, and saving the normalisation statistics with each model.

## Training and evaluation

Each training episode is a random 252-day window of the training data, played with exploration switched on. Evaluation plays a full split in order with exploration off: MuZero with temperature 0, PPO taking its most likely action.

Each evaluation records the dates traded, the data and checkpoint fingerprints and the configuration used, and appends a line to a local `logs/evaluation/evaluation_log.csv`. Validation is for choosing models and the test split is reported once. The validation window has been evaluated several times during diagnosis, so it is not a clean holdout.

## Results

These are validation results from one run per agent (seed 42), over 542 trading days from 2021-09-03 to 2023-10-30.

| Strategy | Total return | Sharpe | Max drawdown | Actions |
|---|---|---|---|---|
| Cash | 0.00% | 0.00 | 0.00% | 100% neutral |
| MuZero | -4.19% | -0.01 | -23.14% | 19.9% short, 80.1% long |
| PPO | -4.66% | -0.03 | -23.39% | 13.8% neutral, 86.2% long |
| Buy-and-hold | -5.24% | -0.03 | -24.50% | 100% long |
| SMA(50) | -16.83% | -0.70 | -22.45% | 45.8% neutral, 54.2% long |

How to read this:

- No agent beat cash. A Sharpe ratio measured over about two years is uncertain by roughly 0.7, so the differences between the agents are not meaningful.
- MuZero changed position once: Short until 2022-02-08, then Long. Its lead over buy-and-hold comes from the Short stretch, and the switch was badly timed.
- The single-asset environment slightly overstates the return of short positions, by an estimated 2.5% a year at 1% daily volatility. That is of the same size as MuZero's lead. See the findings document.
- MuZero trained on raw rewards was Long on every day and matched buy-and-hold exactly.

## Feature status

| Area | Status | Notes |
|---|---|---|
| Data pipeline | Implemented, tested | Truncation test and saved scaler still to add |
| Single-asset environment | Implemented, tested | Short accounting to be made exact |
| Differential Sharpe reward | Implemented, tested | Off in current runs. A flat-day bias was measured (+0.11 after losses, -0.06 after gains) |
| MuZero agent | Implemented, tested | One validated run. Seeds still to add |
| PPO baseline | Implemented, tested | Window-end handling to be fixed |
| Evaluation and benchmarks | Implemented | Run records, saved configs, evaluation log |
| Signal strategies | Implemented, tested | Momentum, mean reversion, trend following. Not yet wired into the evaluator |
| Risk manager | Implemented, tested | Evaluation overlay only. Not used in training |
| Portfolio optimisation | Implemented, partly reviewed | Optimiser methods themselves not yet reviewed |
| Multi-asset environment | Experimental | Tested contract. No evaluation path, and its data predates the current window |
| Regime detection | Experimental | Not reviewed |
| Backtesting engine | Partial | Cost models only |
| Order execution and brokers | Placeholder | |
| Docker and Terraform | Not yet reviewed | |

## Quickstart

```bash
pip install -e ".[dev]"

# 1. Download data and build the train, validation and test files
python3 src/pipeline/processor.py

# 2. Train. Each run writes its models and a configuration record to its folder.
python3 main_muzero.py --run-dir runs/muzero_001
python3 main_ppo.py --run-dir runs/ppo_001

# 3. Evaluate on the validation split (baselines are always included)
python3 evaluate.py --agent all --split val \
    --muzero-ckpt runs/muzero_001/muzero_checkpoint_500.pth \
    --ppo-ckpt runs/ppo_001/ppo_final.pth

# 4. Run the tests
pytest
```

A quick check that training runs: `python3 main_muzero.py --episodes 12 --simulations 20 --run-dir runs/smoke_test`. MuZero training takes about an hour for 500 episodes and PPO about five minutes, on a laptop CPU.

The slow sine-wave learning tests are skipped by default:

```bash
RUN_SLOW_TESTS=1 pytest tests/test_sin_wave.py tests/test_sin_wave_muzero.py -v -s
```

## Repository layout

```
configs/      Settings for data, MuZero and PPO
docs/         Findings and planning notes
src/pipeline/ Data download, validation, features and splits
src/env/      Trading environments and the Differential Sharpe reward
src/networks/ Neural network building blocks
src/agents/   MuZero (search and training) and PPO
src/utils/    Metrics, replay buffer, logging
src/portfolio, src/risk, src/regime, src/strategies, src/backtesting
              Portfolio, risk, regime and benchmark modules
tests/        Automated tests
notebooks/    Exploration and sanity checks
runs/         Training output (not tracked by git)
```

## Testing

181 tests run in a few seconds and use synthetic data, so no download or trained model is needed. A further two slow learning tests run on request. They cover the environment, the reward, search mechanics, the replay buffer, the metrics, the risk manager, the portfolio code and the strategies.

The most useful ones: the search prefers an action with a higher immediate reward, value targets add the correct bootstrap term, a trader who knows the sine rule earns more than 100 times its capital, and changing today's return never changes today's portfolio weights. Several of these failed before the October fixes.

## Limitations

- One asset, one data window, one random seed. Differences between agents are not statistically meaningful until this changes.
- The validation window is about two years long, so a Sharpe ratio measured on it is uncertain by roughly 0.7.
- Costs are a flat 0.1% per unit of position change, with no slippage, no cost for borrowing shares to short, and no interest on cash.
- The reward scale of 100 is a patch, not a principled fix, and its sensitivity is untested.
- The search uses 150 simulations per decision, far fewer than the original MuZero paper's 800.
- PPO is not compute-matched to MuZero and trained on unscaled rewards, so comparisons between them need care.
- Daily data and same-close execution suit research. They are not a model of live trading.

## Roadmap

Roughly in order:

1. Exact short-position accounting, then re-run the validation evaluation.
2. Three or more seeds per agent with bootstrap confidence intervals, and PPO on the same reward scale.
3. A forecaster baseline and a volatility-targeted buy-and-hold baseline.
4. One test-split evaluation, on models chosen in advance.
5. Leakage tests, saved normalisation statistics, and correct window-end handling in PPO.

Later, only against a written question: multi-asset portfolios and regime detection.

## Companion project

A second project applies swarm optimisation algorithms to constrained portfolio selection. It lives in its own repository and is the natural partner to this one: this project decides direction for one asset, and that one decides how to split capital across assets.

## References

- Schrittwieser et al. (2020), Mastering Atari, Go, chess and shogi by planning with a learned model, Nature.
- Moody and Wu (1997), Optimization of trading systems and portfolios.
- Vittori et al. (2021), Monte Carlo Tree Search for Trading and Hedging, ICAIF.

## License

MIT