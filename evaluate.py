"""
Evaluate trading agents and baselines on a held-out split.

Every strategy is played through the same environment (same timing, same
costs), one full chronological pass, with deterministic actions.

Examples
--------
    # Single asset (SPY), baselines only
    python3 evaluate.py --split val

    # Trained agents plus baselines
    python3 evaluate.py --split val \
        --muzero-ckpt runs/final/muzero_seed1/muzero_checkpoint_500.pth \
        --ppo-ckpt runs/final/ppo_seed1/ppo_final.pth

    # Multi-asset ETF portfolio, under realistic costs
    python3 evaluate.py --dataset multi_asset --split val --cost-profile realistic

    # SAC (continuous weights, multi_asset only)
    python3 evaluate.py --dataset multi_asset --split val \
        --sac-ckpt runs/final/multi_asset_sac_seed1/sac_final.pth

Rules
-----
* Checkpoints are never guessed: pass --muzero-ckpt / --ppo-ckpt / --sac-ckpt.
* MuZero is evaluated with the config saved next to its checkpoint.
* Deterministic play: MuZero temperature 0 and no noise, PPO argmax,
  SAC the mean action (no sampling).
* Every run is appended to logs/evaluation/evaluation_log.csv (or
  --log-path), so any use of the test split is on record.
"""

import argparse
import json
import os
from dataclasses import asdict, dataclass, fields
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch

from configs.base_config import config
from configs.muzero_config import MuZeroConfig
from configs.sac_config import SACConfig
from src.agents.muzero.muzero_agent import MuZeroAgent
from src.agents.ppo.ppo_agent import PPOAgent
from src.agents.sac.sac_agent import SACAgent
from gymnasium import spaces

from src.env.costs import COST_PROFILES
from src.env.factory import is_multi_asset, make_env
from src.pipeline.datasets import split_path
from src.pipeline.processor import DataProcessor
from src.risk.risk_manager import RiskManager
from src.strategies import MeanReversionStrategy, MomentumStrategy, TrendFollowingStrategy
from src.utils.dashboard_logger import QuantRLLogger
from src.utils.metrics import compute_all_metrics
from src.utils.run_utils import file_sha256, set_seed

SINGLE_ACTION_NAMES = {0: "Short", 1: "Neutral", 2: "Long"}
DEFAULT_OUT_DIR = os.path.join("logs", "evaluation")
SMA_WINDOW = 50

# Rule-based strategies for the single-asset dataset, default parameters.
SIGNAL_STRATEGIES = {
    "momentum": MomentumStrategy,
    "mean_reversion": MeanReversionStrategy,
    "trend": TrendFollowingStrategy,
}
BASELINES = ["buy_and_hold", "cash", "sma", "momentum", "mean_reversion", "trend"]


def multi_asset_optimizers():
    """Portfolio optimisers used as multi-asset baselines (src/portfolio)."""
    from src.portfolio.methods.cvar import CVaROptimizer
    from src.portfolio.methods.hierarchical_risk_parity import HierarchicalRiskParityOptimizer
    from src.portfolio.methods.mean_variance import MeanVarianceOptimizer
    from src.portfolio.methods.pso_optimizer import PSOOptimizerAdapter
    from src.portfolio.methods.risk_parity import RiskParityOptimizer

    return {
        "risk_parity": ("Risk parity", RiskParityOptimizer),
        "mean_variance": ("Mean-variance", MeanVarianceOptimizer),
        "hrp": ("HRP", HierarchicalRiskParityOptimizer),
        "min_cvar": ("Min CVaR", CVaROptimizer),
        "pso": ("PSO", lambda: PSOOptimizerAdapter(random_state=config.SEED)),
    }


MULTI_BASELINES = ["equal_weight", "cash", "all_spy", "risk_parity", "mean_variance", "hrp", "min_cvar", "pso"]


# Data
def load_split(dataset: str, split: str):
    path = split_path(dataset, split)
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"{path} not found. Run `python3 -m src.pipeline.processor --dataset {dataset}` first."
        )
    return pd.read_csv(path), path


