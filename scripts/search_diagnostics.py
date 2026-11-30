"""
What does the tree search do in a trained MuZero agent?

Runs the search (no exploration noise) on the first N states of a split
and compares it with the network's own prior. For each decision it
records how deep the tree grew, how concentrated the visits were, and
whether the search's top action differs from the prior's top action.

    python3 scripts/search_diagnostics.py \
        --ckpt runs/final/muzero_seed1/muzero_checkpoint_500.pth --states 120
"""

import argparse
import json
import os

import numpy as np
import pandas as pd
import torch

from evaluate import load_muzero_config
from src.agents.muzero.mcts import MinMaxStats, run_mcts
from src.agents.muzero.muzero_agent import MuZeroAgent
from src.env.trading_env import StockTradingEnv
from src.utils.run_utils import set_seed


def entropy(p):
    p = np.asarray(p, dtype=np.float64)
    p = p[p > 0]
    return float(-(p * np.log(p)).sum())


def tree_depths(root):
    """Depths of every expanded node below the root (root = depth 0)."""
    depths, stack = [], [(root, 0)]
    while stack:
        node, depth = stack.pop()
        for child in node.children.values():
            if child.is_expanded:
                depths.append(depth + 1)
                stack.append((child, depth + 1))
    return depths


def diagnose(agent, cfg, observation):
    with torch.no_grad():
        obs = torch.FloatTensor(observation).unsqueeze(0).to(agent.device)
        root_state = agent.network.representation(obs)
        logits, _ = agent.network.prediction(root_state)
        prior = torch.softmax(logits, dim=1).squeeze(0).cpu().numpy()
        root = run_mcts(cfg, root_state, agent.network, MinMaxStats(), add_exploration_noise=False)
    visits = np.array([root.children[a].visit_count for a in range(cfg.action_space_dim)], dtype=float)
    share = visits / visits.sum()
    depths = tree_depths(root)
    return {
        "max_depth": max(depths) if depths else 0,
        "mean_depth": float(np.mean(depths)) if depths else 0.0,
        "top_visit_share": float(share.max()),
        "top_prior_share": float(prior.max()),
        "visit_entropy": entropy(share),
        "prior_entropy": entropy(prior),
        "search_changed_decision": bool(np.argmax(visits) != np.argmax(prior)),
        "visits": visits.astype(int).tolist(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--ckpt", required=True)
    parser.add_argument("--split", default="val", choices=["val", "test"])
    parser.add_argument("--states", type=int, default=120)
    parser.add_argument("--out", default=None, help="Optional JSON file for the summary.")
    args = parser.parse_args()

    set_seed(0)
    df = pd.read_csv(os.path.join("data", "processed", f"{args.split}_data.csv"))
    cfg = load_muzero_config(args.ckpt)
    env = StockTradingEnv(df, use_dsr=False)
    agent = MuZeroAgent(cfg, env.observation_space.shape)
    agent.network.load_state_dict(torch.load(args.ckpt, map_location="cpu", weights_only=True))
    agent.network.eval()

    # Follow the agent's own deterministic path so positions are realistic.
    obs, _ = env.reset()
    rows = []
    for _ in range(min(args.states, len(df) - env.lookback)):
        rows.append(diagnose(agent, cfg, obs))
        action, _, _ = agent.select_action(obs, temperature=0.0, add_exploration_noise=False)
        obs, _, _, truncated, _ = env.step(action)
        if truncated:
            break

    table = pd.DataFrame(rows)
    summary = {
        "checkpoint": args.ckpt,
        "split": args.split,
        "states": len(table),
        "simulations": cfg.num_simulations,
        "unroll_steps_trained": cfg.unroll_steps,
        "median_max_depth": float(table["max_depth"].median()),
        "mean_node_depth": float(table["mean_depth"].mean()),
        "mean_top_visit_share": float(table["top_visit_share"].mean()),
        "mean_top_prior_share": float(table["top_prior_share"].mean()),
        "mean_visit_entropy": float(table["visit_entropy"].mean()),
        "mean_prior_entropy": float(table["prior_entropy"].mean()),
        "decisions_changed_by_search": int(table["search_changed_decision"].sum()),
    }
    print(json.dumps(summary, indent=4))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(summary, handle, indent=4)


if __name__ == "__main__":
    main()
