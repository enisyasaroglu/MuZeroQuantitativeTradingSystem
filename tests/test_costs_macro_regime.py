"""
Tests for the cost model, the macro data timing and the regime filter.
"""

import numpy as np
import pandas as pd
import pytest

from src.env.costs import COST_PROFILES, CostModel, drifted_weights
from src.env.trading_env import StockTradingEnv
from src.pipeline.macro import (
    MACRO_FEATURES, align_to_trading_days, build_macro_inputs, macro_features, parse_fred_csv,
)
from src.regime.regime_detector import RegimeDetector
from src.utils.metrics import sharpe_ratio


# Cost model
def test_default_cost_model_matches_the_original_fee_formula():
    model = CostModel(fee_rate=0.001)
    r = 0.012
    net, parts = model.step_log_return([1.0], [r], [0.0])
    assert net == pytest.approx(np.log(1 + r) - 0.001)
    assert parts["turnover"] == pytest.approx(1.0)

    # Short earns log(1 - r); switching short -> long costs two units.
    net, _ = model.step_log_return([-1.0], [r], [1.0])
    assert net == pytest.approx(np.log(1 - r) - 0.002)


def test_cash_interest_borrow_and_slippage():
    model = CostModel(fee_rate=0.001, slippage=0.0005, borrow_rate_annual=0.02, earn_cash_interest=True)
    rf = 0.05
    # All cash: earns rf / 252, nothing traded.
    net, parts = model.step_log_return([0.0], [0.03], [0.0], rf_annual=rf)
    assert net == pytest.approx(np.log(1 + rf / 252))
    # Short from cash: own capital earns rf, short pays borrow, trade pays fee + slippage.
    net, parts = model.step_log_return([-1.0], [0.0], [0.0], rf_annual=rf)
    assert parts["cash"] == pytest.approx(rf / 252)
    assert parts["borrow"] == pytest.approx(0.02 / 252)
    assert net == pytest.approx(np.log(1 + rf / 252 - 0.02 / 252) - 0.0015)
    # Without earn_cash_interest, the rate is ignored.
    net, _ = CostModel().step_log_return([0.0], [0.0], [0.0], rf_annual=rf)
    assert net == 0.0


def test_cost_model_rejects_negative_rates():
    with pytest.raises(ValueError):
        CostModel(slippage=-0.001)


def test_drifted_weights_follow_prices():
    w = np.array([0.5, 0.5])
    r = np.array([0.10, 0.0])
    port = float(w @ r)
    np.testing.assert_allclose(drifted_weights(w, r, port), [0.55 / 1.05, 0.5 / 1.05])
    assert drifted_weights(w, r, port).sum() == pytest.approx(1.0)


def test_environment_pays_cash_interest_under_realistic_profile():
    n = 100
    df = pd.DataFrame({"date": pd.bdate_range("2020-01-01", periods=n).strftime("%Y-%m-%d"),
                       "tic": "X", "log_return": 0.0, "f": 0.0})
    env = StockTradingEnv(df, use_dsr=False, cost_model=COST_PROFILES["realistic"],
                          risk_free_annual=np.full(n, 0.0504))
    env.reset()
    _, reward, _, _, info = env.step(1)  # stay in cash
    assert reward == pytest.approx(np.log(1 + 0.0504 / 252))
    assert info["cash_interest"] == pytest.approx(0.0504 / 252)


def test_sharpe_with_a_risk_free_series():
    values = [100.0, 100.02, 100.04, 100.06]
    returns = np.diff(values) / values[:-1]
    rf = returns * 252  # exactly the cash return: excess is zero
    assert sharpe_ratio(values, risk_free_rate=rf) == 0.0
    with pytest.raises(ValueError):
        sharpe_ratio(values, risk_free_rate=[0.01, 0.02])


# Macro data
def test_parse_fred_csv_handles_missing_values_and_rejects_bad_files():
    text = "observation_date,DGS10\n2020-01-02,1.88\n2020-01-03,.\n2020-01-06,1.81\n"
    series = parse_fred_csv(text, "DGS10")
    assert np.isnan(series.iloc[1]) and series.iloc[2] == pytest.approx(1.81)
    with pytest.raises(ValueError):
        parse_fred_csv("date,OTHER\n2020-01-02,1\n", "DGS10")
    with pytest.raises(ValueError):
        parse_fred_csv("observation_date,DGS10\n2020-01-03,1\n2020-01-02,2\n", "DGS10")


