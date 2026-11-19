# Results by market regime · base dataset · val split

Each day is labelled with the most likely regime from a 3-state HMM fitted on training returns only, using information up to the previous close (forward filter). Descriptive only: regimes are short, so these figures are noisy. Agents use seed-averaged returns.

Days per regime: sideways 271, bear 188, bull 83

| Strategy | bear: ann. return / Sharpe | sideways: ann. return / Sharpe | bull: ann. return / Sharpe |
|---|---|---|---|
| MuZero | -0.2% / -0.01 | +3.0% / 0.19 | -13.5% / -1.11 |
| PPO | +6.9% / 0.31 | -0.2% / -0.01 | -11.8% / -1.23 |
| Buy-and-Hold | -0.2% / -0.01 | +3.0% / 0.19 | -13.5% / -1.11 |
| Cash | +0.0% / 0.00 | +0.0% / 0.00 | +0.0% / 0.00 |
| SMA(50) | -11.1% / -1.09 | -3.2% / -0.27 | -16.2% / -1.38 |
| MeanReversion(20,2) | +16.9% / 0.92 | +5.6% / 0.67 | -3.0% / -0.64 |
| Momentum(126,5) | +6.0% / 0.69 | +1.9% / 0.14 | -13.5% / -1.11 |
| Trend(55,20) | -3.7% / -1.04 | -3.8% / -0.41 | -10.9% / -1.10 |
