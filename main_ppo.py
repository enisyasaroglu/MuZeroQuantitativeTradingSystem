import argparse
import os
from dataclasses import asdict, is_dataclass

import pandas as pd
import torch

from configs.base_config import config
from configs.ppo_config import ppo_config
from src.env.factory import make_env
from src.pipeline.datasets import split_path
from src.agents.ppo.ppo_agent import PPOAgent
from src.utils.dashboard_logger import QuantRLLogger
from src.utils.schedules import entropy_coef_schedule
from src.utils.run_utils import file_sha256, load_normalisation_stats, set_seed, write_json

EPISODE_LENGTH = 252        # same as MuZero's episode_length
EPISODES_PER_UPDATE = 8     # about 2,000 steps per PPO update


def new_memory():
    return {'states': [], 'actions': [], 'log_probs': [],
            'values': [], 'rewards': [], 'dones': [], 'bootstrap_values': []}


def _settings(obj) -> dict:
    """Plain-data snapshot of a config object, safe to write as JSON."""
    if is_dataclass(obj) and not isinstance(obj, type):
        return asdict(obj)
    return {
        k: v for k, v in vars(obj).items()
        if not k.startswith('_') and isinstance(v, (int, float, str, bool, type(None)))
    }


def write_run_config(run_dir, num_episodes, data_path, env, seed, dataset="base") -> None:
    """Record exactly what this run used, so results can be traced later."""
    record = {
        'agent': 'ppo',
        'dataset': dataset,
        'num_episodes': num_episodes,
        'episode_length': EPISODE_LENGTH,
        'episodes_per_update': EPISODES_PER_UPDATE,
        'seed': seed,
        'reward': 'raw_net_return',
        'window_end': 'truncated, bootstrapped from critic value',
        'data_path': data_path,
        'data_sha256': file_sha256(data_path),
        'normalisation_stats': load_normalisation_stats(data_path),
        'feature_cols': list(env.feature_cols),
        'obs_shape': list(env.observation_space.shape),
        'ppo_config': _settings(ppo_config),
        'project_config': _settings(config),
    }
    write_json(os.path.join(run_dir, 'run_config.json'), record)


def run_ppo(num_episodes=500, checkpoint_every=5, data_path=None,
            run_dir='checkpoints', seed=None, dataset='base'):
    data_path = data_path or split_path(dataset, 'train')
    if not os.path.exists(data_path):
        raise FileNotFoundError(f"Data not found: {data_path}")

    seed = config.SEED if seed is None else seed
    set_seed(seed)
    df = pd.read_csv(data_path)
    asset = "ETF basket" if dataset == 'multi_asset' else config.TICKER

    env = make_env(dataset, df, window_size=EPISODE_LENGTH)
    agent = PPOAgent(obs_shape=env.observation_space.shape,
                     action_dim=env.action_space.n, cfg=ppo_config)

    write_run_config(run_dir, num_episodes, data_path, env, seed, dataset)

    logger = QuantRLLogger(agent_name="PPO", asset_symbol=asset,
                           total_episodes=num_episodes,
                           log_path=os.path.join(run_dir, 'training_history.csv'))
    logger.start_dashboard()

    memory = new_memory()
    policy_loss = value_loss = policy_entropy = 0.0

    try:
        for episode in range(1, num_episodes + 1):
            state, _ = env.reset(seed=seed if episode == 1 else None)
            agent.entropy_coef = entropy_coef_schedule(episode, num_episodes)

            portfolio_history = [env.portfolio_value]
            daily_returns = []
            done = False

            while not done:
                action, log_prob, value = agent.select_action(state)
                next_state, reward, terminated, truncated, info = env.step(action)
                done = terminated or truncated

                memory['states'].append(state)
                memory['actions'].append(action)
                memory['log_probs'].append(log_prob)
                memory['values'].append(value)
                memory['rewards'].append(reward)
                memory['dones'].append(done)
                # A window that ends on its time limit is bootstrapped from
                # the critic's value of the observation it ends on.
                memory['bootstrap_values'].append(
                    agent.estimate_value(next_state) if truncated and not terminated else 0.0
                )

                portfolio_history.append(env.portfolio_value)
                daily_returns.append(info.get('net_return', reward))
                state = next_state

            # One update per EPISODES_PER_UPDATE episodes. The GAE loop
            # handles joined episodes because each ends with done=True.
            if episode % EPISODES_PER_UPDATE == 0:
                policy_loss, value_loss, policy_entropy = agent.update(memory)
                memory = new_memory()

            logger.log_cycle(
                cycle=episode,
                portfolio_values=portfolio_history,
                daily_returns=daily_returns,
                policy_loss=policy_loss,
                value_loss=value_loss,
                policy_entropy=policy_entropy,
            )

            if episode % checkpoint_every == 0:
                os.makedirs(run_dir, exist_ok=True)
                torch.save(agent.policy.state_dict(),
                           os.path.join(run_dir, f'ppo_checkpoint_{episode}.pth'))

        # Train on any episodes collected since the last update, so the
        # final few episodes are not silently discarded. The final model is
        # saved whether or not such a partial batch existed.
        if memory['states']:
            agent.update(memory)
        os.makedirs(run_dir, exist_ok=True)
        torch.save(agent.policy.state_dict(),
                   os.path.join(run_dir, 'ppo_final.pth'))
    finally:
        logger.stop_dashboard()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="base", choices=["base", "extended", "multi_asset"])
    parser.add_argument("--data", default=None, help="Explicit training CSV (overrides --dataset).")
    parser.add_argument("--episodes", type=int, default=500)
    parser.add_argument("--run-dir", "--ckpt-dir", dest="run_dir", default="checkpoints")
    parser.add_argument("--seed", type=int, default=None,
                        help="Random seed (default: ProjectConfig.SEED).")
    args = parser.parse_args()
    run_ppo(num_episodes=args.episodes, data_path=args.data,
            run_dir=args.run_dir, seed=args.seed, dataset=args.dataset)
