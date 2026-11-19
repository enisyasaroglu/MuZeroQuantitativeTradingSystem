"""
Soft Actor-Critic (Haarnoja et al., 2018) with automatic temperature tuning.

SAC maximises return plus the policy's entropy, so it keeps exploring
without hand-tuned noise. Per update:

  critic:  Q_i(s, a) -> r + gamma * (min_j Q'_j(s', a') - alpha * log pi(a'|s')),  a' ~ pi(s')
  actor:   minimise alpha * log pi(a|s) - min_j Q_j(s, a),  a ~ pi(s) (reparameterised)
  alpha:   move the policy's entropy towards -action_dim
  targets: Q' <- tau * Q + (1 - tau) * Q'

Episodes in this project only end on a time limit, never in a terminal
state, so every transition bootstraps from the next state.
"""

import copy

import numpy as np
import torch
import torch.nn.functional as F

from configs.sac_config import SACConfig
from src.networks.sac_networks import Actor, TwinQ


class SACAgent:
    def __init__(self, obs_shape, action_dim: int, config: SACConfig = SACConfig()):
        self.config = config
        self.action_dim = action_dim
        self.device = torch.device("cpu")
        self.actor = Actor(obs_shape, action_dim, config.hidden_dim)
        self.critic = TwinQ(obs_shape, action_dim, config.hidden_dim)
        self.critic_target = copy.deepcopy(self.critic).requires_grad_(False)
        self.actor_optimizer = torch.optim.Adam(self.actor.parameters(), lr=config.learning_rate)
        self.critic_optimizer = torch.optim.Adam(self.critic.parameters(), lr=config.learning_rate)
        self.log_alpha = torch.tensor(np.log(config.initial_alpha), dtype=torch.float32, requires_grad=True)
        self.alpha_optimizer = torch.optim.Adam([self.log_alpha], lr=config.learning_rate)
        self.target_entropy = -float(action_dim)

    @property
    def alpha(self) -> float:
        return self.log_alpha.exp().item()

    @torch.no_grad()
    def select_action(self, obs, deterministic: bool = False) -> np.ndarray:
        obs_t = torch.as_tensor(obs, dtype=torch.float32).unsqueeze(0)
        action = self.actor.deterministic(obs_t) if deterministic else self.actor.sample(obs_t)[0]
        return action.squeeze(0).numpy()

    def update(self, batch) -> dict:
        obs = torch.as_tensor(batch["obs"], dtype=torch.float32)
        action = torch.as_tensor(batch["action"], dtype=torch.float32)
        reward = torch.as_tensor(batch["reward"], dtype=torch.float32)
        next_obs = torch.as_tensor(batch["next_obs"], dtype=torch.float32)
        alpha = self.log_alpha.exp().detach()

        with torch.no_grad():
            next_action, next_log_prob = self.actor.sample(next_obs)
            q1_next, q2_next = self.critic_target(next_obs, next_action)
            target = reward + self.config.gamma * (torch.min(q1_next, q2_next) - alpha * next_log_prob)
        q1, q2 = self.critic(obs, action)
        critic_loss = F.mse_loss(q1, target) + F.mse_loss(q2, target)
        self.critic_optimizer.zero_grad()
        critic_loss.backward()
        self.critic_optimizer.step()

        new_action, log_prob = self.actor.sample(obs)
        q1_pi, q2_pi = self.critic(obs, new_action)
        actor_loss = (alpha * log_prob - torch.min(q1_pi, q2_pi)).mean()
        self.actor_optimizer.zero_grad()
        actor_loss.backward()
        self.actor_optimizer.step()

        if self.config.auto_tune_alpha:
            alpha_loss = -(self.log_alpha * (log_prob.detach() + self.target_entropy)).mean()
            self.alpha_optimizer.zero_grad()
            alpha_loss.backward()
            self.alpha_optimizer.step()

        with torch.no_grad():
            for param, target_param in zip(self.critic.parameters(), self.critic_target.parameters()):
                target_param.mul_(1.0 - self.config.tau).add_(self.config.tau * param)

        return {"critic": critic_loss.item(), "actor": actor_loss.item(),
                "entropy": -log_prob.mean().item(), "alpha": self.alpha}

    def state_dict(self) -> dict:
        """Everything needed to continue training exactly."""
        return {"actor": self.actor.state_dict(), "critic": self.critic.state_dict(),
                "critic_target": self.critic_target.state_dict(), "log_alpha": self.log_alpha.detach().clone(),
                "actor_optimizer": self.actor_optimizer.state_dict(),
                "critic_optimizer": self.critic_optimizer.state_dict(),
                "alpha_optimizer": self.alpha_optimizer.state_dict()}

    def load_state_dict(self, state: dict):
        self.actor.load_state_dict(state["actor"])
        self.critic.load_state_dict(state["critic"])
        self.critic_target.load_state_dict(state["critic_target"])
        with torch.no_grad():
            self.log_alpha.copy_(state["log_alpha"])
        self.actor_optimizer.load_state_dict(state["actor_optimizer"])
        self.critic_optimizer.load_state_dict(state["critic_optimizer"])
        self.alpha_optimizer.load_state_dict(state["alpha_optimizer"])


class WindowReplayBuffer:
    """Replay memory that stores (day, weights) instead of observation windows.

    An observation is fully determined by the day and the weights held
    (MultiAssetTradingEnv.observation_at), so each transition is a few
    dozen numbers, not a 60-day window: 200,000 transitions take ~20 MB.
    """

    def __init__(self, capacity: int, n_assets: int, action_dim: int):
        self.capacity = capacity
        self.step = np.zeros(capacity, dtype=np.int64)
        self.weights = np.zeros((capacity, n_assets), dtype=np.float32)
        self.action = np.zeros((capacity, action_dim), dtype=np.float32)
        self.reward = np.zeros(capacity, dtype=np.float32)
        self.next_weights = np.zeros((capacity, n_assets), dtype=np.float32)
        self.position = 0
        self.size = 0

    def add(self, step, weights, action, reward, next_weights):
        i = self.position
        self.step[i], self.weights[i], self.action[i] = step, weights, action
        self.reward[i], self.next_weights[i] = reward, next_weights
        self.position = (i + 1) % self.capacity
        self.size = min(self.size + 1, self.capacity)

    def sample(self, batch_size: int, observation_at) -> dict:
        idx = np.random.randint(0, self.size, size=batch_size)
        obs = np.stack([observation_at(s, w) for s, w in zip(self.step[idx], self.weights[idx])])
        next_obs = np.stack([observation_at(s + 1, w) for s, w in zip(self.step[idx], self.next_weights[idx])])
        return {"obs": obs, "action": self.action[idx], "reward": self.reward[idx], "next_obs": next_obs}

    def state_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("step", "weights", "action", "reward", "next_weights",
                                              "position", "size")}

    def load_state_dict(self, state: dict):
        for key, value in state.items():
            setattr(self, key, value)
