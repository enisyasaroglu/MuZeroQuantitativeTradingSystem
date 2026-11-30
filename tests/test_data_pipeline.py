"""
End-to-end checks of DataProcessor.process() on synthetic prices: the
splits are non-empty and separated by the embargo, no NaNs survive, and
every split is scaled with training statistics only.
"""

import numpy as np
import numpy.testing as npt
import pandas as pd
import pytest

from configs.base_config import config
from src.pipeline.processor import DataProcessor


@pytest.fixture(scope="module")
def raw_prices():
    rng = np.random.default_rng(0)
    n = 2000
    price = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))
    return pd.DataFrame({
        "date": pd.date_range("2015-01-01", periods=n, freq="B"),
        "tic": "SPY",
        "open": price, "high": price * 1.01, "low": price * 0.99, "close": price,
        "volume": rng.integers(1_000_000, 5_000_000, n),
    })


@pytest.fixture(scope="module")
def processed(raw_prices):
    proc = DataProcessor()
    return proc, proc.process(raw_prices)


def raw_splits(proc, raw_prices):
    return proc.split_data(proc.add_log_returns(proc.clean_data(raw_prices)))


def test_splits_are_non_empty_and_separated_by_the_embargo(processed, raw_prices):
    proc, _ = processed
    train_raw, val_raw, test_raw = raw_splits(proc, raw_prices)
    assert len(train_raw) and len(val_raw) and len(test_raw)
    full = proc.add_log_returns(proc.clean_data(raw_prices))
    position = {d: i for i, d in enumerate(full["date"])}
    assert position[val_raw["date"].iloc[0]] - position[train_raw["date"].iloc[-1]] == config.EMBARGO_DAYS + 1
    assert position[test_raw["date"].iloc[0]] - position[val_raw["date"].iloc[-1]] == config.EMBARGO_DAYS + 1


def test_no_missing_values_survive(processed):
    _, splits = processed
    for split in splits:
        assert split.isnull().sum().sum() == 0


def test_every_split_is_scaled_with_training_statistics(processed, raw_prices):
    proc, (train, val, test) = processed
    train_raw, val_raw, test_raw = raw_splits(proc, raw_prices)
    feats = [proc.add_technical_indicators(s) for s in (train_raw, val_raw, test_raw)]
    cols = [c for c in list(config.TECH_INDICATORS) + ["volume"] if c in feats[0].columns]
    mean, std = feats[0][cols].mean(), feats[0][cols].std()
    for got, raw in zip((train, val, test), feats):
        npt.assert_allclose(got[cols].values, ((raw[cols] - mean) / (std + 1e-8)).values, atol=1e-6)
