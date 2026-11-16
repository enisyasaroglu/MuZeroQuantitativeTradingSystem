"""
Secondary analyses on top of the aggregated results, for one split:

  ablation          Does the extended feature set (macro + regime) change
                    each agent's Sharpe compared with the base features?
  regimes           Every single-asset strategy's return and Sharpe within
                    each market regime (bear / sideways / bull).
  cost sensitivity  How returns and Sharpe change across cost profiles.

Writes docs/results/<split>_ablation.md, <split>_regimes.md and
<split>_cost_sensitivity.md. Run scripts/run_final_evaluation.py first.

    python3 scripts/analysis_extras.py --split test
"""

import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from aggregate_results import TRADING_DAYS, bootstrap_sharpe, fmt_ci, fmt_pct, sharpe_of, summarise  # noqa: E402

from configs.base_config import config  # noqa: E402
from src.pipeline.processor import DataProcessor  # noqa: E402
from src.regime.regime_detector import RegimeDetector  # noqa: E402

EVAL_ROOT = os.path.join("logs", "evaluation", "final")


def seed_averaged(summary, name):
    if name in summary["agents"]:
        return np.array(summary["agents"][name]["daily_returns"])
    return np.array(summary["baselines"][name]["daily_returns"])


def ablation(split, n_boot):
    base = summarise("base", "baseline", split, EVAL_ROOT, 20, n_boot)
    ext = summarise("extended", "baseline", split, EVAL_ROOT, 20, n_boot)
    if base["dates"] != ext["dates"]:
        raise ValueError("base and extended cover different days")
    zeros = np.zeros(len(base["dates"]))
    lines = [f"# Feature ablation · {split} split", "",
             "Same agent, same seeds and settings, base features versus extended features "
             "(base + 5 FRED macro features + 3 regime probabilities). Paired block bootstrap on "
             "the seed-averaged daily returns; an interval containing zero means no detectable effect.", "",
             "| Agent | Sharpe, base | Sharpe, extended | Extended minus base, 95% CI | Total return base → extended |",
             "|---|---|---|---|---|"]
    for name in ("MuZero", "PPO"):
        if name not in base["agents"] or name not in ext["agents"]:
            continue
        rb, re_ = seed_averaged(base, name), seed_averaged(ext, name)
        _, diff_ci = bootstrap_sharpe(re_, rb, zeros, 20, n_boot)
        lines.append(f"| {name} | {sharpe_of(rb):.2f} | {sharpe_of(re_):.2f} | {fmt_ci(diff_ci)} "
                     f"| {fmt_pct(np.prod(1 + rb) - 1)} → {fmt_pct(np.prod(1 + re_) - 1)} |")
    return "\n".join(lines) + "\n"


def regime_labels(dates):
    """Most likely forward-filtered regime known at the close BEFORE each date."""
    processor = DataProcessor()
    path = os.path.join("data", "raw", f"raw_data_{config.TICKER}_{config.START_DATE}_{config.END_DATE}.csv")
    raw = processor.add_log_returns(processor.clean_data(pd.read_csv(path)))
    returns = pd.Series(raw["log_return"].to_numpy(), index=pd.to_datetime(raw["date"]))
    train = pd.read_csv(os.path.join("data", "processed", "train_data.csv"))
    detector = RegimeDetector().fit(train["log_return"].reset_index(drop=True))
    probs = detector.filtered_probabilities(returns.reset_index(drop=True))
    probs.index = returns.index[probs.index]
    known_before = probs.shift(1).dropna()  # label known when the position was chosen
    labels = known_before.idxmax(axis=1).str.replace("p_", "", regex=False)
    return labels.reindex(pd.to_datetime(dates)).to_numpy()


def regimes(split, n_boot):
    summary = summarise("base", "baseline", split, EVAL_ROOT, 20, n_boot)
    labels = regime_labels(summary["dates"])
    names = list(summary["agents"]) + list(summary["baselines"])
    lines = [f"# Results by market regime · base dataset · {split} split", "",
             "Each day is labelled with the most likely regime from a 3-state HMM fitted on training "
             "returns only, using information up to the previous close (forward filter). Descriptive only: "
             "regimes are short, so these figures are noisy. Agents use seed-averaged returns.", ""]
    counts = pd.Series(labels).value_counts()
    lines.append("Days per regime: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    header = " | ".join(f"{r}: ann. return / Sharpe" for r in ("bear", "sideways", "bull"))
    lines += ["", f"| Strategy | {header} |",
              "|---|---|---|---|"]
    for name in names:
        r = seed_averaged(summary, name)
        cells = []
        for regime in ("bear", "sideways", "bull"):
            mask = labels == regime
            if mask.sum() < 5:
                cells.append("n/a")
                continue
            cells.append(f"{np.mean(r[mask]) * TRADING_DAYS:+.1%} / {sharpe_of(r[mask]):.2f}")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def cost_sensitivity(split, n_boot):
    lines = [f"# Cost sensitivity · {split} split", "",
             "baseline: 0.1% per unit traded. realistic: + 2 bp slippage, 0.5%/yr short borrow, cash earns "
             "the lagged 3-month T-bill rate. high: 0.2% fee, 5 bp slippage, 2%/yr borrow, cash interest. "
             "Sharpe is in excess of the T-bill rate whenever cash earns it. Agents: seed means.", ""]
    for dataset in ("base", "extended", "multi_asset"):
        rows = {}
        for profile in ("baseline", "realistic", "high"):
            try:
                summary = summarise(dataset, profile, split, EVAL_ROOT, 20, 200)
            except FileNotFoundError:
                continue
            for name, block in summary["agents"].items():
                rows.setdefault(name, {})[profile] = (block["mean"]["total_return"], block["mean"]["sharpe"])
            for name, m in summary["baselines"].items():
                if m["pre_registered"]:
                    rows.setdefault(name, {})[profile] = (m["total_return"], m["sharpe"])
        if not rows:
            continue
        lines += [f"## {dataset}", "", "| Strategy | baseline | realistic | high |", "|---|---|---|---|"]
        for name, by_profile in rows.items():
            cells = [f"{fmt_pct(by_profile[p][0])} / {by_profile[p][1]:.2f}" if p in by_profile else "n/a"
                     for p in ("baseline", "realistic", "high")]
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
        lines.append("")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--split", required=True, choices=["val", "test"])
    parser.add_argument("--out-dir", default=os.path.join("docs", "results"))
    parser.add_argument("--n-boot", type=int, default=5000)
    args = parser.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)
    outputs = {"ablation": ablation(args.split, args.n_boot), "regimes": regimes(args.split, args.n_boot)}
    if args.split == "test":
        outputs["cost_sensitivity"] = cost_sensitivity(args.split, args.n_boot)
    for name, text in outputs.items():
        with open(os.path.join(args.out_dir, f"{args.split}_{name}.md"), "w", encoding="utf-8") as handle:
            handle.write(text)
        print(text)


if __name__ == "__main__":
    main()
