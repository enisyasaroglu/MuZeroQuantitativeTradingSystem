"""The MuZero stock allocator: its data splits, its environment's timing and
menu, agreement with the service's stock ranker, and a short training run."""

import json

import numpy as np
import pandas as pd
import pytest

from src.env.costs import CostModel
from src.env.stock_allocator_env import MARKET_FEATURES, MENU, StockAllocatorEnv, market_features
from src.pipeline import stock_allocator_data
from src.service.strategies import StockRanker


def stock_prices(stocks=30, days=900, seed=0, late=("S29",)):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2015-01-01", periods=days)
    drift = rng.normal(0.0003, 0.0005, stocks)
    steps = rng.normal(drift, rng.uniform(0.005, 0.03, stocks), size=(days, stocks))
    prices = pd.DataFrame(100 * np.exp(np.cumsum(steps, axis=0)), index=index,
                          columns=[f"S{i}" for i in range(stocks)])
    prices.loc[prices.index[:300], list(late)] = np.nan  # listed later
    return prices


def split_frame(prices, warm_up=400):
    frame = prices.copy()
    frame.insert(0, "in_split", (np.arange(len(frame)) >= warm_up).astype(int))
    frame.insert(0, "date", frame.index.strftime("%Y-%m-%d"))
    return frame.reset_index(drop=True)


@pytest.fixture(scope="module")
def env():
    return StockAllocatorEnv(split_frame(stock_prices()), cost_model=CostModel(fee_rate=0.001))


def test_splits_carry_warm_up_rows_that_are_never_traded(tmp_path, monkeypatch):
    prices = stock_prices(days=1200)
    monkeypatch.setattr(stock_allocator_data, "SPLITS", {
        "train": ("2015-01-01", "2017-06-30"), "val": ("2017-07-01", "2018-06-30"), "test": ("2018-07-01", None)})
    stats = stock_allocator_data.write(prices, str(tmp_path))
    val = pd.read_csv(tmp_path / "val_data.csv")
    assert val["in_split"].iloc[:stock_allocator_data.WARM_UP].eq(0).all()
    assert val.loc[val["in_split"] == 1, "date"].min() >= "2017-07-01"
    assert val.loc[val["in_split"] == 1, "date"].max() <= "2018-06-30"
    assert set(stats["mean"]) == set(MARKET_FEATURES)
    saved = json.loads((tmp_path / "normalisation_stats.json").read_text())
    train_env = StockAllocatorEnv(pd.read_csv(tmp_path / "train_data.csv"))
    assert train_env.stats["mean"] == pytest.approx(saved["mean"])  # training uses the saved scaling
    val_env = StockAllocatorEnv(val, stats=saved)
    assert str(val_env.dates[val_env._first].date()) >= "2017-07-01"


def test_features_use_only_past_closes():
    prices = stock_prices()
    full = market_features(prices)
    cut = market_features(prices.iloc[:600])
    pd.testing.assert_frame_equal(full.iloc[:600], cut)


def test_first_decision_is_in_the_split_with_a_full_window(env):
    assert env._first >= 400 and env._first >= env.lookback
    obs, _ = env.reset()
    assert obs.shape == (env.lookback, len(MARKET_FEATURES) + 1)
    assert not np.isnan(obs).any() and (obs[:, -1] == 0).all()  # starts in cash


def test_top_ten_is_the_service_ranker_at_the_previous_close(env):
    prices = stock_prices()
    ranker = StockRanker(k=10)
    for t in (env._first, env._first + 100, env._last - 1):
        expected = ranker.target_weights(prices.iloc[:t]).to_numpy()  # closes up to day t-1
        np.testing.assert_allclose(env.weights_for(3, t), expected)


def test_menu_weights_and_rewards(env):
    t = env._first
    invested = [env.weights_for(a, t).sum() for a in range(len(MENU))]
    assert invested[0] == 0 and invested[1] == pytest.approx(0.5) and invested[3] == pytest.approx(1.0)
    eligible = int((env.picks[t - 1] >= 0).sum())
    assert np.count_nonzero(env.weights_for(2, t)) == 5
    assert np.count_nonzero(env.weights_for(4, t)) == min(20, eligible)  # empty slots stay in cash
    assert set(np.flatnonzero(env.weights_for(2, t))) <= set(np.flatnonzero(env.weights_for(4, t)))
    env.reset()
    _, reward, _, _, info = env.step(3)
    target = env.weights_for(3, t)
    expected, _ = env.cost_model.step_log_return(target, env._simple_returns[t], np.zeros(env.n_assets))
    assert reward == pytest.approx(expected) and info["transaction_cost"] == pytest.approx(0.001)
    obs, reward, _, _, _ = env.step(0)
    assert obs[-1, -1] == 0 and reward < 0  # selling everything costs fees


def test_episode_ends_truncated_at_the_split_end(env):
    env.reset()
    steps, truncated = 0, False
    while not truncated:
        _, _, terminated, truncated, _ = env.step(0)
        assert not terminated
        steps += 1
    assert steps == env._last - env._first
    with pytest.raises(RuntimeError):
        env.step(0)


def test_muzero_trains_on_the_allocator(tmp_path):
    from main_muzero import run_muzero

    data_path = tmp_path / "train_data.csv"
    split_frame(stock_prices()).to_csv(data_path, index=False)
    overrides = {"episode_length": 20, "min_buffer_size": 1, "updates_per_episode": 2, "batch_size": 4,
                 "checkpoint_every": 100}
    run_muzero(num_episodes=2, num_simulations=3, run_dir=str(tmp_path / "run"), seed=1,
               data_path=str(data_path), config_overrides=overrides, dataset="stock_allocator")
    saved = json.loads((tmp_path / "run" / "muzero_checkpoint_2_config.json").read_text())
    assert saved["action_space_dim"] == len(MENU) and saved["dataset"] == "stock_allocator"
    assert saved["feature_cols"] == list(MARKET_FEATURES)


def test_picks_refresh_monthly_and_holdings_drift_in_between(env):
    env.reset()
    refreshes, held_turnover = [], []
    for _ in range(80):
        t = env.current_step
        _, _, _, _, info = env.step(3)
        if t > env._window_start and env.is_refresh(t):
            refreshes.append(t)
            np.testing.assert_allclose(info["weights"], env.weights_for(3, t))  # re-ranked, equal shares
        elif t > env._window_start:
            held_turnover.append(info["turnover"])
    assert len(refreshes) >= 3 and max(held_turnover) == 0  # mid-month, the same choice trades nothing
    mid_month = next(t for t in range(env.current_step + 1, env._last) if not env.is_refresh(t))
    while env.current_step < mid_month:
        env.step(3)
    _, _, _, _, info = env.step(1)  # a different choice mid-month trades at once, on this month's picks
    assert info["turnover"] > 0 and info["weights"].sum() == pytest.approx(0.5)
    assert set(np.flatnonzero(info["weights"])) <= set(np.flatnonzero(env.weights_for(3, refreshes[-1])))