def risk_free_for(df):
    """Lagged 3-month T-bill rate for each date of df (fraction per year)."""
    from src.pipeline.macro import build_macro_inputs

    dates = pd.DatetimeIndex(sorted(pd.to_datetime(df["date"]).unique()))
    _, rf = build_macro_inputs(dates, config.START_DATE, config.END_DATE)
    if rf.isna().any():
        raise ValueError("Risk-free rate missing for some dates.")
    return rf.to_numpy()


# Playing a split
@dataclass
class EpisodeResult:
    portfolio_history: list
    positions: list
    step_indices: list
    risk_overrides: int


def is_continuous(env) -> bool:
    return isinstance(env.action_space, spaces.Box)


def play_split(env, action_fn, risk_manager=None) -> EpisodeResult:
    """One full chronological pass. action_fn(obs) -> an action index, or for
    a continuous environment an action vector; then `positions` holds the
    weights it produced (assets, then cash)."""
    obs, _ = env.reset()
    if risk_manager is not None:
        risk_manager.reset(initial_value=env.portfolio_value)

    positions, step_indices = [], []
    done = False
    while not done:
        step_indices.append(env.current_step)
        if is_continuous(env):
            action = np.asarray(action_fn(obs), dtype=np.float32)
            weights = env.weights_from_action(action)
            positions.append(np.append(weights, 1.0 - weights.sum()))
        else:
            action = int(action_fn(obs))
            if risk_manager is not None:
                action = int(risk_manager.filter_action(action, env.portfolio_value))
            positions.append(action)
        obs, _, terminated, truncated, _ = env.step(action)
        done = terminated or truncated

    overrides = risk_manager.triggered_count if risk_manager is not None else 0
    return EpisodeResult(list(env.portfolio_history), positions, step_indices, overrides)


# Learning agents
def check_input_width(state_dict, key, env, label):
    """Fail early, readably, if the checkpoint was trained on other features."""
    expected = state_dict[key].shape[1]
    actual = env.observation_space.shape[1]
    if expected != actual:
        raise ValueError(
            f"{label} checkpoint expects {expected} input columns but the data gives {actual}. "
            f"Features now: {env.feature_cols}. Use the matching --dataset or checkpoint."
        )


def load_muzero_config(ckpt: str) -> MuZeroConfig:
    """The config saved next to the checkpoint (search settings, actions...)."""
    cfg_path = ckpt.replace(".pth", "_config.json")
    if not os.path.exists(cfg_path):
        print(f"  WARNING: no saved config next to {ckpt}; using current defaults.")
        return MuZeroConfig()
    with open(cfg_path, "r", encoding="utf-8") as handle:
        saved = json.load(handle)
    known = {fld.name for fld in fields(MuZeroConfig)}
    kwargs = {k: v for k, v in saved.items() if k in known}
    missing = sorted(known - set(kwargs))
    if missing:
        print(f"  WARNING: saved config lacks {missing}; defaults used for these.")
    return MuZeroConfig(**kwargs)


def build_muzero(env, ckpt):
    state_dict = torch.load(ckpt, map_location="cpu", weights_only=True)
    check_input_width(state_dict, "representation.encoder.rnn.weight_ih_l0", env, "MuZero")
    cfg = load_muzero_config(ckpt)
    if cfg.action_space_dim != env.action_space.n:
        raise ValueError(f"Checkpoint has {cfg.action_space_dim} actions; environment has {env.action_space.n}.")
    agent = MuZeroAgent(cfg, env.observation_space.shape)
    agent.network.load_state_dict(state_dict)
    agent.network.eval()
    print(f"  Loaded {ckpt} ({cfg.num_simulations} simulations per decision)")

    def action_fn(obs):
        action, _, _ = agent.select_action(obs, temperature=0.0, add_exploration_noise=False)
        return action

    meta = {"checkpoint": ckpt, "checkpoint_sha256": file_sha256(ckpt), "config": asdict(cfg)}
    return "MuZero", action_fn, meta


