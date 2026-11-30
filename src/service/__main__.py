"""
Command line for the trading service.

    python -m src.service run-daily              trade the latest finished session (idempotent)
    python -m src.service backfill --start 2025-01-02
                                                 replay past sessions as a simulation
    python -m src.service serve --port 8000      REST API + dashboard
    python -m src.service scheduler              run-daily every --interval seconds, forever
    python -m src.service kill-switch on --portfolio momentum_top3 --reason "manual review"
    python -m src.service evaluate docs/evaluations/etf_strategies.json --out docs/evaluations
                                                 compare strategies; writes a JSON and a Markdown report
                                                 (--snapshot <sha>: rerun on an earlier report's exact data)
    python -m src.service migrate                bring the database's schema up to date (backs it up first)
    python -m src.service backup                 back the database up now
    python -m src.service restore <file>         replace the database with a backup (stop the server first)

Settings come from environment variables (see src/service/config.py).
run-daily exits with status 1 if any portfolio failed, so a scheduler
(cron, EventBridge, ECS) can alert on it.
"""

import argparse
import logging
import sys
import time
from typing import Optional
from datetime import date, datetime

from src.service.config import Settings
from src.service.daily import backfill, run_daily
from src.service.market_data import YahooMarketData
from src.service.store import SchemaMismatch, Store

log = logging.getLogger("trading")


