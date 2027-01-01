"""
Train Soft Actor-Critic to choose continuous portfolio weights over the
six-ETF universe (dataset `multi_asset`, MultiAssetWeightsEnv).

Each run writes, into --run-dir:
  * sac_checkpoint_<episode>.pth (actor weights) every `checkpoint_every`
    episodes and sac_final.pth at the end, for evaluation;
  * run_config.json: settings, seed, data fingerprint and features;
  * training_history.csv, one row per episode, rewritten every episode;
  * training_state.pt at every checkpoint (networks, optimisers, replay
    buffer, random number generators), so --resume continues exactly.

    python3 main_sac.py --run-dir runs/final/multi_asset_sac_seed1 --seed 1
    python3 main_sac.py --run-dir runs/final/multi_asset_sac_seed1 --seed 1 --resume
"""

import argparse
import os
import random
from dataclasses import asdict, replace

import numpy as np
import pandas as pd
import torch

from configs.sac_config import SACConfig
from src.agents.sac.sac_agent import SACAgent, WindowReplayBuffer
from src.env.factory import make_env
from src.pipeline.datasets import split_path
from src.utils.dashboard_logger import QuantRLLogger
from src.utils.run_utils import file_sha256, load_normalisation_stats, set_seed, write_json

DATASET = "multi_asset"
STATE_FILE = "training_state.pt"


def save_state(run_dir, episode, total_steps, agent, buffer, env, logger):
    state = {"episode": episode, "total_steps": total_steps, "agent": agent.state_dict(),
             "buffer": buffer.state_dict(), "python_rng": random.getstate(),
             "numpy_rng": np.random.get_state(), "torch_rng": torch.get_rng_state(),
             "env_rng": env.np_random.bit_generator.state, "history": logger.history}
    path = os.path.join(run_dir, STATE_FILE)
    torch.save(state, path + ".tmp")
    os.replace(path + ".tmp", path)


def load_state(run_dir, agent, buffer, env, logger):
    # weights_only=False: NumPy arrays and RNG states, from a run folder this script wrote.
    state = torch.load(os.path.join(run_dir, STATE_FILE), weights_only=False)
    agent.load_state_dict(state["agent"])
    buffer.load_state_dict(state["buffer"])
    random.setstate(state["python_rng"])
    np.random.set_state(state["numpy_rng"])
    torch.set_rng_state(state["torch_rng"])
    env_rng = np.random.default_rng()
    env_rng.bit_generator.state = state["env_rng"]
    env.np_random = env_rng
    logger.history = state["history"]
    return state["episode"], state["total_steps"]


def run_sac(run_dir="checkpoints/sac", seed=None, data_path=None, config_overrides=None, resume=False):
    overrides = dict(config_overrides or {})
    if seed is not None:
        overrides["seed"] = seed
    cfg = replace(SACConfig(), **overrides)
    data_path = data_path or split_path(DATASET, "train")
    if not os.path.exists(data_path):
        raise FileNotFoundError(f"{data_path} not found. Run `python3 -m src.pipeline.processor` first.")

    set_seed(cfg.seed)
    df = pd.read_csv(data_path)
    env = make_env(DATASET, df, window_size=cfg.episode_length, continuous=True)
    action_dim = env.action_space.shape[0]
    agent = SACAgent(env.observation_space.shape, action_dim, cfg)
    buffer = WindowReplayBuffer(cfg.buffer_size, env.n_assets, action_dim)

    os.makedirs(run_dir, exist_ok=True)
    write_json(os.path.join(run_dir, "run_config.json"), {
        "agent": "sac", "dataset": DATASET, "action": "softmax(5 * a) over assets + cash, a in [-1, 1]",
        "window_end": "truncated, bootstrapped from the next state", "data_path": data_path,
        "data_sha256": file_sha256(data_path), "normalisation_stats": load_normalisation_stats(data_path),
        "feature_cols": list(env.feature_cols), "tickers": list(env.tickers),
        "obs_shape": list(env.observation_space.shape), "sac_config": asdict(cfg),
    })
    logger = QuantRLLogger(agent_name="SAC", asset_symbol="ETF basket", total_episodes=cfg.num_episodes,
                           log_path=os.path.join(run_dir, "training_history.csv"))

    start_episode, total_steps = 1, 0
    if resume and os.path.exists(os.path.join(run_dir, STATE_FILE)):
        last, total_steps = load_state(run_dir, agent, buffer, env, logger)
        start_episode = last + 1

    logger.start_dashboard()
    try:
        for episode in range(start_episode, cfg.num_episodes + 1):
            obs, _ = env.reset(seed=cfg.seed if episode == 1 else None)
            values = [env.portfolio_value]
            sums = {"critic": 0.0, "actor": 0.0, "entropy": 0.0}
            updates = 0
            done = False
            while not done:
                step, weights = env.current_step, env.current_weights.astype(np.float32)
                if total_steps < cfg.warmup_steps:
                    action = np.random.uniform(-1.0, 1.0, size=action_dim).astype(np.float32)
                else:
                    action = agent.select_action(obs)
                obs, reward, terminated, truncated, _ = env.step(action)
                done = terminated or truncated
                buffer.add(step, weights, action, reward * cfg.reward_scale, env.current_weights)
                values.append(env.portfolio_value)
                total_steps += 1

                if total_steps >= cfg.warmup_steps:
                    for _ in range(cfg.updates_per_step):
                        losses = agent.update(buffer.sample(cfg.batch_size, env.observation_at))
                        for key in sums:
                            sums[key] += losses[key]
                        updates += 1

            n = max(updates, 1)
            logger.log_cycle(cycle=episode, portfolio_values=values, policy_loss=sums["actor"] / n,
                             value_loss=sums["critic"] / n, policy_entropy=sums["entropy"] / n)

            if episode % cfg.checkpoint_every == 0 or episode == cfg.num_episodes:
                torch.save(agent.actor.state_dict(), os.path.join(run_dir, f"sac_checkpoint_{episode}.pth"))
                save_state(run_dir, episode, total_steps, agent, buffer, env, logger)
        torch.save(agent.actor.state_dict(), os.path.join(run_dir, "sac_final.pth"))
    finally:
        logger.stop_dashboard()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train SAC on continuous ETF portfolio weights.")
    parser.add_argument("--run-dir", default="checkpoints/sac")
    parser.add_argument("--seed", type=int, default=None, help="Random seed (default: SACConfig.seed).")
    parser.add_argument("--episodes", type=int, default=None)
    parser.add_argument("--resume", action="store_true", help="Continue from training_state.pt in --run-dir.")
    args = parser.parse_args()
    run_sac(run_dir=args.run_dir, seed=args.seed, resume=args.resume,
            config_overrides={"num_episodes": args.episodes} if args.episodes else None)
