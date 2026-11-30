"""
Combine per-seed evaluation outputs into one results table with bootstrap
confidence intervals.

Reads the layout written by scripts/run_final_evaluation.py:

    <eval-root>/<dataset>/<cost profile>/<split>/seed<k>/<split>_<name>_equity.csv

For each learning agent it reports every seed, the mean and range across
seeds, and a 95% circular block bootstrap interval for the Sharpe ratio
of the seed-averaged daily returns and for its paired difference against
the benchmark (buy-and-hold for one asset, equal weight for the ETF
basket). Baselines get the same intervals. Writes
docs/results/<dataset>_<cost>_<split>.{md,json,png}.

    python3 scripts/aggregate_results.py --dataset base --split test
"""

import argparse
import glob
import json
import os
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from configs.base_config import config
from src.env.costs import COST_PROFILES
from src.utils.metrics import max_drawdown, sharpe_ratio, total_return

AGENTS = ("MuZero", "PPO", "SAC")
TRADING_DAYS = 252
BENCHMARK = {"base": "Buy-and-Hold", "extended": "Buy-and-Hold", "multi_asset": "Equal weight"}
PRIMARY_BASELINES = {
    "base": ["Buy-and-Hold", "Cash", "SMA(50)"],
    "extended": ["Buy-and-Hold", "Cash", "SMA(50)"],
    "multi_asset": ["Equal weight", "Cash", "All SPY", "Risk parity", "Mean-variance", "HRP", "Min CVaR", "PSO"],
}


# Loading
def load_equity(path):
    frame = pd.read_csv(path)
    values = np.concatenate([[config.INITIAL_CAPITAL], frame["portfolio_value"].to_numpy()])
    return frame, values


def daily_returns(values):
    return values[1:] / values[:-1] - 1.0


def load_runs(folder, split):
    """{display name: (frame, values)} for every run record in a folder."""
    runs = {}
    for record_path in sorted(glob.glob(os.path.join(folder, f"{split}_*_run.json"))):
        with open(record_path, encoding="utf-8") as handle:
            name = json.load(handle)["agent"]
        runs[name] = load_equity(record_path.replace("_run.json", "_equity.csv"))
    return runs


def risk_free_series(dates, cost_profile):
    """Daily risk-free rate matching the cost profile (zeros if cash earns nothing)."""
    if not COST_PROFILES[cost_profile].earn_cash_interest:
        return np.zeros(len(dates))
    from src.pipeline.macro import build_macro_inputs
    _, rf = build_macro_inputs(pd.DatetimeIndex(pd.to_datetime(dates)), config.START_DATE, config.END_DATE)
    return rf.to_numpy()


# Statistics
def run_metrics(frame, values, rf):
    weight_cols = [c for c in frame.columns if c.startswith("weight_")]
    if weight_cols:
        # Continuous weights (SAC): average share of each asset, and the
        # days on which more than 1% of the portfolio was traded.
        shares = frame[weight_cols].mean().rename(lambda c: c[len("weight_"):])
        changes = int((frame[weight_cols].diff().abs().sum(axis=1) > 0.01).sum())
    else:
        shares = frame["position_label"].value_counts(normalize=True)
        changes = int((frame["position_action"].diff().fillna(0) != 0).sum())
    return {
        "total_return": total_return(values),
        "sharpe": sharpe_ratio(values, risk_free_rate=rf),
        "max_drawdown": max_drawdown(values),
        "position_changes": changes,
        "actions": {k: float(v) for k, v in shares.items()},
    }


def sharpe_of(excess):
    sd = np.std(excess, ddof=1)
    return 0.0 if sd < 1e-12 else float(np.mean(excess) / sd * np.sqrt(TRADING_DAYS))


def block_indices(n, block, rng):
    starts = rng.integers(0, n, size=int(np.ceil(n / block)))
    return ((starts[:, None] + np.arange(block)[None, :]) % n).ravel()[:n]


def bootstrap_sharpe(returns, benchmark, rf_daily, block=20, n_boot=5000, seed=0):
    """95% intervals for Sharpe(returns) and Sharpe(returns) - Sharpe(benchmark).

    Circular block bootstrap: resamples blocks of consecutive days, keeping
    short-range dependence, with the same days for both series (paired).
    """
    rng = np.random.default_rng(seed)
    a, b = returns - rf_daily, benchmark - rf_daily
    sharpes, diffs = np.empty(n_boot), np.empty(n_boot)
    for i in range(n_boot):
        idx = block_indices(len(a), block, rng)
        sharpes[i] = sharpe_of(a[idx])
        diffs[i] = sharpes[i] - sharpe_of(b[idx])
    pct = lambda x: [float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5))]
    return pct(sharpes), pct(diffs)