def test_macro_values_are_lagged_by_one_trading_day():
    obs = pd.DataFrame({"X": [1.0, 2.0, 3.0, 4.0]},
                       index=pd.to_datetime(["2020-01-02", "2020-01-03", "2020-01-06", "2020-01-07"]))
    trading = pd.to_datetime(["2020-01-03", "2020-01-06", "2020-01-07", "2020-01-08"])
    aligned = align_to_trading_days(obs, trading)
    # Each trading day sees the value dated on the previous trading day.
    assert aligned["X"].tolist() == [1.0, 2.0, 3.0, 4.0]


def test_macro_alignment_does_not_fill_long_gaps():
    obs = pd.DataFrame({"X": [1.0]}, index=pd.to_datetime(["2020-01-01"]))
    trading = pd.to_datetime(["2020-01-02", "2020-02-03", "2020-02-04"])
    aligned = align_to_trading_days(obs, trading)
    # The last row's previous trading day is a month after the observation.
    assert aligned["X"].iloc[1] == 1.0 and np.isnan(aligned["X"].iloc[2])


class FakeFred:
    """Deterministic stand-in for FredSource, so tests need no network."""

    def fetch(self, series_id, start, end):
        dates = pd.bdate_range(start, end)
        rng = np.random.default_rng(abs(hash(series_id)) % 2**32)
        base = {"DGS10": 2.0, "DGS2": 1.0, "DTB3": 0.5, "VIXCLS": 18.0}[series_id]
        return pd.Series(base + np.cumsum(rng.normal(0, 0.05, len(dates))).clip(-0.4, None),
                         index=dates, name=series_id)


def test_macro_features_do_not_change_when_later_data_arrives():
    trading = pd.bdate_range("2015-01-01", "2016-12-30")
    full, rf_full = build_macro_inputs(trading, "2015-01-01", "2016-12-30", FakeFred())
    part, rf_part = build_macro_inputs(trading[:300], "2015-01-01", "2016-12-30", FakeFred())
    pd.testing.assert_frame_equal(full.iloc[:300], part)
    assert list(full.columns) == list(MACRO_FEATURES)
    assert not full.isna().any().any()
    assert (rf_full.iloc[:300].to_numpy() == rf_part.to_numpy()).all()


def test_macro_features_use_past_observations_only():
    macro = FakeFred()
    frame = pd.concat([macro.fetch(s, "2015-01-01", "2015-12-31")
                       for s in ("DGS10", "DGS2", "DTB3", "VIXCLS")], axis=1)
    full = macro_features(frame)
    changed = frame.copy()
    changed.iloc[200:] += 5.0  # change the future
    np.testing.assert_allclose(macro_features(changed).iloc[:200].to_numpy(),
                               full.iloc[:200].to_numpy(), equal_nan=True)


# Regimes
def synthetic_regime_returns(seed=0):
    """Alternating bull, choppy and crash blocks of 300 days."""
    rng = np.random.default_rng(seed)
    bull = lambda: rng.normal(0.0015, 0.006, 300)
    chop = lambda: rng.normal(0.0, 0.012, 300)
    crash = lambda: rng.normal(-0.004, 0.03, 300)
    return pd.Series(np.concatenate([bull(), chop(), crash(), bull(), chop(), crash()]))


def test_filtered_regime_probabilities_are_causal_and_valid():
    returns = synthetic_regime_returns()
    detector = RegimeDetector(n_states=3).fit(returns.iloc[:900], n_init=3)
    full = detector.filtered_probabilities(returns)
    part = detector.filtered_probabilities(returns.iloc[:1200])
    pd.testing.assert_frame_equal(full.loc[part.index], part)
    np.testing.assert_allclose(full.sum(axis=1), 1.0)
    assert list(full.columns) == ["p_bear", "p_sideways", "p_bull"]


def test_filtered_regimes_find_the_stress_periods():
    returns = synthetic_regime_returns()
    detector = RegimeDetector(n_states=3).fit(returns, n_init=3)
    probs = detector.filtered_probabilities(returns)
    # Middle of each block, away from the 20-day feature window's blur.
    # States are named by mean return, so a crash may be split between
    # "bear" and "sideways"; what must hold is that it is never "bull".
    for start, end in ((650, 850), (1550, 1750)):          # crash blocks
        assert probs.loc[start:end, "p_bull"].mean() < 0.05
        assert probs.loc[start:end, "p_bear"].mean() > 0.3
    for start, end in ((100, 250), (1000, 1150)):          # bull blocks
        assert probs.loc[start:end, "p_bull"].mean() > 0.9
