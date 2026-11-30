"""Continuous-weights environment and the SAC agent: action mapping,
accounting, replay memory, reproducibility, exact resume, evaluation."""

import numpy as np
import pandas as pd
import pytest
import torch

from src.agents.sac.sac_agent import SACAgent, WindowReplayBuffer
from src.env.multi_asset_env import MultiAssetTradingEnv, MultiAssetWeightsEnv

TICKERS = ["AAA", "BBB", "CCC"]
TINY = {"num_episodes": 4, "episode_length": 20, "warmup_steps": 30, "batch_size": 8,
        "hidden_dim": 16, "checkpoint_every": 2, "buffer_size": 500}


def panel(n=150, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-01", periods=n).strftime("%Y-%m-%d")
    rows = []
    for k, tic in enumerate(TICKERS):
        returns = rng.normal(0.0003, 0.005 * (k + 1), n)
        rows += [{"date": d, "tic": tic, "log_return": r, "f": r * 10} for d, r in zip(dates, returns)]
    return pd.DataFrame(rows)


def test_actions_map_to_long_only_weights_that_reach_every_corner():
    env = MultiAssetWeightsEnv(panel(), use_dsr=False)
    assert env.action_space.shape == (4,)  # three assets plus cash
    equal = env.weights_from_action(np.zeros(4))
    assert equal == pytest.approx([0.25, 0.25, 0.25])  # a quarter left in cash
    all_in = env.weights_from_action(np.array([1.0, -1.0, -1.0, -1.0]))
    assert all_in[0] > 0.99 and all_in.sum() <= 1.0
    cash = env.weights_from_action(np.array([-1.0, -1.0, -1.0, 1.0]))
    assert cash.sum() < 0.01
    with pytest.raises(ValueError):
        env.weights_from_action(np.zeros(3))


def test_continuous_accounting_matches_the_discrete_environment():
    # Weights (1/3, 1/3, 1/3) are the discrete env's equal-weight action, so
    # every portfolio value must match: the same accounting serves both.
    discrete = MultiAssetTradingEnv(panel(), use_dsr=False)
    continuous = MultiAssetWeightsEnv(panel(), use_dsr=False)
    discrete.reset()
    continuous.reset()
    continuous.weights_from_action = lambda action: np.full(3, 1.0 / 3.0)
    for _ in range(30):
        discrete.step(1)
        continuous.step(np.zeros(4))
    np.testing.assert_allclose(continuous.portfolio_history, discrete.portfolio_history, rtol=1e-12)


def test_replay_memory_rebuilds_the_exact_observation():
    env = MultiAssetWeightsEnv(panel(), use_dsr=False)
    obs, _ = env.reset()
    buffer = WindowReplayBuffer(100, env.n_assets, 4)
    step, weights = env.current_step, env.current_weights.astype(np.float32)
    action = np.array([0.5, -0.2, 0.1, -1.0], dtype=np.float32)
    next_obs, reward, *_ = env.step(action)
    buffer.add(step, weights, action, reward, env.current_weights)
    batch = buffer.sample(1, env.observation_at)
    np.testing.assert_array_equal(batch["obs"][0], obs)
    np.testing.assert_allclose(batch["next_obs"][0], next_obs, rtol=1e-6)


def test_sac_update_runs_and_changes_the_actor():
    env = MultiAssetWeightsEnv(panel(), use_dsr=False)
    obs, _ = env.reset()
    from configs.sac_config import SACConfig
    agent = SACAgent(env.observation_space.shape, 4, SACConfig(hidden_dim=16))
    before = {k: v.clone() for k, v in agent.actor.state_dict().items()}
    batch = {"obs": np.stack([obs] * 8), "action": np.random.uniform(-1, 1, (8, 4)).astype(np.float32),
             "reward": np.ones(8, dtype=np.float32), "next_obs": np.stack([obs] * 8)}
    losses = agent.update(batch)
    assert set(losses) == {"critic", "actor", "entropy", "alpha"}
    assert all(np.isfinite(v) for v in losses.values())
    assert any(not torch.equal(before[k], v) for k, v in agent.actor.state_dict().items())
    action = agent.select_action(obs, deterministic=True)
    assert action.shape == (4,) and np.all(np.abs(action) <= 1.0)


def _train(tmp_path, name, **kwargs):
    import main_sac

    data_path = tmp_path / "train.csv"
    if not data_path.exists():
        panel(200).to_csv(data_path, index=False)
    main_sac.run_sac(run_dir=str(tmp_path / name), seed=5, data_path=str(data_path),
                     config_overrides=TINY, **kwargs)
    return torch.load(tmp_path / name / "sac_final.pth", weights_only=True)


def test_sac_training_is_reproducible(tmp_path):
    a, b = _train(tmp_path, "a"), _train(tmp_path, "b")
    assert all(torch.equal(a[k], b[k]) for k in a)
    assert (tmp_path / "a" / "training_history.csv").exists()
    assert (tmp_path / "a" / "run_config.json").exists()


def test_sac_resume_matches_an_uninterrupted_run(tmp_path, monkeypatch):
    import main_sac

    full = _train(tmp_path, "full")
    real_save = main_sac.save_state

    def save_then_crash(*args):
        real_save(*args)
        raise KeyboardInterrupt

    monkeypatch.setattr(main_sac, "save_state", save_then_crash)
    with pytest.raises(KeyboardInterrupt):
        _train(tmp_path, "split")
    monkeypatch.setattr(main_sac, "save_state", real_save)
    resumed = _train(tmp_path, "split", resume=True)
    assert all(torch.equal(full[k], resumed[k]) for k in full)
    history = pd.read_csv(tmp_path / "split" / "training_history.csv")
    assert list(history["cycle"]) == [1, 2, 3, 4]


def test_evaluator_plays_a_sac_checkpoint(tmp_path, monkeypatch):
    import evaluate

    _train(tmp_path, "run")
    test_df = panel(150, seed=9)
    monkeypatch.setattr(evaluate, "load_split", lambda dataset, split: (test_df, str(tmp_path / "train.csv")))
    out = tmp_path / "eval"
    evaluate.main(["--dataset", "multi_asset", "--split", "val", "--no-baselines", "--no-plots",
                   "--sac-ckpt", str(tmp_path / "run" / "sac_final.pth"), "--out-dir", str(out),
                   "--log-path", str(tmp_path / "log.csv")])
    frame = pd.read_csv(out / "val_sac_equity.csv")
    weights = frame[[f"weight_{t}" for t in TICKERS] + ["weight_Cash"]]
    np.testing.assert_allclose(weights.sum(axis=1), 1.0, rtol=1e-6)
    assert len(frame) == 150 - 60
    with pytest.raises(SystemExit):
        evaluate.parse_args(["--dataset", "base", "--sac-ckpt", "x.pth"])