# Formatting
def fmt_pct(x):
    return f"{x * 100:+.2f}%"


def fmt_ci(ci):
    return f"{ci[0]:+.2f} to {ci[1]:+.2f}" if ci else "n/a"


def fmt_actions(actions, top=3):
    items = sorted(actions.items(), key=lambda kv: -kv[1])[:top]
    return ", ".join(f"{k} {v:.0%}" for k, v in items if v > 0)


def summarise(dataset, cost, split, eval_root, block, n_boot):
    folder = os.path.join(eval_root, dataset, cost, split)
    seed_dirs = sorted(glob.glob(os.path.join(folder, "seed*")),
                       key=lambda d: int(re.search(r"seed(\d+)$", d).group(1)))
    if not seed_dirs:
        raise FileNotFoundError(f"No seed folders under {folder}")
    seeds = [int(re.search(r"seed(\d+)$", d).group(1)) for d in seed_dirs]

    first = load_runs(seed_dirs[0], split)
    found = {k: v for k, v in first.items() if k not in AGENTS}
    primary = PRIMARY_BASELINES[dataset]
    order = [n for n in primary if n in found] + sorted(n for n in found if n not in primary)
    baselines = {n: found[n] for n in order}
    benchmark_name = BENCHMARK[dataset]
    bench_frame, bench_values = baselines[benchmark_name]
    dates = list(bench_frame["date"])
    rf = risk_free_series(dates, cost)
    rf_daily = rf / TRADING_DAYS
    bench_returns = daily_returns(bench_values)

    summary = {"dataset": dataset, "cost_profile": cost, "split": split, "seeds": seeds,
               "benchmark": benchmark_name, "traded_start": dates[0], "traded_end": dates[-1],
               "traded_days": len(dates), "bootstrap": {"block_days": block, "resamples": n_boot},
               "agents": {}, "baselines": {}}

    for name in AGENTS:
        per_seed, returns = {}, []
        for seed, folder_k in zip(seeds, seed_dirs):
            runs = load_runs(folder_k, split)
            if name not in runs:
                continue
            frame, values = runs[name]
            if list(frame["date"]) != dates:
                raise ValueError(f"{name} seed {seed} covers different days from the baselines")
            per_seed[seed] = run_metrics(frame, values, rf)
            returns.append(daily_returns(values))
        if not returns:
            continue
        avg = np.mean(returns, axis=0)
        sharpe_ci, diff_ci = bootstrap_sharpe(avg, bench_returns, rf_daily, block, n_boot)
        numeric = pd.DataFrame({s: {k: v for k, v in m.items() if k != "actions"} for s, m in per_seed.items()}).T
        actions = pd.DataFrame({s: m["actions"] for s, m in per_seed.items()}).T.fillna(0).mean().to_dict()
        summary["agents"][name] = {
            "per_seed": per_seed,
            "mean": numeric.mean().to_dict(), "min": numeric.min().to_dict(), "max": numeric.max().to_dict(),
            "mean_actions": actions,
            "seed_averaged": {"sharpe": sharpe_of(avg - rf_daily), "sharpe_ci95": sharpe_ci,
                              "sharpe_minus_benchmark_ci95": diff_ci},
            "daily_returns": avg.tolist(),
        }

    for name, (frame, values) in baselines.items():
        metrics = run_metrics(frame, values, rf)
        r = daily_returns(values)
        if np.std(r - rf_daily) > 1e-12:
            sharpe_ci, diff_ci = bootstrap_sharpe(r, bench_returns, rf_daily, block, n_boot)
            metrics["sharpe_ci95"] = sharpe_ci
            if name != benchmark_name:
                metrics["sharpe_minus_benchmark_ci95"] = diff_ci
        metrics["pre_registered"] = name in PRIMARY_BASELINES[dataset]
        metrics["daily_returns"] = r.tolist()
        summary["baselines"][name] = metrics
    summary["dates"] = dates
    return summary