def build_ppo(env, ckpt):
    state_dict = torch.load(ckpt, map_location="cpu", weights_only=True)
    check_input_width(state_dict, "encoder.rnn.weight_ih_l0", env, "PPO")
    agent = PPOAgent(obs_shape=env.observation_space.shape, action_dim=env.action_space.n)
    agent.policy.load_state_dict(state_dict)
    agent.policy.eval()
    print(f"  Loaded {ckpt}")

    def action_fn(obs):
        action, _, _ = agent.select_action(obs, deterministic=True)
        return action

    return "PPO", action_fn, {"checkpoint": ckpt, "checkpoint_sha256": file_sha256(ckpt)}


def build_sac(env, ckpt):
    state_dict = torch.load(ckpt, map_location="cpu", weights_only=True)
    expected = state_dict["encoder.1.weight"].shape[1]
    actual = int(np.prod(env.observation_space.shape))
    if expected != actual:
        raise ValueError(f"SAC checkpoint expects {expected} inputs but the data gives {actual}.")
    # The network width is read from the checkpoint, not assumed.
    hidden = state_dict["encoder.1.weight"].shape[0]
    agent = SACAgent(env.observation_space.shape, env.action_space.shape[0], SACConfig(hidden_dim=hidden))
    agent.actor.load_state_dict(state_dict)
    agent.actor.eval()
    print(f"  Loaded {ckpt}")

    def action_fn(obs):
        return agent.select_action(obs, deterministic=True)

    return "SAC", action_fn, {"checkpoint": ckpt, "checkpoint_sha256": file_sha256(ckpt)}


# Single-asset baselines
def build_sma(env, df, window):
    """Long when yesterday's close was above its moving average, else cash.

    At row t the agent has seen closes up to row t-1 and earns the return
    of row t, so the signal for row t is (price > SMA) at row t-1. A
    relative price path is rebuilt from the log returns; its starting
    level does not affect the signal.
    """
    if window <= 0:
        raise ValueError("SMA window must be greater than zero.")
    log_returns = pd.to_numeric(df["log_return"], errors="coerce")
    if log_returns.isna().any():
        raise ValueError("SMA baseline found NaN values in 'log_return'.")
    price = np.exp(log_returns.cumsum())
    above = (price > price.rolling(window).mean()).to_numpy()

    def action_fn(obs):
        # The decision that earns row t's return uses the signal at row t-1.
        return 2 if above[env.current_step - 1] else 1

    return f"SMA({window})", action_fn, {"window": window}


def load_return_history(df):
    """Daily log returns of the asset over its whole downloaded history.

    Rule-based strategies need more history than a split holds (momentum
    looks back 126 days; a split starts trading after 60). Days before the
    split are past data, so using them adds no look-ahead. Returns a
    Series indexed by date, or None if the raw download is not available.
    """
    path = os.path.join("data", "raw", f"raw_data_{config.TICKER}_{config.START_DATE}_{config.END_DATE}.csv")
    if not os.path.exists(path):
        return None
    processor = DataProcessor()
    raw = processor.add_log_returns(processor.clean_data(pd.read_csv(path)))
    history = pd.Series(raw["log_return"].to_numpy(), index=pd.to_datetime(raw["date"]))

    split_dates = pd.to_datetime(df["date"])
    if not split_dates.isin(history.index).all():
        raise ValueError(f"{path} does not cover every day of the split")
    if not np.allclose(history.loc[split_dates].to_numpy(), df["log_return"].to_numpy(), atol=1e-10):
        raise ValueError(f"{path} returns differ from the split's log_return column")
    return history


def build_signal_strategy(key, env, df):
    """Play a SignalStrategy: the action for row t uses returns up to t-1.

    Positions are computed on the full return history (see
    load_return_history) and read off on the split's dates, so a long
    lookback is warmed up before trading starts.
    """
    strategy = SIGNAL_STRATEGIES[key]()
    history = load_return_history(df)
    if history is None:
        print("  WARNING: raw price history not found; the strategy warms up "
              "inside the split and holds cash until it has enough data.")
        targets = strategy.target_positions(df["log_return"]).to_numpy()
        source = "split only"
    else:
        series = strategy.target_positions(history)
        series.index = history.index
        targets = series.loc[pd.to_datetime(df["date"])].to_numpy()
        source = "full downloaded history"

    def action_fn(obs):
        # Position wanted after seeing row t-1, held over row t.
        return int(targets[env.current_step - 1]) + 1

    return strategy.name, action_fn, {"params": strategy.params(), "history": source}


