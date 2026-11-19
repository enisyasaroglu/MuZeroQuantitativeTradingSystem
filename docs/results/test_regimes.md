# Results by market regime · base dataset · test split

Each day is labelled with the most likely regime from a 3-state HMM fitted on training returns only, using information up to the previous close (forward filter). Descriptive only: regimes are short, so these figures are noisy. Agents use seed-averaged returns.

Days per regime: sideways 197, bull 162, bear 64

| Strategy | bear: ann. return / Sharpe | sideways: ann. return / Sharpe | bull: ann. return / Sharpe |
|---|---|---|---|
| MuZero | +57.4% / 1.75 | +15.9% / 1.19 | +11.5% / 1.02 |
| PPO | +63.3% / 2.22 | +12.5% / 1.06 | +14.5% / 1.61 |
| Buy-and-Hold | +57.4% / 1.75 | +15.9% / 1.19 | +11.5% / 1.02 |
| Cash | +0.0% / 0.00 | +0.0% / 0.00 | +0.0% / 0.00 |
| SMA(50) | +27.1% / 2.78 | +11.8% / 1.19 | +11.4% / 1.01 |
| MeanReversion(20,2) | +44.2% / 1.52 | -6.8% / -0.82 | +7.8% / 1.99 |
| Momentum(126,5) | +2.8% / 0.16 | +13.3% / 1.01 | +11.5% / 1.02 |
| Trend(55,20) | -7.8% / -2.28 | +10.4% / 1.37 | +9.7% / 0.87 |
