"""
Train the MuZero-style agent on the training split.

Each run writes, into --run-dir:
  * muzero_checkpoint_<episode>.pth every `checkpoint_every` episodes and
    at the final episode, each with a matching _config.json (settings,
    seed, data fingerprint and feature list);
  * training_history.csv, one row per episode, including the reward loss,
    rewritten after every episode;
  * training_state.pt at every checkpoint: optimiser, replay buffer and
    random number generators, so --resume continues the run exactly.

Examples:
    python3 main_muzero.py --run-dir runs/muzero_seed1 --seed 1
    python3 main_muzero.py --dataset multi_asset --run-dir runs/ma_muzero_seed1 --seed 1
    python3 main_muzero.py --dataset stock_allocator --run-dir runs/sa_muzero_seed1 --seed 1
    python3 main_muzero.py --run-dir runs/muzero_seed1 --seed 1 --resume
"""

import argparse
import os
import random
import zlib
from dataclasses import asdict, replace

import numpy as np
import pandas as pd
import torch

from configs.base_config import ProjectConfig
from configs.muzero_config import MuZeroConfig
from src.agents.muzero.muzero_agent import MuZeroAgent
from src.env.factory import make_env
from src.pipeline.datasets import split_path
from src.utils.dashboard_logger import QuantRLLogger
from src.utils.replay_buffer import ReplayBuffer
from src.utils.run_utils import file_sha256, load_normalisation_stats, set_seed, write_json
from src.utils.schedules import temperature_schedule

def save_checkpoint(agent, config, run_dir, episode, data_sha256, feature_cols,
                    normalisation_stats, dataset):
    path = os.path.join(run_dir, f"muzero_checkpoint_{episode}.pth")
    os.makedirs(run_dir, exist_ok=True)
    torch.save(agent.network.state_dict(), path)
    write_json(
        path.replace(".pth", "_config.json"),
        {
            "episode": episode,
            "dataset": dataset,
            "data_sha256": data_sha256,
            "feature_cols": list(feature_cols),
            "window_end": "truncated, bootstrapped from final search value",
            "normalisation_stats": normalisation_stats,
            **asdict(config),
        },
    )


STATE_FILE = "training_state.pt"


def _pack_game(game):
    """Compress a game's observations for the state file.

    Each observation is a 60-day window that overlaps the next one in all
    but one row, so zlib (fastest level) shrinks them about 16-fold. Saving
    them uncompressed made multi-asset state files over 1 GB each.
    """
    obs = np.stack(game["obs"])
    packed = {"zlib": zlib.compress(obs.tobytes(), 1), "shape": obs.shape, "dtype": obs.dtype.str}
    return {**game, "obs": packed}


def _unpack_game(game):
    packed = game["obs"]
    obs = np.frombuffer(zlib.decompress(packed["zlib"]), dtype=packed["dtype"]).reshape(packed["shape"])
    return {**game, "obs": list(obs.copy())}


def save_training_state(run_dir, episode, agent, buffer, env, logger):
    """Save everything needed to continue training exactly where it stopped.

    The network checkpoints alone are not enough: a resumed run also needs
    the optimiser's moment estimates, the replay buffer and every random
    number generator, or it becomes a different run. The file is written
    to a temporary name first so a crash never leaves a half-written state.
    """
    state = {
        "episode": episode,
        "network": agent.network.state_dict(),
        "optimizer": agent.network.optimizer.state_dict(),
        "buffer": [_pack_game(game) for game in buffer.buffer],
        "buffer_position": buffer.position,
        "python_rng": random.getstate(),
        "numpy_rng": np.random.get_state(),
        "torch_rng": torch.get_rng_state(),
        "env_rng": env.np_random.bit_generator.state,
        "history": logger.history,
    }
    path = os.path.join(run_dir, STATE_FILE)
    torch.save(state, path + ".tmp")
    os.replace(path + ".tmp", path)


def load_training_state(run_dir, agent, buffer, env, logger):
    """Restore a state saved by save_training_state; return its episode."""
    # weights_only=False: the file holds NumPy arrays and RNG states, and
    # is only ever read from a run folder this script wrote itself.
    state = torch.load(os.path.join(run_dir, STATE_FILE), weights_only=False)
    agent.network.load_state_dict(state["network"])
    agent.network.optimizer.load_state_dict(state["optimizer"])
    buffer.buffer = [_unpack_game(game) for game in state["buffer"]]
    buffer.position = state["buffer_position"]
    random.setstate(state["python_rng"])
    np.random.set_state(state["numpy_rng"])
    torch.set_rng_state(state["torch_rng"])
    env_rng = np.random.default_rng()
    env_rng.bit_generator.state = state["env_rng"]
    env.np_random = env_rng
    logger.history = state["history"]
    return state["episode"]


