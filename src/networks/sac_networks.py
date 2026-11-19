"""
Networks for Soft Actor-Critic.

The observation is a (lookback, features) window. Each network flattens
it and passes it through its own two-layer encoder; actor and critics do
not share weights, as in the original SAC.

Actor: a Gaussian over pre-squash actions, squashed by tanh into [-1, 1].
Critic: two independent Q-networks (clipped double-Q).
"""

import torch
from torch import nn
from torch.distributions import Normal

LOG_STD_MIN, LOG_STD_MAX = -20.0, 2.0


def _encoder(obs_dim: int, hidden: int) -> nn.Sequential:
    return nn.Sequential(nn.Flatten(), nn.Linear(obs_dim, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU())


class Actor(nn.Module):
    def __init__(self, obs_shape, action_dim: int, hidden: int = 256):
        super().__init__()
        self.encoder = _encoder(obs_shape[0] * obs_shape[1], hidden)
        self.mean = nn.Linear(hidden, action_dim)
        self.log_std = nn.Linear(hidden, action_dim)

    def forward(self, obs):
        h = self.encoder(obs)
        return self.mean(h), self.log_std(h).clamp(LOG_STD_MIN, LOG_STD_MAX)

    def sample(self, obs):
        """Reparameterised action in [-1, 1] and its log-probability."""
        mean, log_std = self(obs)
        dist = Normal(mean, log_std.exp())
        raw = dist.rsample()
        action = torch.tanh(raw)
        # Change of variables for the tanh squash.
        log_prob = (dist.log_prob(raw) - torch.log(1.0 - action.pow(2) + 1e-6)).sum(dim=-1)
        return action, log_prob

    def deterministic(self, obs):
        mean, _ = self(obs)
        return torch.tanh(mean)


class QNetwork(nn.Module):
    def __init__(self, obs_shape, action_dim: int, hidden: int = 256):
        super().__init__()
        self.encoder = _encoder(obs_shape[0] * obs_shape[1], hidden)
        self.head = nn.Sequential(nn.Linear(hidden + action_dim, hidden), nn.ReLU(), nn.Linear(hidden, 1))

    def forward(self, obs, action):
        return self.head(torch.cat([self.encoder(obs), action], dim=-1)).squeeze(-1)


class TwinQ(nn.Module):
    def __init__(self, obs_shape, action_dim: int, hidden: int = 256):
        super().__init__()
        self.q1 = QNetwork(obs_shape, action_dim, hidden)
        self.q2 = QNetwork(obs_shape, action_dim, hidden)

    def forward(self, obs, action):
        return self.q1(obs, action), self.q2(obs, action)
