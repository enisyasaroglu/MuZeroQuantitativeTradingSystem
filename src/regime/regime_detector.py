"""
Market regime detection with a Gaussian hidden Markov model (HMM).

Each day is described by two numbers: the rolling mean and the rolling
volatility of daily log returns (20 days by default). A 3-state HMM fitted
on the TRAINING split groups days into states, which are named by their
mean return: "bear" (lowest), "sideways", "bull" (highest).

Two ways to label days, and why both exist:

* predict() uses the Viterbi path over the whole series it is given, so a
  label can depend on LATER days. Use it only to describe history after
  the fact, never as an input to a trading decision.
* filtered_probabilities() runs the forward algorithm, so the probability
  for day t uses days up to and including t only. This is the version the
  feature pipeline uses.

The model's parameters (and the feature scaling) come from the training
split only.
"""

import numpy as np
import pandas as pd
from hmmlearn.hmm import GaussianHMM


class RegimeDetector:
    """
    Fits a Gaussian HMM with `n_states` hidden states on
    [rolling mean return, rolling volatility] and labels each state by its
    mean return (lowest -> "bear", highest -> "bull", middle -> "sideways")
    so labels are semantically stable across re-fits.
    """

    def __init__(self, n_states: int = 3, window: int = 20, random_state: int = 42):
        self.n_states = n_states
        self.window = window
        self.random_state = random_state
        self.model = None
        self._state_to_label = {}
        self._label_order = ["bear", "sideways", "bull"][:n_states] if n_states <= 3 else None
        self._feature_mean = None
        self._feature_std = None

    def _make_features(self, log_returns: pd.Series) -> pd.DataFrame:
        """Rolling mean return and rolling volatility, both computed only
        from information available up to and including the current step
        (no centered/forward-looking windows)."""
        roll_mean = log_returns.rolling(self.window, min_periods=self.window).mean()
        roll_std = log_returns.rolling(self.window, min_periods=self.window).std()
        feats = pd.concat([roll_mean, roll_std], axis=1).dropna()
        feats.columns = ["roll_mean", "roll_std"]
        return feats

    def _standardize(self, feats: pd.DataFrame, fit: bool) -> np.ndarray:
        """
        Z-score roll_mean/roll_std before fitting the HMM.

        roll_mean (~1e-4 scale) and roll_std (~1e-2 scale) differ by
        ~2 orders of magnitude. Left unstandardized, this repeatedly
        caused EM to collapse: components would initialise onto a scale
        that only fit one of the two features well, one component would
        absorb essentially all the responsibility, and the other
        components' covariances would blow up to an uninformative
        fallback value -- at which point Viterbi decoding just picks the
        single well-fit component for every timestep regardless of the
        true underlying regime. Standardizing both features to comparable
        scale before fitting is the standard fix.

        fit=True computes and stores mean/std (call only on the training
        split); fit=False reuses previously stored training statistics
        (call on val/test), matching DataProcessor.normalize()'s
        train-only pattern.
        """
        if fit:
            self._feature_mean = feats.mean()
            self._feature_std = feats.std()
        if self._feature_mean is None:
            raise RuntimeError("Detector must be fit() before standardizing new data.")
        return ((feats - self._feature_mean) / (self._feature_std + 1e-12)).values

    def fit(self, train_log_returns: pd.Series, n_init: int = 10):
        """
        Fit on TRAINING data only.

        HMM parameter estimation (EM / Baum-Welch) is only guaranteed to
        find a local optimum, and a single random initialisation can
        converge to a degenerate solution (e.g. two states collapsing onto
        nearly the same mean while a third, genuinely distinct regime is
        left unreachable in the transition matrix). n_init independent
        fits are run from different random seeds and the highest
        log-likelihood model is kept -- the same practice sklearn's
        GaussianMixture uses via its own n_init parameter.
        """
        feats = self._make_features(train_log_returns)
        X = self._standardize(feats, fit=True)

        best_model, best_score = None, -np.inf
        for i in range(n_init):
            candidate = GaussianHMM(
                n_components=self.n_states,
                covariance_type="diag",
                n_iter=200,
                random_state=self.random_state + i,
            )
            candidate.fit(X)
            score = candidate.score(X)
            if np.isfinite(score) and score > best_score:
                best_model, best_score = candidate, score

        self.model = best_model

        # Map raw HMM state indices -> semantic labels by mean-return rank
        # (in STANDARDIZED space, which preserves ordering since it's a
        # monotonic affine transform of the original mean-return feature),
        # so "state 2" isn't an arbitrary, re-shuffled label across refits.
        state_means = self.model.means_[:, 0]  # standardized mean-return dimension
        order = np.argsort(state_means)  # ascending: lowest return first
        if self._label_order is not None:
            self._state_to_label = {state: label for state, label in zip(order, self._label_order)}
        else:
            self._state_to_label = {state: f"regime_{rank}" for rank, state in enumerate(order)}
        return self

    def predict(self, log_returns: pd.Series) -> pd.DataFrame:
        """
        Predict regime labels for a (val/test or any) log-return series
        using the ALREADY-FITTED model. Returns a DataFrame aligned to the
        input's index (rows lost to the rolling-window warmup are dropped,
        matching how technical indicators are handled elsewhere in this
        pipeline).
        """
        if self.model is None:
            raise RuntimeError("RegimeDetector.fit() must be called (on training data) before predict().")

        feats = self._make_features(log_returns)
        X = self._standardize(feats, fit=False)
        state_seq = self.model.predict(X)
        labels = [self._state_to_label[s] for s in state_seq]

        # One-hot columns for every fitted label, even ones this data never
        # visits, so every split has the same columns.
        result = pd.DataFrame({"regime": labels}, index=feats.index)
        all_labels = self._label_order or sorted(set(self._state_to_label.values()))
        for label in all_labels:
            result[f"regime_{label}"] = (result["regime"] == label).astype(float)
        return result

    def filtered_probabilities(self, log_returns: pd.Series) -> pd.DataFrame:
        """P(state | returns up to and including day t) for every day t.

        Forward algorithm with the fitted HMM, normalised at every step.
        Unlike predict(), appending later days never changes earlier rows.
        Rows lost to the rolling-window warm-up are dropped.

        Returns:
            A DataFrame with one column per regime label, named
            "p_<label>", aligned to the input's index.
        """
        if self.model is None:
            raise RuntimeError("RegimeDetector.fit() must be called (on training data) first.")
        feats = self._make_features(log_returns)
        x = self._standardize(feats, fit=False)

        means = self.model.means_
        covars = np.array([np.diag(c) if np.ndim(c) == 2 else c for c in self.model.covars_])
        log_emission = -0.5 * (
            np.log(2 * np.pi * covars)[None, :, :] + (x[:, None, :] - means[None, :, :]) ** 2 / covars[None, :, :]
        ).sum(axis=2)

        probs = np.empty((len(x), self.n_states))
        prior = self.model.startprob_
        for t in range(len(x)):
            if t > 0:
                prior = probs[t - 1] @ self.model.transmat_
            weights = prior * np.exp(log_emission[t] - log_emission[t].max())
            probs[t] = weights / weights.sum()

        columns = {state: f"p_{label}" for state, label in self._state_to_label.items()}
        frame = pd.DataFrame(probs, index=feats.index).rename(columns=columns)
        order = [f"p_{label}" for label in (self._label_order or sorted(self._state_to_label.values()))]
        return frame[order]

    def fit_predict_pipeline(self, train_returns: pd.Series, *other_split_returns: pd.Series):
        """
        Convenience: fit on train_returns, then predict on train_returns
        itself plus every other split passed in (val, test, ...), all
        using the train-fitted model. Mirrors DataProcessor.normalize()'s
        train-only-statistics pattern.
        """
        self.fit(train_returns)
        return tuple(self.predict(r) for r in (train_returns,) + other_split_returns)
