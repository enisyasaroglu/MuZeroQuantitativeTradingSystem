"""
Command line for the trading service.

    python -m src.service run-daily              trade the latest finished session (idempotent)
    python -m src.service backfill --start 2025-01-02
                                                 replay past sessions as a simulation
    python -m src.service serve --port 8000      REST API + dashboard
    python -m src.service scheduler              run-daily every --interval seconds, forever
    python -m src.service kill-switch on --portfolio momentum_top3 --reason "manual review"

Settings come from environment variables (see src/service/config.py).
run-daily exits with status 1 if any portfolio failed, so a scheduler
(cron, EventBridge, ECS) can alert on it.
"""

import argparse
import logging
import sys
import time
from datetime import date

from src.service.config import Settings
from src.service.daily import backfill, run_daily
from src.service.market_data import YahooMarketData
from src.service.store import Store

log = logging.getLogger("trading")


def _report(results) -> int:
    for r in results:
        if r.status != "skipped":
            print(f"{r.portfolio_id:<16} {r.date}  {r.status:<9} {r.message}")
    failed = [r for r in results if r.status == "failed"]
    if not any(r.status != "skipped" for r in results):
        print("Nothing to do: every portfolio is up to date.")
    return 1 if failed else 0


def scheduler_loop(store, settings, market_data, interval: int):
    """Poll and trade. Simple and robust: run_daily is idempotent and never
    trades an unfinished session, so polling often is safe, and the service
    catches up by itself after downtime."""
    log.info("scheduler started; checking every %ss", interval)
    while True:
        try:
            run_daily(store, settings, market_data)
        except Exception:
            log.exception("daily run failed; will retry in %ss", interval)
        time.sleep(interval)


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
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env()
    store = Store(settings.database_url)
    market_data = YahooMarketData()

    if args.command == "run-daily":
        return _report(run_daily(store, settings, market_data))
    if args.command == "backfill":
        return _report(backfill(store, settings, market_data, args.start))
    if args.command == "serve":
        import uvicorn

        from src.service.api import create_app
        from src.service.alternative import fred_fetcher
        from src.service.market import YahooLive
        app = create_app(store, settings, market_data, live=YahooLive(), fred=fred_fetcher())
        uvicorn.run(app, host=args.host, port=args.port)
        return 0
    if args.command == "scheduler":
        scheduler_loop(store, settings, market_data, args.interval)
    if args.command == "kill-switch":
        store.set_kill_switch(args.portfolio, args.state == "on", args.reason)
        print(f"{args.portfolio}: kill switch {args.state} ({args.reason})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
