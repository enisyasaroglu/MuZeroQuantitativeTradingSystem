"""
Tests for reproducibility, window-end handling and look-ahead safety.

* A window that ends on its time limit is reported as truncated, and both
  learners bootstrap from the value of the final observation.
* Training runs with the same seed produce identical weights, and PPO
  always writes its final checkpoint.
* Indicators at day t do not change when later days are appended, and the
  saved normalisation statistics reproduce the scaling exactly.
"""

import json

import numpy as np
import pandas as pd
import pytest
import torch

from src.agents.ppo.ppo_agent import compute_gae
from src.env.trading_env import StockTradingEnv
from src.pipeline.processor import DataProcessor
from src.utils.replay_buffer import ReplayBuffer


# Synthetic data
def processed_frame(n=400, seed=0):
    """A small frame in the processed-data format the environment reads."""
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        "date": pd.date_range("2020-01-01", periods=n, freq="B").strftime("%Y-%m-%d"),
        "tic": "SYN",
        "log_return": rng.normal(0.0, 0.01, n),
        "f1": rng.normal(size=n),
        "f2": rng.normal(size=n),
    })


def raw_ohlcv(n=300, seed=1):
    """A random-walk OHLCV frame in the raw-data format."""
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))
    open_ = close * np.exp(rng.normal(0, 0.003, n))
    high = np.maximum(open_, close) * (1 + rng.uniform(0, 0.01, n))
    low = np.minimum(open_, close) * (1 - rng.uniform(0, 0.01, n))
    return pd.DataFrame({
        "date": pd.date_range("2015-01-01", periods=n, freq="B"),
        "open": open_, "high": high, "low": low, "close": close,
        "volume": rng.integers(1_000_000, 5_000_000, n).astype(float),
        "tic": "SYN",
    })


# Window end
def test_window_end_is_truncated_not_terminated():
    env = StockTradingEnv(processed_frame(), use_dsr=False, window_size=20)
    env.reset(seed=0)
    for step in range(20):
        _, _, terminated, truncated, _ = env.step(2)
        assert terminated is False
        assert truncated is (step == 19)


def test_full_split_end_is_truncated():
    df = processed_frame(n=80)
    env = StockTradingEnv(df, use_dsr=False)
    env.reset()
    truncated = False
    steps = 0
    while not truncated:
        _, _, terminated, truncated, _ = env.step(1)
        assert terminated is False
        steps += 1
    assert steps == len(df) - env.lookback


def test_replay_buffer_bootstraps_past_episode_end():
    gamma, td, n = 0.9, 5, 6
    game = {
        "obs": [np.full((1, 1), i, dtype=np.float32) for i in range(n)],
        "actions": [0] * n,
        "rewards": [1.0] * n,
        "policies": [[1 / 3] * 3] * n,
        "values": [0.0] * n,
        "bootstrap_value": 10.0,
    }
    buf = ReplayBuffer(capacity=1, batch_size=1, unroll_steps=1, discount=gamma, td_steps=td)
    buf.save_game(game)

    def expected(idx):
        left = n - idx
        if left > td:
            return sum(gamma ** i for i in range(td)) + gamma ** td * game["values"][idx + td]
        return sum(gamma ** i for i in range(left)) + gamma ** left * game["bootstrap_value"]

    import random
    random.seed(0)
    for _ in range(100):
        batch = buf.sample_batch()
        idx = int(batch["observations"][0][0, 0])
        assert batch["target_values"][0][0] == pytest.approx(expected(idx))


def test_replay_buffer_without_bootstrap_key_matches_old_behaviour():
    game = {
        "obs": [np.zeros((1, 1))] * 3,
        "actions": [0] * 3,
        "rewards": [1.0] * 3,
        "policies": [[1 / 3] * 3] * 3,
        "values": [5.0] * 3,
    }
    buf = ReplayBuffer(capacity=1, batch_size=1, unroll_steps=3, discount=0.5, td_steps=5)
    buf.save_game(game)
    batch = buf.sample_batch()
    # Start index is always 0 (game length equals the unroll length).
    assert batch["target_values"][0] == pytest.approx([1.75, 1.5, 1.0])


def test_gae_bootstraps_truncated_episode_and_cuts_chain():
    rewards = torch.tensor([1.0, 1.0, 1.0])
    values = torch.tensor([0.5, 0.5, 0.5])
    dones = torch.tensor([0.0, 1.0, 1.0])
    bootstrap = torch.tensor([0.0, 2.0, 0.0])  # episode 1 truncated, episode 2 terminated
    gamma, lam = 0.9, 0.8
    adv = compute_gae(rewards, values, dones, bootstrap, gamma, lam)

    d1 = 1.0 + gamma * 2.0 - 0.5          # last step of episode 1, bootstrapped
    d0 = 1.0 + gamma * 0.5 - 0.5
    d2 = 1.0 + gamma * 0.0 - 0.5          # episode 2, true terminal
    assert adv[1].item() == pytest.approx(d1)
    assert adv[0].item() == pytest.approx(d0 + gamma * lam * d1)
    assert adv[2].item() == pytest.approx(d2)  # nothing carried across episodes


# Reproducibility of training runs
def _state_dicts_equal(a, b):
    return a.keys() == b.keys() and all(torch.equal(a[k], b[k]) for k in a)


