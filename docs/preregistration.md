# Pre-registration: final MVP experiment

Written on 2026-11-16, before any of the runs below were trained or evaluated. Its purpose is to fix the models, data and analysis in advance, so the single test-split evaluation cannot be steered by its own results.

## Code and data

- Branch `improve/mvp-completion`. Changes since the October results: MuZero training is seeded, window ends are treated as truncated and bootstrapped in both agents, PPO always saves its final model.
- Data: `data/processed/{train,val,test}_data.csv` as produced by `python3 -m src.pipeline.processor` from the cached Yahoo Finance file `raw_data_SPY_2010-01-01_2026-01-01.csv`. The October validation results reproduce exactly on these files.

## Runs

| Agent | Seeds | Episodes | Settings | Model evaluated |
|---|---|---|---|---|
| MuZero | 1, 2, 3 | 500 | `MuZeroConfig` defaults (rewards x100, 150 simulations) | `muzero_checkpoint_500.pth` |
| PPO | 1, 2, 3 | 500 | `PPOConfig` defaults, raw rewards | `ppo_final.pth` |

No checkpoint selection on validation results. No hyperparameter changes after seeing results. If a run crashes, it is rerun with the same seed; this is recorded.

## Evaluation

1. Validation split (2021-09-03 to 2023-10-30 traded days) for all six models and the three baselines (buy-and-hold, cash, SMA(50)).
2. Test split (traded days from about 2024-04 to 2025-12-31), once, for the same six models and baselines, regardless of the validation outcome.

Each agent is played deterministically (MuZero temperature 0 without noise, PPO argmax), with the 0.1% cost per unit of position change, as in `evaluate.py`.

## Analysis

- Per run: total return, annualised Sharpe (risk-free rate 0), maximum drawdown, action distribution.
- Per agent: mean and range across the three seeds.
- Uncertainty: 95% circular block bootstrap intervals (block length 20 days, 5,000 resamples) for each agent's Sharpe ratio, using the seed-averaged daily return series, and for the paired Sharpe difference against buy-and-hold on the same days.
- The primary question: is either agent's Sharpe difference against buy-and-hold distinguishable from zero on the test split? An interval that includes zero means no detectable difference.

## What would change the conclusion

The October finding (no agent beats doing nothing in a meaningful way) would be revised only if an agent's test-split Sharpe difference against buy-and-hold has a 95% interval that excludes zero. One such result from three seeds and one asset would still be reported as preliminary.

## Amendment (2026-11-16, during training, before any evaluation of the new models)

Three rule-based strategies are added to the evaluation as extra reference points, with their default parameters and no tuning: momentum (126-day lookback, skipping the latest 5 days), mean reversion (20-day z-score, entry at -2) and Donchian trend following (55-day entry, 20-day exit). They use the full downloaded price history to warm up their lookbacks. They are reported separately, marked "extra", and are not part of the primary comparison above. With three extra rules, at least one may look good by chance on any one split. Their validation results were seen while checking that they were wired in correctly; their test results were not.

## Amendment 2 (2026-11-16, before training the runs below)

Two further experiments, with the same agent settings, seeds (1, 2, 3), episode counts and model choice (final checkpoint) as the main runs.

**Extended features.** Dataset `extended`: the base features plus five macro features from FRED (log VIX, 5-day VIX change, 10y-2y term spread, 20-day change in the 10-year yield, 3-month T-bill rate; all lagged one trading day) and three forward-filtered HMM regime probabilities (HMM fitted on training returns only). Question: does the extra information change either agent's validation or test Sharpe relative to the same agent on `base`? Compared by the paired Sharpe difference (extended minus base, seed-averaged returns) with the same block bootstrap.

**Multi-asset allocation.** Dataset `multi_asset`: six ETFs (SPY, EFA, EEM, IEF, TLT, GLD), base features per asset. The agent picks one of nine portfolios each day (cash, equal weight, all-in one ETF, or a risk-parity allocation re-solved every 20 days). Primary benchmark: daily-rebalanced equal weight. Reference baselines: cash, all-SPY, and five optimisers (risk parity, mean-variance, HRP, minimum CVaR, PSO), each re-solved every 20 days on the previous 60 days.

**Costs.** All primary results use the `baseline` cost profile (0.1% per unit traded), as before. The `realistic` (adds 2 bp slippage, 0.5%/yr short borrow, cash earning the lagged 3-month T-bill rate) and `high` profiles are reported as sensitivity checks, with Sharpe measured against the same T-bill rate.

**Regimes.** For the test split, each day is labelled by its most likely forward-filtered regime (bear, sideways, bull), and every strategy's return and Sharpe are reported within each regime. This is descriptive; no regime result is treated as a finding on its own.

Note: the risk-parity optimiser had a scaling bug (it always returned equal weights at daily-return scale). It was found and fixed while building the multi-asset baselines, before any multi-asset model was trained.

The validation results of the multi-asset baselines (not of any agent) were seen while checking the optimiser fix.

## Record of interrupted runs (2026-11-16)

All nine MuZero runs (base, extended and multi-asset, seeds 1-3) stopped before episode 500 when the session that launched them ended: base at episodes 470-495, extended at 325-370, multi-asset at 205-220. The PPO runs had finished. As stated above, the stopped runs are rerun from scratch with the same seeds and settings; none of their checkpoints is evaluated. They are kept in `runs/final/interrupted_2026-11-16/` (the base runs also predate the dataset field in the run config).

The reruns use the committed code plus one addition that does not change training: `main_muzero.py --resume` saves the optimiser, replay buffer and random number generator states with each checkpoint, so a stopped run continues exactly where it left off (tested: a run stopped and resumed gives the same weights and history as one that never stopped). Each process runs with one CPU thread (`OMP_NUM_THREADS=1`) because nine run side by side.

On 2026-11-17 the disk filled up (the first version of the state file stored the replay buffer uncompressed, up to 1.2 GB per run) and seven runs stopped; an eighth was stopped by mistake while cleaning up. The state format was changed to compress observations losslessly (14-49 MB per run), the existing states were converted after a round-trip check, and every run was resumed from its last saved state. Because resuming is exact, the final models are the same as uninterrupted runs would have produced.

## Amendment 3 (2026-11-17, before training or evaluating any SAC model)

**SAC with continuous weights.** Soft Actor-Critic (Haarnoja et al., 2018) is added as a further baseline on the `multi_asset` dataset only. Unlike MuZero and PPO, which pick one of nine portfolios, SAC chooses any long-only weighting of the six ETFs and cash: its 7 outputs in [-1, 1] become weights by softmax(5 x action) (`MultiAssetWeightsEnv`; same data, timing and cost accounting as the menu environment, tested to give identical values for identical weights).

- Seeds 1, 2, 3; 500 episodes of 252 days; `SACConfig` defaults (rewards x100 as for MuZero, automatic entropy tuning, 5,000 random warm-up steps); the final model `sac_final.pth` is evaluated, with no checkpoint selection.
- Evaluated with the deterministic (mean) action on the validation split and once on the test split, under the same cost profiles as the other multi-asset runs.
- Primary comparison: Sharpe difference against daily-rebalanced equal weight, seed-averaged daily returns, 95% circular block bootstrap (20-day blocks, 5,000 resamples), as for MuZero and PPO. SAC is compared with MuZero and PPO descriptively only.
- Question: does choosing weights freely, rather than from a menu, give an agent an edge over equal weight after costs?

No multi-asset agent results (MuZero, PPO or SAC) on the validation or test split have been seen at the time of writing.
