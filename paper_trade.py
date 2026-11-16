"""
Paper-trade one strategy day by day, recording every order and fill in a
SQLite ledger.

With no live market feed, the runner replays a historical split one
trading day at a time; each day is exactly what a scheduled after-close
job would do. Re-running is safe: days already in the ledger are skipped,
and a run resumes from its last saved day.

Examples
--------
    # Replay the SMA rule over the test split
    python3 paper_trade.py --strategy sma --split test

    # A trained agent, realistic costs, into a named ledger
    python3 paper_trade.py --strategy ppo --ckpt runs/final/ppo_seed1/ppo_final.pth \
        --split test --cost-profile realistic --db logs/paper/paper.db

    # Process a single day (what a daily cron job would run)
    python3 paper_trade.py --strategy sma --split test --date 2025-06-02
"""

import argparse
import os

import pandas as pd

import evaluate
from configs.base_config import config
from src.env.costs import COST_PROFILES
from src.env.factory import make_env
from src.execution.broker import SimulatedBroker
from src.execution.ledger import Ledger

STRATEGIES = ["buy_and_hold", "cash", "sma", "momentum", "mean_reversion", "trend", "muzero", "ppo"]


def load_prices(dates):
    """Adjusted closing prices of config.TICKER for the given dates."""
    path = os.path.join("data", "raw", f"raw_data_{config.TICKER}_{config.START_DATE}_{config.END_DATE}.csv")
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path} not found. Run `python3 -m src.pipeline.processor` first.")
    raw = pd.read_csv(path)
    prices = pd.Series(raw["close"].to_numpy(), index=pd.to_datetime(raw["date"]).dt.strftime("%Y-%m-%d"))
    missing = [d for d in dates if d not in prices.index]
    if missing:
        raise ValueError(f"No price for {len(missing)} dates, e.g. {missing[:3]}")
    return prices


def build_policy(strategy, env, df, args):
    if strategy == "muzero":
        return evaluate.build_muzero(env, args.ckpt)
    if strategy == "ppo":
        return evaluate.build_ppo(env, args.ckpt)
    return evaluate.build_single_baseline(strategy, env, df, args)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--strategy", required=True, choices=STRATEGIES)
    parser.add_argument("--ckpt", default=None, help="Checkpoint for muzero/ppo.")
    parser.add_argument("--dataset", default="base", choices=["base", "extended"])
    parser.add_argument("--split", default="test", choices=["val", "test"])
    parser.add_argument("--cost-profile", default="baseline", choices=sorted(COST_PROFILES))
    parser.add_argument("--db", default=os.path.join("logs", "paper", "paper.db"))
    parser.add_argument("--run-id", default=None, help="Default: <strategy>_<dataset>_<split>_<cost profile>.")
    parser.add_argument("--date", default=None, help="Process only this day (YYYY-MM-DD).")
    parser.add_argument("--start", default=None)
    parser.add_argument("--end", default=None)
    parser.add_argument("--sma-window", type=int, default=evaluate.SMA_WINDOW)
    args = parser.parse_args(argv)
    if args.strategy in ("muzero", "ppo") and not args.ckpt:
        parser.error("--ckpt is required for muzero and ppo")

    df, data_path = evaluate.load_split(args.dataset, args.split)
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    cost_model = COST_PROFILES[args.cost_profile]
    risk_free = evaluate.risk_free_for(df) if cost_model.earn_cash_interest else None
    env = make_env(args.dataset, df, cost_model=cost_model, risk_free_annual=risk_free)
    name, action_fn, meta = build_policy(args.strategy, env, df, args)

    os.makedirs(os.path.dirname(args.db) or ".", exist_ok=True)
    ledger = Ledger(args.db)
    run_id = args.run_id or f"{args.strategy}_{args.dataset}_{args.split}_{args.cost_profile}"
    from src.execution.paper_trader import PaperTrader

    trader = PaperTrader(
        run_id=run_id, strategy_name=name, action_fn=action_fn, env=env,
        prices=load_prices(list(df["date"])), symbol=config.TICKER,
        broker=SimulatedBroker(config.INITIAL_CAPITAL, cost_model), ledger=ledger,
        settings={"strategy": args.strategy, "ckpt": args.ckpt, "dataset": args.dataset,
                  "split": args.split, "cost_profile": args.cost_profile, "data_file": data_path},
        risk_free_annual=risk_free,
    )
    results = [trader.run_day(args.date)] if args.date else trader.run_period(args.start, args.end)
    done = [r for r in results if r["status"] == "done"]
    curve = ledger.equity_curve(run_id)
    print(f"Run '{run_id}' ({name}): {len(done)} days processed, {len(results) - len(done)} skipped.")
    if curve:
        print(f"Equity {curve[0][1]:,.2f} on {curve[0][0]} -> {curve[-1][1]:,.2f} on {curve[-1][0]}")
    print(f"Ledger: {args.db}")
    ledger.close()


if __name__ == "__main__":
    main()
