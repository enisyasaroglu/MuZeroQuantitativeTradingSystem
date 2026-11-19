"""
Run every pre-registered evaluation (docs/preregistration.md) for one
split, then aggregate the results.

For each dataset it evaluates the final checkpoint of every seed, writes
the outputs to logs/evaluation/final/<dataset>/<cost>/<split>/seed<k>/,
and calls scripts/aggregate_results.py. Baselines are deterministic, so
they are evaluated once (with seed 1).

    python3 scripts/run_final_evaluation.py --split val
    python3 scripts/run_final_evaluation.py --split test     # once, at the end
    python3 scripts/run_final_evaluation.py --split test --datasets multi_asset --agents sac
                                     # a later agent only, without re-running the others
"""

import argparse
import os
import subprocess
import sys

import evaluate

SEEDS = (1, 2, 3)
RUN_ROOT = os.path.join("runs", "final")
EVAL_ROOT = os.path.join("logs", "evaluation", "final")
# Cost profiles per split: the primary profile everywhere, the sensitivity
# profiles on the test split only.
PROFILES = {"val": ["baseline"], "test": ["baseline", "realistic", "high"]}


def run_dir(dataset, agent, seed):
    prefix = "" if dataset == "base" else f"{dataset}_"
    return os.path.join(RUN_ROOT, f"{prefix}{agent}_seed{seed}")


def checkpoints(dataset, seed):
    muzero = os.path.join(run_dir(dataset, "muzero", seed), "muzero_checkpoint_500.pth")
    ppo = os.path.join(run_dir(dataset, "ppo", seed), "ppo_final.pth")
    found = {"muzero": muzero if os.path.exists(muzero) else None,
             "ppo": ppo if os.path.exists(ppo) else None}
    if dataset == "multi_asset":
        # SAC (amendment 3) only exists for the ETF universe; evaluated
        # when its runs are present.
        sac = os.path.join(run_dir(dataset, "sac", seed), "sac_final.pth")
        if os.path.exists(sac):
            found["sac"] = sac
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--split", required=True, choices=["val", "test"])
    parser.add_argument("--datasets", nargs="+", default=["base", "extended", "multi_asset"])
    parser.add_argument("--profiles", nargs="+", default=None, help="Override the cost profiles.")
    parser.add_argument("--agents", nargs="+", choices=["muzero", "ppo", "sac"], default=None,
                        help="Evaluate only these agents (no baselines); their results join the same folders.")
    args = parser.parse_args()

    for dataset in args.datasets:
        for profile in args.profiles or PROFILES[args.split]:
            for seed in SEEDS:
                ckpts = checkpoints(dataset, seed)
                if args.agents:
                    ckpts = {k: v for k, v in ckpts.items() if k in args.agents}
                missing = [k for k, v in ckpts.items() if v is None]
                if missing:
                    print(f"WARNING: {dataset} seed {seed}: no final checkpoint for {missing}")
                argv = ["--dataset", dataset, "--split", args.split, "--cost-profile", profile,
                        "--out-dir", os.path.join(EVAL_ROOT, dataset, profile, args.split, f"seed{seed}"),
                        "--no-plots"]
                for agent, ckpt in ckpts.items():
                    if ckpt:
                        argv += [f"--{agent}-ckpt", ckpt]
                if seed != SEEDS[0] or args.agents:
                    argv.append("--no-baselines")
                print(f"\n##### {dataset} / {profile} / {args.split} / seed {seed}")
                evaluate.main(argv)
            subprocess.run([sys.executable, os.path.join("scripts", "aggregate_results.py"),
                            "--dataset", dataset, "--split", args.split, "--cost-profile", profile],
                           check=True)


if __name__ == "__main__":
    main()