def run_muzero(num_episodes=None, num_simulations=None, run_dir="checkpoints", seed=None,
               data_path=None, config_overrides=None, dataset="base", resume=False):
    overrides = dict(config_overrides or {})
    if num_episodes is not None:
        overrides["num_episodes"] = num_episodes
    if num_simulations is not None:
        overrides["num_simulations"] = num_simulations
    if seed is not None:
        overrides["seed"] = seed
    config = replace(MuZeroConfig(), **overrides)
    project_config = ProjectConfig()
    data_path = data_path or split_path(dataset, "train")

    if not os.path.exists(data_path):
        raise FileNotFoundError(
            f"{data_path} not found. Run `python3 -m src.pipeline.processor` first."
        )
    set_seed(config.seed)
    df = pd.read_csv(data_path)
    data_sha256 = file_sha256(data_path)
    normalisation_stats = load_normalisation_stats(data_path)

    env = make_env(dataset, df, window_size=config.episode_length)
    # The action count comes from the environment (3 for one asset, more
    # for the multi-asset menu) and is saved with every checkpoint.
    config = replace(config, action_space_dim=int(env.action_space.n))
    agent = MuZeroAgent(config, env.observation_space.shape)
    buffer = ReplayBuffer(
        capacity=config.replay_buffer_capacity,
        batch_size=config.batch_size,
        unroll_steps=config.unroll_steps,
        discount=config.discount_factor,
        td_steps=config.td_steps,
    )

    logger = QuantRLLogger(
        agent_name="MuZero",
        asset_symbol={"multi_asset": "ETF basket", "stock_allocator": "Ranked stocks"}.get(
            dataset, project_config.TICKER),
        total_episodes=config.num_episodes,
        log_path=os.path.join(run_dir, "training_history.csv"),
    )
    start_episode = 1
    if resume and os.path.exists(os.path.join(run_dir, STATE_FILE)):
        start_episode = load_training_state(run_dir, agent, buffer, env, logger) + 1
    logger.start_dashboard()

    try:
        for episode in range(start_episode, config.num_episodes + 1):
            obs, _ = env.reset(seed=config.seed if episode == 1 else None)
            temperature = temperature_schedule(episode, config.num_episodes)
            portfolio_history = [env.portfolio_value]
            game = {"obs": [], "actions": [], "rewards": [], "policies": [], "values": []}

            terminated = truncated = False
            while not (terminated or truncated):
                action, policy, value = agent.select_action(obs, temperature=temperature)
                next_obs, reward, terminated, truncated, _ = env.step(action)

                game["obs"].append(obs)
                game["actions"].append(action)
                # Training rewards are scaled; see MuZeroConfig.reward_scale.
                game["rewards"].append(reward * config.reward_scale)
                game["policies"].append(policy)
                game["values"].append(value)

                portfolio_history.append(env.portfolio_value)
                obs = next_obs

            # The window ended on a time limit, so the value of the state it
            # ends in is still worth something. Store the search value of
            # that final observation for the replay buffer to bootstrap from.
            if truncated and not terminated:
                _, _, game["bootstrap_value"] = agent.select_action(
                    obs, temperature=0.0, add_exploration_noise=False
                )
            else:
                game["bootstrap_value"] = 0.0
            buffer.save_game(game)

            losses = {"policy": 0.0, "value": 0.0, "reward": 0.0, "entropy": 0.0}
            if buffer.size() >= config.min_buffer_size:
                for _ in range(config.updates_per_episode):
                    _, components = agent.update(buffer.sample_batch(), k_steps=config.unroll_steps)
                    for key in losses:
                        losses[key] += components[key] / config.updates_per_episode

            logger.log_cycle(
                cycle=episode,
                portfolio_values=portfolio_history,
                policy_loss=losses["policy"],
                value_loss=losses["value"],
                policy_entropy=losses["entropy"],
                reward_loss=losses["reward"],
            )

            if episode % config.checkpoint_every == 0 or episode == config.num_episodes:
                save_checkpoint(agent, config, run_dir, episode, data_sha256,
                                env.feature_cols, normalisation_stats, dataset)
                save_training_state(run_dir, episode, agent, buffer, env, logger)
    finally:
        logger.stop_dashboard()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--episodes", type=int, default=None)
    parser.add_argument("--simulations", type=int, default=None)
    parser.add_argument("--run-dir", default="checkpoints")
    parser.add_argument("--seed", type=int, default=None,
                        help="Random seed (default: MuZeroConfig.seed).")
    parser.add_argument("--dataset", default="base", choices=["base", "extended", "multi_asset", "stock_allocator"])
    parser.add_argument("--resume", action="store_true",
                        help="Continue from training_state.pt in --run-dir, if it exists.")
    args = parser.parse_args()
    run_muzero(
        dataset=args.dataset,
        num_episodes=args.episodes,
        num_simulations=args.simulations,
        run_dir=args.run_dir,
        seed=args.seed,
        resume=args.resume,
    )
