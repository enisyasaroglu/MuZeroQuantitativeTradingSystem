# Findings

Status: November 2026. The pre-registered test split has been evaluated once (three seeds per agent; `docs/results/`), and the trained multi-asset agent has been tested again inside the trading service on later, unseen data (`docs/evaluations/`). The sections after "Final results" describe the earlier single-asset validation study of October 2026 and are kept as its record.

## Final results (November 2026)

Test split, 2024-04-25 to 2025-12-31, baseline costs, three seeds per agent, 95% block-bootstrap intervals on the seed-averaged daily returns:

| Dataset | Benchmark | MuZero Sharpe (seed range) | MuZero vs benchmark, Sharpe difference | Reading |
|---|---|---|---|---|
| SPY, base features | Buy and hold | 1.20 (1.20 to 1.20) | 0.00 to 0.00 | Every seed held SPY long on every day: it learned buy-and-hold |
| SPY, extended features | Buy and hold | 0.36 (0.00 to 1.02) | -2.88 to +0.94 | No detectable difference; seeds disagree widely |
| Six ETFs | Equal weight | 0.93 (0.41 to 1.73) | -1.18 to -0.20 | Worse than equal weight, beyond noise |

PPO did no better than the benchmarks either (six ETFs: -0.89 to +0.42 against equal weight).

Inside the trading service, with next-day fills, dividends, interest on cash and Sharpe over the T-bill rate, the six-ETF agent was tested on 2023-11-01 to 2026-11-13, after its training and validation data (`docs/evaluations/`):

- Seed 1, the one traded: Sharpe 0.40, against 0.95 for equal weight and 1.11 for SPY.
- The tree search adds nothing measurable. Seed 1 with and without search: Sharpe 0.40 and 0.39 (paired difference -0.37 to +0.40). Seed 2 picks risk parity on every day either way. Seed 3's network alone always holds cash; with search it does slightly worse.
- What a MuZero portfolio does depends on which training run it uses, not on planning: two of the three seeds collapsed to a single fixed portfolio.

Conclusion: in these settings MuZero learned either a fixed allocation or nothing useful, and its planning did not change that. The platform keeps it as a documented experiment and as one strategy among several, not as a source of edge.

## The stock ranker (November 2026)

Before training MuZero to choose how much to hold of a stock ranker's picks, the ranker itself was tested on the 102 large caps of `src/service/universe.py` (prices from Yahoo, 0.1% fees, decisions on 2005-2018 only unless stated). The universe is today's large caps, so every figure is optimistic, and momentum most.

- **Re-ranking daily destroys it.** Top 10 turned over 56 times a year; fees took its return from +257% to +63%. Rebalanced monthly (on the first session of each month), turnover fell to about 10 times a year.
- **Low volatility was the drag.** Monthly, top 10: momentum + low volatility + trend rule +180% (Sharpe 0.49); momentum + low volatility +290% (0.65); momentum + trend rule +1066% (0.75); momentum alone +1315% (0.78); low volatility alone +228% (0.65). An equal weight of all the stocks made +677% (0.77). Sharpe here is not over T-bills.
- **No blend beat equal weight on Sharpe.** Momentum earned more for more risk. The stock ranker's defaults are therefore momentum with the trend rule (which steps to cash in long declines), low volatility switched off; every part is a setting.
- The fixed menu (cash, half top 10, top 5, top 10, top 20) was also run once on the validation (2019 to Oct 2023) and test (from 31 Oct 2023) periods while checking the environment, with the original blend; those periods are therefore not untouched for the ranker's design, and any report will say so.

## Summary of the October 2026 validation study

- The learning code works. On synthetic sine-wave prices with a known pattern, both a PPO agent and a MuZero-style agent learned to trade profitably, while buy-and-hold earned about nothing.
- MuZero needed its rewards rescaled to learn. At raw scale (daily returns near 0.01) the reward loss stayed flat and the policy locked onto a single action. Multiplying rewards by 100 fixed this on the sine data.
- Daily SPY features carry no detectable linear signal for the next day's direction. A logistic regression scored 50.4% on validation, against 50.2% for always predicting "up".
- On the SPY validation window, no agent beat doing nothing. After correcting the short-position accounting, MuZero returned -5.13%, PPO -4.66%, buy-and-hold -5.24% and cash 0.00%. The differences between the agents are within noise. MuZero's earlier lead over buy-and-hold (1.05 points) was mostly an accounting artefact.
- In the trained MuZero agent, the tree search never changed a decision the network would have made without it.
- The honest conclusion is that the system can learn a pattern when one exists, and that daily SPY indicators did not offer one. This study does not show that planning helps or fails to help in markets.

## Question

Can an agent that plans ahead (a MuZero-style agent with tree search over a learned model) trade a daily equity index better than an agent that only reacts (PPO), and better than simple baselines?

## What I built