def test_muzero_training_is_reproducible_with_a_seed(tmp_path):
    from main_muzero import run_muzero

    data_path = tmp_path / "train_data.csv"
    processed_frame().to_csv(data_path, index=False)
    overrides = {"episode_length": 20, "min_buffer_size": 1,
                 "updates_per_episode": 2, "batch_size": 4, "checkpoint_every": 100}
    for name in ("a", "b"):
        run_muzero(num_episodes=2, num_simulations=3, run_dir=str(tmp_path / name),
                   seed=7, data_path=str(data_path), config_overrides=overrides)

    a = torch.load(tmp_path / "a" / "muzero_checkpoint_2.pth", weights_only=True)
    b = torch.load(tmp_path / "b" / "muzero_checkpoint_2.pth", weights_only=True)
    assert _state_dicts_equal(a, b)

    saved = json.loads((tmp_path / "a" / "muzero_checkpoint_2_config.json").read_text())
    assert saved["seed"] == 7
    assert (tmp_path / "a" / "training_history.csv").exists()


def test_muzero_resume_matches_an_uninterrupted_run(tmp_path, monkeypatch):
    import main_muzero

    data_path = tmp_path / "train_data.csv"
    processed_frame().to_csv(data_path, index=False)
    overrides = {"episode_length": 20, "min_buffer_size": 1,
                 "updates_per_episode": 2, "batch_size": 4, "checkpoint_every": 2}
    kwargs = dict(num_episodes=4, num_simulations=3, seed=7, data_path=str(data_path),
                  config_overrides=overrides)

    main_muzero.run_muzero(run_dir=str(tmp_path / "full"), **kwargs)

    # Simulate a crash straight after the state at episode 2 is saved.
    real_save = main_muzero.save_training_state

    def save_then_crash(run_dir, episode, *args):
        real_save(run_dir, episode, *args)
        raise KeyboardInterrupt

    monkeypatch.setattr(main_muzero, "save_training_state", save_then_crash)
    with pytest.raises(KeyboardInterrupt):
        main_muzero.run_muzero(run_dir=str(tmp_path / "split"), **kwargs)
    monkeypatch.setattr(main_muzero, "save_training_state", real_save)
    assert not (tmp_path / "split" / "muzero_checkpoint_4.pth").exists()

    main_muzero.run_muzero(run_dir=str(tmp_path / "split"), resume=True, **kwargs)

    full = torch.load(tmp_path / "full" / "muzero_checkpoint_4.pth", weights_only=True)
    split = torch.load(tmp_path / "split" / "muzero_checkpoint_4.pth", weights_only=True)
    assert _state_dicts_equal(full, split)
    full_history = pd.read_csv(tmp_path / "full" / "training_history.csv")
    split_history = pd.read_csv(tmp_path / "split" / "training_history.csv")
    assert list(split_history["cycle"]) == [1, 2, 3, 4]
    pd.testing.assert_frame_equal(full_history, split_history)


def test_ppo_saves_final_checkpoint_and_is_reproducible(tmp_path, monkeypatch):
    import main_ppo

    monkeypatch.setattr(main_ppo, "EPISODE_LENGTH", 20)
    monkeypatch.setattr(main_ppo, "EPISODES_PER_UPDATE", 2)
    data_path = tmp_path / "train_data.csv"
    processed_frame().to_csv(data_path, index=False)

    # 4 episodes is a multiple of EPISODES_PER_UPDATE: the case where the
    # final checkpoint used to be skipped.
    for name in ("a", "b"):
        main_ppo.run_ppo(num_episodes=4, checkpoint_every=100, data_path=str(data_path),
                         run_dir=str(tmp_path / name), seed=3)

    a = torch.load(tmp_path / "a" / "ppo_final.pth", weights_only=True)
    b = torch.load(tmp_path / "b" / "ppo_final.pth", weights_only=True)
    assert _state_dicts_equal(a, b)


# Look-ahead safety of features and saved scaling
def test_indicators_do_not_change_when_later_data_is_appended():
    processor = DataProcessor()
    full = raw_ohlcv(n=300)
    with_future = processor.add_technical_indicators(full).set_index("date")
    without_future = processor.add_technical_indicators(full.iloc[:200]).set_index("date")

    cols = list(processor.tech_indicators)
    common = without_future.index
    pd.testing.assert_frame_equal(
        with_future.loc[common, cols], without_future.loc[common, cols],
        check_exact=False, rtol=1e-9, atol=1e-12,
    )


def test_saved_normalisation_stats_reproduce_the_scaling():
    processor = DataProcessor()
    raw = processor.add_log_returns(processor.clean_data(raw_ohlcv(n=400)))
    train, val, test = processor.split_data(raw)
    train_f, val_f, test_f = (processor.add_technical_indicators(d) for d in (train, val, test))
    _, val_n, _ = processor.normalize(train_f, val_f, test_f)

    stats = json.loads(json.dumps(processor.normalisation_stats))  # survives JSON
    eps = stats["epsilon"]
    for col in list(processor.tech_indicators) + ["volume"]:
        rebuilt = (val_f[col] - stats["mean"][col]) / (stats["std"][col] + eps)
        np.testing.assert_allclose(val_n[col].to_numpy(), rebuilt.to_numpy(), rtol=1e-9)
    rebuilt = (val_f["log_return"] - stats["mean"]["log_return"]) / (stats["std"]["log_return"] + eps)
    np.testing.assert_allclose(val_n["log_return_norm"].to_numpy(), rebuilt.to_numpy(), rtol=1e-9)