def write_outputs(summary, out_dir):
    stem = f"{summary['dataset']}_{summary['cost_profile']}_{summary['split']}"
    os.makedirs(out_dir, exist_ok=True)
    slim = json.loads(json.dumps(summary))
    for block in list(slim["agents"].values()) + list(slim["baselines"].values()):
        block.pop("daily_returns", None)
    slim.pop("dates", None)
    with open(os.path.join(out_dir, f"{stem}.json"), "w", encoding="utf-8") as handle:
        json.dump(slim, handle, indent=4)

    bench = summary["benchmark"]
    earns_interest = COST_PROFILES[summary["cost_profile"]].earn_cash_interest
    lines = [
        f"# {summary['dataset']} · {summary['split']} split · {summary['cost_profile']} costs",
        "",
        f"{summary['traded_days']} trading days, {summary['traded_start']} to {summary['traded_end']}. "
        f"Agents: seeds {summary['seeds']}, final checkpoints. Sharpe is annualised"
        + (", in excess of the 3-month T-bill rate" if earns_interest else "")
        + f". Intervals: 95% circular block bootstrap ({summary['bootstrap']['block_days']}-day blocks, "
        f"{summary['bootstrap']['resamples']} resamples); agent intervals use the seed-averaged daily returns. "
        f"\"vs {bench}\" is the paired Sharpe difference; an interval containing zero means no detectable difference.",
        "",
        "| Strategy | Total return (mean; seed range) | Sharpe (mean; seed range) | Sharpe 95% CI "
        f"| Sharpe vs {bench}, 95% CI | Max drawdown | Most used actions |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, block in summary["agents"].items():
        m, lo, hi, sa = block["mean"], block["min"], block["max"], block["seed_averaged"]
        lines.append(
            f"| **{name}** | {fmt_pct(m['total_return'])} "
            f"({fmt_pct(lo['total_return'])} to {fmt_pct(hi['total_return'])}) "
            f"| {m['sharpe']:.2f} ({lo['sharpe']:.2f} to {hi['sharpe']:.2f}) | {fmt_ci(sa['sharpe_ci95'])} "
            f"| {fmt_ci(sa['sharpe_minus_benchmark_ci95'])} | {fmt_pct(m['max_drawdown'])} "
            f"| {fmt_actions(block['mean_actions'])} |")
    for name, m in summary["baselines"].items():
        label = name if m["pre_registered"] else f"{name} (extra)"
        lines.append(
            f"| {label} | {fmt_pct(m['total_return'])} | {m['sharpe']:.2f} | {fmt_ci(m.get('sharpe_ci95'))} "
            f"| {fmt_ci(m.get('sharpe_minus_benchmark_ci95'))} | {fmt_pct(m['max_drawdown'])} "
            f"| {fmt_actions(m['actions'])} |")
    lines += ["", "Rows marked (extra) are reference strategies added after pre-registration "
              "(docs/preregistration.md).",
              "", "## Per seed", "",
              "| Agent | Seed | Total return | Sharpe | Max drawdown | Position changes | Most used actions |",
              "|---|---|---|---|---|---|---|"]
    for name, block in summary["agents"].items():
        for seed, m in block["per_seed"].items():
            lines.append(f"| {name} | {seed} | {fmt_pct(m['total_return'])} | {m['sharpe']:.2f} "
                         f"| {fmt_pct(m['max_drawdown'])} | {m['position_changes']} | {fmt_actions(m['actions'])} |")
    with open(os.path.join(out_dir, f"{stem}.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")

    dates = pd.to_datetime(summary["dates"])
    plt.figure(figsize=(11, 5))
    for name, color in zip(summary["agents"], ("tab:blue", "tab:orange", "tab:green")):
        curve = config.INITIAL_CAPITAL * np.cumprod(1 + np.array(summary["agents"][name]["daily_returns"]))
        plt.plot(dates, curve, color=color, linewidth=1.6, label=f"{name} (seed average)")
    styles = ["k-", "k:", "g--", "m-.", "c--", "y-", "r:", "b:"]
    for (name, m), style in zip(summary["baselines"].items(), styles):
        if not m["pre_registered"]:
            continue
        curve = config.INITIAL_CAPITAL * np.cumprod(1 + np.array(m["daily_returns"]))
        plt.plot(dates, curve, style, linewidth=1.0, label=name)
    plt.title(f"{summary['dataset']} · {summary['split']} · {summary['cost_profile']} costs")
    plt.ylabel("Portfolio value")
    plt.grid(True, linestyle="--", alpha=0.4)
    plt.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig(os.path.join(out_dir, f"{stem}.png"), dpi=120)
    plt.close()
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dataset", default="base", choices=["base", "extended", "multi_asset"])
    parser.add_argument("--split", default="val", choices=["val", "test"])
    parser.add_argument("--cost-profile", default="baseline", choices=sorted(COST_PROFILES))
    parser.add_argument("--eval-root", default=os.path.join("logs", "evaluation", "final"))
    parser.add_argument("--out-dir", default=os.path.join("docs", "results"))
    parser.add_argument("--block", type=int, default=20)
    parser.add_argument("--n-boot", type=int, default=5000)
    args = parser.parse_args()
    summary = summarise(args.dataset, args.cost_profile, args.split, args.eval_root, args.block, args.n_boot)
    print(write_outputs(summary, args.out_dir))


if __name__ == "__main__":
    main()