def build_single_baseline(key, env, df, args):
    if key == "buy_and_hold":
        return "Buy-and-Hold", (lambda obs: 2), {}
    if key == "cash":
        return "Cash", (lambda obs: 1), {}
    if key == "sma":
        return build_sma(env, df, args.sma_window)
    if key in SIGNAL_STRATEGIES:
        return build_signal_strategy(key, env, df)
    raise ValueError(f"Unknown single-asset baseline: {key}")


# Multi-asset baselines
def build_multi_baseline(key, env_factory):
    """Returns (name, env, action_fn, meta). Optimiser baselines need an
    environment built around their own optimiser."""
    if key in multi_asset_optimizers():
        name, make_optimizer = multi_asset_optimizers()[key]
        env = env_factory(optimizer=make_optimizer())
        optimizer_action = env.n_actions - 1
        return name, env, (lambda obs: optimizer_action), {"rebalance_every_days": 20, "lookback_days": 60}
    env = env_factory()
    if key == "equal_weight":
        return "Equal weight", env, (lambda obs: 1), {"rebalanced": "daily"}
    if key == "cash":
        return "Cash", env, (lambda obs: 0), {}
    if key == "all_spy":
        spy_action = 2 + env.tickers.index("SPY")
        return "All SPY", env, (lambda obs: spy_action), {}
    raise ValueError(f"Unknown multi-asset baseline: {key}")


# Reporting
def action_labels(env):
    return env.action_names if hasattr(env, "action_names") else [SINGLE_ACTION_NAMES[a] for a in range(3)]


def report(name, result, labels, risk_free_rate=0.0):
    metrics = compute_all_metrics(result.portfolio_history, risk_free_rate=risk_free_rate)
    if result.positions and np.ndim(result.positions[0]) == 1:
        # Continuous weights: the average share of each asset (and cash).
        mean = np.mean(result.positions, axis=0)
        dist = {labels[i]: 100.0 * mean[i] for i in range(len(labels))}
    else:
        counts = np.bincount(result.positions, minlength=len(labels))
        dist = {labels[a]: 100.0 * counts[a] / counts.sum() for a in range(len(labels))}
    QuantRLLogger(agent_name=name, asset_symbol="").print_evaluation_report(
        name, metrics, {k: v for k, v in dist.items() if v > 0}, result.portfolio_history[-1]
    )
    print(f"  Annualised Volatility : {metrics['annualized_volatility']:.2%}")
    print(f"  Worst Single-Step Loss: {metrics['worst_single_period_loss']:.2%}")
    if result.risk_overrides:
        print(f"  Risk Overrides        : {result.risk_overrides} steps forced flat")
    return metrics, dist


def build_equity_frame(dates, result, labels):
    n = len(result.positions)
    if n and np.ndim(result.positions[0]) == 1:
        frame = pd.DataFrame({"date": [dates[i] for i in result.step_indices],
                              "portfolio_value": result.portfolio_history[1:1 + n]})
        weights = np.asarray(result.positions)
        for i, label in enumerate(labels):
            frame[f"weight_{label}"] = weights[:, i]
        return frame
    return pd.DataFrame({
        "date": [dates[i] for i in result.step_indices],
        "portfolio_value": result.portfolio_history[1:1 + n],
        "position_action": result.positions,
        "position_label": [labels[a] for a in result.positions],
    })


def slug(name: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_")


def json_safe(value):
    """Make nested values JSON-friendly (NaN/inf become null)."""
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, (np.floating, float)):
        value = float(value)
        return value if np.isfinite(value) else None
    if isinstance(value, np.integer):
        return int(value)
    return value