def run_evaluation_file(store, market_data, spec_path: str, out_dir: str, risk_free=None,
                        snapshot: Optional[str] = None) -> int:
    """Run an evaluation described in a JSON file and write its reports next to it.
    With `snapshot`, on exactly the prices and rates of an earlier run."""
    import json
    import os

    from src.service.evaluation import EvaluationSpec, evaluate, report_markdown

    with open(spec_path, encoding="utf-8") as handle:
        spec = EvaluationSpec.from_dict(json.load(handle))
    name = os.path.splitext(os.path.basename(spec_path))[0]
    report = evaluate(spec, store, market_data, lambda fraction, message: log.info("%3.0f%% %s", fraction * 100,
                                                                                  message),
                      risk_free=risk_free, snapshot=snapshot)
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, f"{name}.report")
    with open(base + ".json", "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=1)
    with open(base + ".md", "w", encoding="utf-8") as handle:
        handle.write(report_markdown(report, name.replace("_", " ").capitalize()))
    print(f"wrote {base}.json and {base}.md")
    return 0


def _report(results) -> int:
    for r in results:
        if r.status != "skipped":
            print(f"{r.portfolio_id:<16} {r.date}  {r.status:<9} {r.message}")
    failed = [r for r in results if r.status == "failed"]
    if not any(r.status != "skipped" for r in results):
        print("Nothing to do: every portfolio is up to date.")
    return 1 if failed else 0


def scheduler_loop(store, settings, market_data, interval: int, rates=None, alpaca=None, alerts=None):
    """Poll and trade. Simple and robust: run_daily is idempotent and never
    trades an unfinished session, so polling often is safe, and the service
    catches up by itself after downtime."""
    log.info("scheduler started; checking every %ss", interval)
    while True:
        try:
            run_daily(store, settings, market_data, rates=rates, alpaca=alpaca, alerts=alerts)
        except Exception:
            log.exception("daily run failed; will retry in %ss", interval)
        time.sleep(interval)


def database_command(args, settings) -> int:
    """migrate, backup and restore: they work on a database at any schema revision."""
    import sqlalchemy as sa

    from src.service import backup, schema

    folder = settings.backup_dir or "data/service/backups"
    if args.command == "backup":
        path = backup.backup(settings.database_url, folder, f"{datetime.now():%Y-%m-%dT%H%M%S}-manual")
        print(f"backed up to {path} (manual backups are never deleted automatically)")
        return 0
    if args.command == "restore":
        print(f"{args.file}: {backup.check(args.file)}")
        saved = backup.restore(settings.database_url, args.file, folder)
        if saved:
            print(f"the database it replaced is saved as {saved}")
        print("restored; run `python -m src.service migrate` if the code needs a newer schema")
        return 0
    engine = sa.create_engine(settings.database_url)
    try:
        found, empty = schema.describe(engine), not sa.inspect(engine).get_table_names()
        if schema.current(engine) == schema.head():
            print(f"already up to date ({found})")
            return 0
    finally:
        engine.dispose()
    if not empty:
        print(f"backed up to {backup.before('migrate', settings.database_url, folder)}")
    schema.upgrade(settings.database_url)
    print(f"migrated from {found} to revision {schema.head()}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.service", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run-daily", help="trade the latest finished session")
    p_back = sub.add_parser("backfill", help="replay past sessions as a simulation")
    p_back.add_argument("--start", required=True, type=date.fromisoformat)
    p_serve = sub.add_parser("serve", help="REST API and dashboard")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_sched = sub.add_parser("scheduler", help="run-daily in a loop")
    p_sched.add_argument("--interval", type=int, default=1800, help="seconds between checks")
    p_kill = sub.add_parser("kill-switch", help="engage or release a portfolio's kill switch")
    p_kill.add_argument("state", choices=["on", "off"])
    p_kill.add_argument("--portfolio", required=True)
    p_kill.add_argument("--reason", required=True)
    p_eval = sub.add_parser("evaluate", help="compare strategies under identical conditions")
    p_eval.add_argument("spec", help="JSON file: an evaluation request (see docs/service.md)")
    p_eval.add_argument("--out", default=".", help="folder for <spec name>.report.json and .report.md")
    p_eval.add_argument("--snapshot", help="rerun on the data snapshot of an earlier report (its provenance.snapshot)")
    sub.add_parser("migrate", help="bring the database's schema up to date, after a backup")
    sub.add_parser("backup", help="back the database up now")
    p_restore = sub.add_parser("restore", help="replace the database with a backup")
    p_restore.add_argument("file")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env()
    if args.command in ("migrate", "backup", "restore"):
        return database_command(args, settings)
    try:
        store = Store(settings.database_url)
    except SchemaMismatch as exc:
        print(exc, file=sys.stderr)
        return 2
    market_data = YahooMarketData()

    from src.service.alpaca import AlpacaPaper
    from src.service.alerts import Alerts
    alpaca = AlpacaPaper.from_env()  # None unless both TRADING_ALPACA_* keys are set
    alerts = Alerts.from_env(store)  # Telegram and email, each only if its variables are set
    if args.command == "run-daily":
        from src.service.alternative import fred_fetcher
        return _report(run_daily(store, settings, market_data, rates=fred_fetcher(), alpaca=alpaca, alerts=alerts))
    if args.command == "backfill":
        from src.service.alternative import fred_fetcher
        return _report(backfill(store, settings, market_data, args.start, rates=fred_fetcher()))
    if args.command == "serve":
        import uvicorn

        from src.service.api import create_app
        from src.service.alternative import fred_fetcher
        from src.service.autotrader import AutoTrader
        from src.service.market import YahooLive
        fred = fred_fetcher()
        trader = AutoTrader(store, settings, market_data, rates=fred, alpaca=alpaca, alerts=alerts)
        app = create_app(store, settings, market_data, live=YahooLive(), fred=fred, alpaca=alpaca, autotrader=trader,
                         alerts=alerts)
        uvicorn.run(app, host=args.host, port=args.port)
        return 0
    if args.command == "scheduler":
        from src.service.alternative import fred_fetcher
        scheduler_loop(store, settings, market_data, args.interval, rates=fred_fetcher(), alpaca=alpaca, alerts=alerts)
    if args.command == "evaluate":
        from src.service.alternative import fred_fetcher
        return run_evaluation_file(store, market_data, args.spec, args.out, fred_fetcher(), args.snapshot)
    if args.command == "kill-switch":
        store.set_kill_switch(args.portfolio, args.state == "on", args.reason)
        print(f"{args.portfolio}: kill switch {args.state} ({args.reason})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