- A leakage-controlled data pipeline for daily SPY prices, with chronological splits, a 60-day gap between splits and normalisation fitted on the training split only.
- A Gymnasium trading environment. The agent sees the previous 60 days of 10 features plus its current position, chooses short, neutral or long, and earns that position times the next day's return minus a 0.1% fee per unit of position change.
- A MuZero-style agent (representation, dynamics and prediction networks, tree search, replay buffer with bootstrapped value targets) and a PPO agent.
- An evaluator that plays a full split in order and compares agents with buy-and-hold, always-cash and a 50-day moving average.
- Automated tests, including synthetic checks that prove the timing and the learning code.

## Evaluation protocol

| Item | Setting |
|---|---|
| Data | SPY daily, adjusted prices, Yahoo Finance, January 2010 to December 2025 |
| Training | 2010-01-06 to 2021-03-12 (2,815 rows) |
| Validation | 2021-06-10 to 2023-10-30 (602 rows). Trading starts 2021-09-03, giving 542 trading days |
| Test | 2024-01-30 to 2025-12-31 (483 rows). Not yet evaluated |
| Costs | 0.1% times the size of the position change. No slippage, borrow cost or interest on cash |
| Execution | The agent decides after one close and trades at that same close (a market-on-close assumption) |
| Training episodes | Random 252-day windows of the training data, with exploration on |
| Evaluation | Full split in order. MuZero uses temperature 0 and no noise. PPO takes its most likely action |
| Seeds | One per agent (seed 42) |

The validation window was evaluated several times while diagnosing earlier runs, so it is not a clean holdout. The test split has not been touched.

## Results

### 1. Sine-wave tests: does the learning code work?

The price is a sine wave with no drift. Each day's return follows from the previous two. Agents train on the first 1,000 rows and are evaluated on the last 500 (440 trading days). A trader who knows the rule ends above 100 times its starting capital, which proves the environment pays correctly.

| Agent | Training | Return | Actions (short / neutral / long) |
|---|---|---|---|
| Buy-and-hold | None | -0.10% | 0 / 0 / 440 |
| PPO | 400 episodes | +6,590.84% | not recorded |
| MuZero, raw rewards | 40 and 300 episodes | -0.10% | 440 / 0 / 0 |
| MuZero, rewards x100 | 300 episodes | +5,939.57% | 176 / 44 / 220 |

These sine runs used the earlier short-position accounting. The returns come from perfectly regular synthetic data. They show that the agents can learn a pattern that exists. They are not realistic performance figures.

### 2. Reward scale: the main technical finding

With raw rewards, MuZero's reward loss stayed at about 0.00009 for 300 episodes, and policy entropy fell to 0.60 by episode 50 (the maximum for three actions is about 1.10). The agent then played one action on every evaluation day. With rewards multiplied by 100, the reward loss fell from 0.097 (episode 50) to 0.021 (episode 300), actions were mixed, and the agent learned the rule.

My explanation is a hypothesis. With rewards near 0.01 the reward and value losses were tiny next to the policy loss, so the learned model had almost no gradient. The search had no action-specific signal, its visit counts became the policy target, and the network learned to imitate its own initial preference. The evidence is one seed, two scale values and synthetic data. The original MuZero paper handles reward and value scale with a transform rather than a constant, which I have not implemented.

### 3. Is there signal in the features?

A logistic regression on the same 10 features predicted whether the next day's return is positive.

| | Up-day rate | Model accuracy | Always-up accuracy |
|---|---|---|---|
| Training | 55.8% | 56.1% | 55.8% |
| Validation | 50.2% | 50.4% | 50.2% |

The model's 0.2-point gain on validation is far inside the noise of about 540 days (one standard error is about 2 points). The up-day rate also fell between the two periods, which is an example of the market drifting between training and testing.

### 4. SPY validation results

Window: 2021-09-03 to 2023-10-30, 542 trading days. Exact short-position accounting.

| Strategy | Total return | Sharpe | Max drawdown | Actions |
|---|---|---|---|---|
| Cash | 0.00% | 0.00 | 0.00% | 100% neutral |
| PPO (500 episodes, unscaled rewards) | -4.66% | -0.03 | -23.39% | 13.8% neutral, 86.2% long |
| MuZero (rewards x100, 500 episodes) | -5.13% | -0.03 | -23.76% | 19.9% short, 80.1% long |
| Buy-and-hold | -5.24% | -0.03 | -24.50% | 100% long |
| SMA(50) | -16.83% | -0.70 | -22.45% | 45.8% neutral, 54.2% long |

MuZero trained with raw rewards was Long on every day and matched buy-and-hold exactly. Its raw network policy, with no search, was also Long on all 542 days.

The scaled MuZero changed position once. It was Short for the first 108 trading days, switched to Long on 2022-02-08, and stayed Long for 434 days. The market fell much further after the switch than before it, so its one decision was badly timed. Its lead over buy-and-hold is now 0.11 points, which is indistinguishable from zero.

### 5. What the tree search does in the trained agent

Measured on the final MuZero checkpoint (rewards x100, 500 episodes), using the first 120 states of the validation window with exploration noise off and 150 simulations per decision.