def plot_comparison(frames, title, path):
    plt.figure(figsize=(11, 5))
    for name, frame in frames.items():
        plt.plot(pd.to_datetime(frame["date"]), frame["portfolio_value"], label=name, linewidth=1.4)
    plt.title(title)
    plt.ylabel("Portfolio value")
    plt.legend(fontsize=8)
    plt.grid(True, linestyle="--", alpha=0.4)
    plt.tight_layout()
    plt.savefig(path, dpi=130)
    plt.close()


def append_log(path, row):
    """Append one row to the evaluation log without changing earlier rows.

    If the row brings columns the log does not have yet, they are added to
    the header and every existing line gets empty fields for them; the
    existing text is otherwise kept byte for byte.
    """
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    if not os.path.exists(path):
        pd.DataFrame([row]).to_csv(path, index=False)
        return

    with open(path, encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    header = lines[0].split(",")
    extra = [c for c in row if c not in header]
    if extra:
        lines[0] = ",".join(header + extra)
        lines[1:] = [line + "," * len(extra) for line in lines[1:]]
        header += extra
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    pd.DataFrame([row]).reindex(columns=header).to_csv(path, mode="a", header=False, index=False)


# Command line
def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Evaluate trading agents on a held-out split.")
    parser.add_argument("--dataset", default="base", choices=["base", "extended", "multi_asset"])
    parser.add_argument("--split", choices=["val", "test"], default="val")
    parser.add_argument("--agent", default="all",
                        help="'all' = baselines plus every agent whose checkpoint is given; "
                             "or one of: muzero, ppo, sac, or a baseline key.")
    parser.add_argument("--muzero-ckpt", default=None)
    parser.add_argument("--ppo-ckpt", default=None)
    parser.add_argument("--sac-ckpt", default=None, help="SAC actor (multi_asset only).")
    parser.add_argument("--no-baselines", action="store_true", help="Evaluate only the given agents.")
    parser.add_argument("--cost-profile", default="baseline", choices=sorted(COST_PROFILES))
    parser.add_argument("--sma-window", type=int, default=SMA_WINDOW)
    parser.add_argument("--max-drawdown", type=float, default=None,
                        help="Optional RiskManager kill switch for MuZero/PPO (single asset), e.g. 0.15.")
    parser.add_argument("--cooldown-steps", type=int, default=5)
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    parser.add_argument("--log-path", default=os.path.join(DEFAULT_OUT_DIR, "evaluation_log.csv"),
                        help="Append-only record of every evaluation (default: the shared log).")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args(argv)

    if args.agent == "muzero" and not args.muzero_ckpt:
        parser.error("--muzero-ckpt is required with --agent muzero")
    if args.agent == "ppo" and not args.ppo_ckpt:
        parser.error("--ppo-ckpt is required with --agent ppo")
    if args.agent == "sac" and not args.sac_ckpt:
        parser.error("--sac-ckpt is required with --agent sac")
    if args.sac_ckpt and not is_multi_asset(args.dataset):
        parser.error("SAC chooses portfolio weights: use --dataset multi_asset")
    if args.max_drawdown and is_multi_asset(args.dataset):
        parser.error("--max-drawdown is only supported for single-asset datasets")
    return args


def resolve_agents(args):
    baselines = MULTI_BASELINES if is_multi_asset(args.dataset) else BASELINES
    if args.agent != "all":
        if args.agent not in ("muzero", "ppo", "sac") and args.agent not in baselines:
            raise SystemExit(f"Unknown agent '{args.agent}' for dataset {args.dataset}.")
        return [args.agent]
    agents = [k for k, ckpt in (("muzero", args.muzero_ckpt), ("ppo", args.ppo_ckpt),
                                ("sac", args.sac_ckpt)) if ckpt]
    return agents if args.no_baselines else agents + baselines


def main(argv=None):
    args = parse_args(argv)
    set_seed(config.SEED)
    os.makedirs(args.out_dir, exist_ok=True)

    df, data_path = load_split(args.dataset, args.split)
    data_sha = file_sha256(data_path)
    cost_model = COST_PROFILES[args.cost_profile]
    risk_free = risk_free_for(df) if cost_model.earn_cash_interest else None
    multi = is_multi_asset(args.dataset)

    def env_factory(**kwargs):
        return make_env(args.dataset, df, cost_model=cost_model, risk_free_annual=risk_free, **kwargs)

    probe = env_factory()
    dates = probe.dates if multi else list(df["date"])
    print(f"Evaluating '{args.dataset}' on the '{args.split}' split: {data_path}")
    print(f"Traded days start at {dates[probe.lookback]} (the first {probe.lookback} are lookback only).")
    print(f"Cost profile: {args.cost_profile} {asdict(cost_model)}")
    if args.split == "test":
        print("NOTE: test-set run. It will be recorded in the evaluation log.")

    table, frames = {}, {}
    for key in resolve_agents(args):
        print(f"\n=== {key} ===")
        risk_manager = None
        if key == "sac":
            env = env_factory(continuous=True)
            name, action_fn, meta = build_sac(env, args.sac_ckpt)
        elif key in ("muzero", "ppo"):
            env = env_factory()
            name, action_fn, meta = (build_muzero(env, args.muzero_ckpt) if key == "muzero"
                                     else build_ppo(env, args.ppo_ckpt))
            if args.max_drawdown:
                risk_manager = RiskManager(max_drawdown=args.max_drawdown, cooldown_steps=args.cooldown_steps)
        elif multi:
            name, env, action_fn, meta = build_multi_baseline(key, env_factory)
        else:
            env = env_factory()
            name, action_fn, meta = build_single_baseline(key, env, df, args)

        result = play_split(env, action_fn, risk_manager)
        labels = action_labels(env)
        # When cash earns interest, Sharpe and Sortino are measured against
        # the same daily T-bill rate, so cash itself scores about zero.
        rf_traded = risk_free[result.step_indices] if risk_free is not None else 0.0
        metrics, dist = report(name, result, labels, rf_traded)
        frame = build_equity_frame(dates, result, labels)
        frames[name] = frame
        table[name] = {k: v for k, v in metrics.items() if k != "rolling_drawdown_series"}

        stem = f"{args.split}_{slug(name)}"
        frame.to_csv(os.path.join(args.out_dir, f"{stem}_equity.csv"), index=False)
        record = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "agent": name, "agent_key": key, "dataset": args.dataset, "split": args.split,
            "data_file": data_path, "data_sha256": data_sha,
            "cost_profile": args.cost_profile, "cost_model": asdict(cost_model),
            "feature_cols": probe.feature_cols, "obs_shape": list(probe.observation_space.shape),
            "traded_start": str(frame["date"].iloc[0]), "traded_end": str(frame["date"].iloc[-1]),
            "traded_steps": len(frame), "risk_overlay_max_drawdown": args.max_drawdown,
            "action_distribution_pct": dist, "metrics": table[name], "agent_meta": meta,
        }
        with open(os.path.join(args.out_dir, f"{stem}_run.json"), "w", encoding="utf-8") as handle:
            json.dump(json_safe(record), handle, indent=4)
        append_log(args.log_path, {
            "timestamp": record["timestamp"], "dataset": args.dataset, "split": args.split,
            "cost_profile": args.cost_profile, "agent": name,
            "checkpoint": meta.get("checkpoint", ""), "data_sha256_12": data_sha[:12],
            "traded_start": record["traded_start"], "traded_end": record["traded_end"],
            "total_return": table[name]["total_return"], "sharpe_ratio": table[name]["sharpe_ratio"],
            "max_drawdown": table[name]["max_drawdown"],
        })

    if len(frames) > 1 and not args.no_plots:
        plot_comparison(frames, f"Equity curves: {args.dataset}, {args.split} split",
                        os.path.join(args.out_dir, f"{args.split}_equity_comparison.png"))
    out_path = os.path.join(args.out_dir, f"{args.split}_results.csv")
    pd.DataFrame(table).T.to_csv(out_path)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    main()
