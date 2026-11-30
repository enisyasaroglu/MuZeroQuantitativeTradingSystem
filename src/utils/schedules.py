"""
Small scheduling utilities for training self-play.
"""


def temperature_schedule(episode: int, num_episodes: int) -> float:
    """
    Standard staged temperature annealing for MuZero/AlphaZero-style
    self-play action selection (see MuZeroAgent.select_action).

    High temperature early (full exploration -- actions are sampled
    roughly proportional to MCTS visit counts, not always the current
    argmax) prevents the self-reinforcing policy collapse that results
    from always playing the greedy action from the start of training:
    with a randomly-initialised network, whichever action happens to get
    a slightly higher visit count first would otherwise be played every
    single step, filling the replay buffer with degenerate, all-one-
    action trajectories that reinforce themselves with every training
    step. Annealing toward a lower temperature later in training lets the
    policy sharpen once it has had a chance to explore.

    Stage boundaries and specific temperature values are a standard,
    simple staged schedule (similar in spirit to the original AlphaZero
    paper's temperature drop after move 30) -- not tuned/optimised here,
    just enough to prevent early collapse.
    """
    if num_episodes <= 0:
        return 1.0
    frac = episode / num_episodes
    if frac < 0.5:
        return 1.0
    elif frac < 0.75:
        return 0.5
    else:
        return 0.25


def entropy_coef_schedule(episode: int, num_episodes: int, start: float = 0.05, end: float = 0.02) -> float:
    """
    Linear entropy-bonus annealing for PPO training.

    A fixed, low entropy bonus (0.01) let PPO's policy collapse onto a
    single action during development. Starting higher (0.05) keeps
    exploration strong early, when the policy is most likely to commit
    prematurely, and annealing to 0.02 lets it sharpen later. The end
    value was set above 0.01 because runs annealing to 0.01 still
    collapsed. Same idea as temperature_schedule, applied to PPO.

    Note: that tuning was done in September-October 2026 with an earlier
    data window, partly by evaluating on what was then the test split
    (2021-2022, now inside the validation window). See docs/findings.md.
    """
    if num_episodes <= 0:
        return start
    frac = min(episode / num_episodes, 1.0)
    return start + (end - start) * frac