- **Depth.** The median deepest level per decision was 149 and the mean node depth was 73.7, so the search is close to a single long line. The model was trained to unroll 5 steps, so most of that imagined depth lies beyond what it learned.
- **Concentration.** The most-visited action received 99.2% of visits, against 93.1% of the network's own prior. Visit entropy was 0.046 against 0.291 for the prior (maximum 1.099).
- **Effect on decisions.** The search's top action equalled the network's top action on 120 of 120 decisions. On this checkpoint, planning sharpened the network's preference and never changed a decision.
- **Selection tie.** On 7 of 8 sampled states, Short received exactly one visit despite a prior of 3 to 4%. All actions score zero on the first simulation, so the first in the list wins. This costs one simulation in 150 and puts a small floor on Short in the training targets. It is not fixed in the MVP.

These are single-checkpoint measurements on one stretch of data, taken on an always-Long path. They do not show that planning cannot help. They show that it did not help here.

## What the evidence supports

| Level | Statement | Basis |
|---|---|---|
| Demonstrated | The environment pays the return of the day after the decision | Oracle test, timing tests |
| Demonstrated | The earlier search and value-target bugs existed and are fixed | Failing tests that now pass |
| Demonstrated | PPO and MuZero can learn a known pattern | Sine tests (one seed) |
| Demonstrated | Without reward scaling, MuZero locked onto one action in the sine test | 440 of 440 days short |
| Demonstrated | The features hold no linear next-day signal on validation | Logistic regression |
| Demonstrated | The old short accounting overstated shorts, and fixing it cut MuZero's validation return by 0.94 points | Test and re-evaluation |
| Demonstrated | In the trained agent the search never changed the network's decision | 120 of 120 states |
| Reasonable inference | On SPY validation, no agent beat cash or buy-and-hold in a meaningful way | Table above, one seed |
| Uncertain | Whether a nonlinear or longer-horizon signal exists | Only a linear one-day check |
| Uncertain | Whether MuZero beats PPO in general | One seed, PPO trained on unscaled rewards, compute not matched |
| Uncertain | How any agent behaves on the test split | Not evaluated |

## Why planning may not help in a market

These points are my reasoning, supported by the results above, not proven results.

- The agent's actions do not move the market, so the next return is the same whatever it does. Actions change only its own position and its switching costs, which leaves little for a search to plan over.
- There is no self-play. The agent replays one fixed history instead of generating new experience as it improves.
- The signal is small and drifts. Chess rules never change, but the up-day rate here fell from 55.8% to 50.2% between training and validation.
- A simpler baseline would be a return forecaster plus a cost-aware position rule. I have not built it, so I cannot say what planning adds beyond it.

## Bugs found and fixed

- The MuZero search scored actions by value only and ignored the immediate reward. The normaliser also received the wrong quantity.
- Value targets left out the bootstrap term.
- The single-asset environment credited a short with exp(-r) - 1 per day, overstating it by about r squared per day. Fixed and covered by a test.
- The risk kill switch fired again immediately after its cooldown ended.
- A test script rewrote the real test data every time the test suite ran.
- The multi-asset environment omitted `net_return` on its final step and reported the end of a window as termination.
- The portfolio comparison compounded log returns inexactly, impossible weight constraints were silently broken, and rebalancing depended on step arithmetic.
- The evaluator picked the latest checkpoint by default and ignored the configuration saved with the model.

## Limitations

- One seed per agent and a validation window of about 2.1 years, so a Sharpe ratio is uncertain by roughly 0.7. Differences between agents are not statistically meaningful.
- The MuZero checkpoint was trained before the short-accounting fix, so a retrain might behave differently.
- The reward scale of 100 is a patch, not a principled fix, and its sensitivity is untested.
- PPO trained on unscaled rewards and is not compute-matched to MuZero (MuZero runs a 150-simulation search at every step).
- Window ends are treated as terminal in PPO, and MuZero adds no bootstrap there, which biases the last stretch of each window.
- The search goes far deeper than the 5 steps the model was trained to unroll, and its first simulation is a tie that favours the first action.
- Flat 0.1% cost, no borrow cost, no interest on cash, same-close execution, one asset, and daily Yahoo data. Adjusted prices are revised over time, so raw data is fingerprinted but not archived.
- The logistic regression and the search measurements were run as one-off scripts and are not yet in the repository.

## Next steps

1. Three or more seeds per agent, with bootstrap confidence intervals, and PPO trained on the same reward scale.
2. A forecaster baseline and a volatility-targeted buy-and-hold baseline.
3. One test-split evaluation, on models named in advance.
4. Leakage tests (features at time t unchanged when later data is appended) and saved normalisation statistics.
5. Move the signal check and the search measurements into scripts in the repository.

## Claims I do not make

- That the system is or could be profitable.
- That planning outperforms a reactive agent.
- That the agents identified market regimes.
- That the tree search is open-loop. It is a standard MuZero-style search over a learned latent model.

## Reproducing

Each run writes its configuration, a data fingerprint and the feature list next to its checkpoints. Every evaluation writes a run record and appends a line to a local `evaluation_log.csv`. See the README for commands.