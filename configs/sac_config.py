from dataclasses import dataclass


@dataclass(frozen=True)
class SACConfig:
    """Soft Actor-Critic settings (Haarnoja et al., 2018), standard values.

    SAC chooses continuous portfolio weights in the multi-asset
    environment (MultiAssetWeightsEnv). Episode count, episode length and
    reward scale match MuZero, so the runs are comparable in experience.
    """

    # Optimisation
    learning_rate: float = 3e-4
    batch_size: int = 256
    hidden_dim: int = 256

    # Discounting and target networks
    gamma: float = 0.99             # same as MuZero and PPO
    tau: float = 0.005              # soft target update coefficient

    # Entropy: the temperature alpha is tuned towards -action_dim
    initial_alpha: float = 0.2
    auto_tune_alpha: bool = True

    # Experience
    buffer_size: int = 200_000
    warmup_steps: int = 5_000       # uniformly random actions before learning starts
    updates_per_step: int = 1
    reward_scale: float = 100.0     # same as MuZero: daily log returns are ~0.01

    # Run length
    num_episodes: int = 500
    episode_length: int = 252
    checkpoint_every: int = 25
    seed: int = 42


sac_config = SACConfig()
