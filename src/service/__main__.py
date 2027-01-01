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
    python -m src.service reset --all --reason "common start"
                                                 delete trading records (backs up first; config kept),
                                                 then replay them all with backfill from one start date
    python -m src.service valuation              valuation agent: assess every stock (SEC EDGAR + Yahoo)
                                                 and add the verdicts to its ledger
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

    folder = settings.backup_folder()
    if args.command == "backup":
        path = backup.backup(settings.database_url, folder, f"{datetime.now():%Y-%m-%dT%H%M%S}-manual")
        print(f"backed up to {path} (manual backups are never deleted automatically)")
        return 0
    if args.command == "restore":
        print(f"{args.file}: {backup.check(args.file)}")
        try:
            saved = backup.restore(settings.database_url, args.file, folder, accept_loss=args.accept_loss)
        except backup.WouldLose as exc:
            print(exc, file=sys.stderr)
            return 2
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
    p_reset = sub.add_parser("reset", help="delete portfolios' trading records (configuration kept), after a "
                                           "backup, so they can be replayed with backfill from one start date")
    which = p_reset.add_mutually_exclusive_group(required=True)
    which.add_argument("--all", action="store_true", help="every simulated portfolio")
    which.add_argument("--portfolio", action="append", help="this portfolio (repeat for more)")
    p_reset.add_argument("--reason", required=True)
    sub.add_parser("valuation", help="assess every stock's valuation and add the verdicts to the ledger")
    p_bsk = sub.add_parser("basket", help="form a forward long-short basket from the latest valuation verdicts")
    p_bsk.add_argument("--size", type=int, default=30, help="stocks on each side")
    p_vbt = sub.add_parser("valuation-backtest", help="historical test: long the cheapest, short the most expensive, "
                                                     "monthly (docs/evaluations/valuation_long_short.md)")
    p_vbt.add_argument("--start", default="2012-01-01", type=date.fromisoformat)
    p_vbt.add_argument("--out", default="docs/evaluations", help="folder for the .report.json and .report.md")
    p_qvb = sub.add_parser("quality-value-backtest", help="historical test: the cheapest good-quality S&P 500 stocks, "
                                                          "monthly (docs/evaluations/four_strategies_2026_12.md)")
    p_qvb.add_argument("--start", type=date.fromisoformat, default=date(2012, 1, 1))
    p_qvb.add_argument("--out", default="docs/evaluations", help="folder for the .report.json and .report.md")
    p_obt = sub.add_parser("overextended-backtest",
                           help="historical test: short the most overextended, expensive stocks, hedged with SPY "
                                "(docs/evaluations/short_overextended.md)")
    p_obt.add_argument("--start", default="2012-01-01", type=date.fromisoformat)
    p_obt.add_argument("--out", default="docs/evaluations", help="folder for the .report.json and .report.md")
    p_cpb = sub.add_parser("crypto-pump-backtest",
                           help="historical test: short crypto pumps while Bitcoin is in a downtrend "
                                "(docs/evaluations/short_crypto_pumps.md)")
    p_cpb.add_argument("--out", default="docs/evaluations", help="folder for the .report.json and .report.md")
    p_user = sub.add_parser("create-user", help="add an account that can sign in (asks for the password)")
    p_user.add_argument("username")
    p_user.add_argument("--name", help="the name shown in the app (default: the username)")
    p_user.add_argument("--role", choices=["admin", "trader"], default="admin")
    p_user.add_argument("--timezone", default="America/New_York")
    sub.add_parser("migrate", help="bring the database's schema up to date, after a backup")
    sub.add_parser("backup", help="back the database up now")
    p_restore = sub.add_parser("restore", help="replace the database with a backup")
    p_restore.add_argument("file")
    p_restore.add_argument("--accept-loss", action="store_true",
                           help="restore even if the backup lacks portfolios the database has now")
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
    if args.command == "reset":
        from src.service import backup
        ids = args.portfolio or [p["portfolio_id"] for p in store.list_portfolios()
                                 if store.portfolio_config(p["portfolio_id"]).broker == "simulated"]
        unknown = sorted(set(ids) - {p["portfolio_id"] for p in store.list_portfolios()})
        if unknown:
            print(f"unknown portfolio(s): {unknown}", file=sys.stderr)
            return 2
        folder = settings.backup_folder()
        print(f"backed up to {backup.before('reset', settings.database_url, folder)}")
        for pid in ids:
            print(f"{pid}: reset, {store.reset_portfolio(pid, args.reason)} rows deleted")
        print("now replay them from one date: python -m src.service backfill --start YYYY-MM-DD")
        return 0
    if args.command == "valuation":
        from src.service.fundamentals import Edgar
        from src.service.market_data import last_finished_session
        from src.service.universe import INSTRUMENTS
        from src.service.valuation import refresh
        stocks = [i for i in INSTRUMENTS if i.kind == "stock"]
        found = refresh(store, Edgar(), market_data, last_finished_session(datetime.now().astimezone()), stocks)
        for verdict in ("cheap", "expensive"):
            names = [f"{a.ticker} ({a.value_score:.0f})" for a in sorted(found, key=lambda a: -(a.value_score or 0))
                     if a.verdict == verdict]
            print(f"{verdict}: {', '.join(names) or 'none'}")
        return 0
    if args.command == "basket":
        from src.service.baskets import form
        made = form(store, args.size)
        longs = [m["ticker"] for m in made["members"] if m["side"] == "long"]
        shorts = [m["ticker"] for m in made["members"] if m["side"] == "short"]
        print(f"basket {made['id']}: {made['name']} (enters at the next session's close)")
        print(f"long ({len(longs)}): {', '.join(longs)}")
        print(f"short ({len(shorts)}): {', '.join(shorts)}")
        return 0
    if args.command == "valuation-backtest":
        import json
        import os

        from src.service import valuation_backtest as vbt
        from src.service.fundamentals import Edgar
        from src.service.market_data import last_finished_session
        from src.service.universe import INSTRUMENTS
        from src.service.valuation import HISTORY_YEARS, fetch_facts
        stocks = [i for i in INSTRUMENTS if i.kind == "stock"]
        end = last_finished_session(datetime.now().astimezone())
        facts = fetch_facts(Edgar(), stocks)
        first = date(args.start.year - HISTORY_YEARS - 1, 1, 1)
        prices = market_data.history(sorted(facts) + ["SPY"], first, end)
        result = vbt.run(facts, prices.close, prices.adjusted, prices.splits, {i.ticker: i.sector for i in stocks},
                         args.start, end)
        rep = vbt.report(result)
        base = os.path.join(args.out, "valuation_long_short")
        with open(base + ".report.json", "w") as fh:
            json.dump(rep, fh, indent=2, default=str)
        result.months.to_csv(base + ".months.csv")
        with open(base + ".report.md", "w") as fh:
            fh.write(vbt.markdown(rep))
        print(vbt.markdown(rep))
        return 0
    if args.command == "quality-value-backtest":
        import json
        import os

        from src.service import quality_value as qv
        from src.service.fundamentals import Edgar
        from src.service.market_data import last_finished_session
        from src.service.universe import INSTRUMENTS
        from src.service.valuation import HISTORY_YEARS, fetch_facts
        stocks = [i for i in INSTRUMENTS if i.kind == "stock"]
        end = last_finished_session(datetime.now().astimezone())
        failed = []

        def note(line):
            print(line)
            if "download failed" in line:
                failed.append(line)
        facts = fetch_facts(Edgar(), stocks, note)
        if len(failed) > 0.02 * len(stocks):  # failed downloads must not pass for a result on fewer stocks
            print(f"{len(failed)} stocks' SEC downloads failed; not reporting. Run it again.", file=sys.stderr)
            return 1
        first = date(args.start.year - HISTORY_YEARS - 1, 1, 1)
        prices = market_data.history(sorted(facts) + ["SPY"], first, end)
        months = qv.run(facts, prices.close, prices.adjusted, prices.splits, {i.ticker: i.sector for i in stocks},
                        {i.ticker for i in stocks if i.group == "S&P 500"}, args.start, end)
        rep = qv.report(months)
        base = os.path.join(args.out, "quality_value")
        with open(base + ".report.json", "w") as fh:
            json.dump(rep, fh, indent=2, default=str)
        months.to_csv(base + ".months.csv")
        with open(base + ".report.md", "w") as fh:
            fh.write(qv.markdown(rep))
        print(qv.markdown(rep))
        return 0
    if args.command == "overextended-backtest":
        import json
        import os

        from src.service import overextended_backtest as obt
        from src.service.fundamentals import Edgar
        from src.service.market_data import last_finished_session
        from src.service.universe import INSTRUMENTS
        from src.service.valuation import HISTORY_YEARS, fetch_facts
        stocks = [i for i in INSTRUMENTS if i.kind == "stock"]
        end = last_finished_session(datetime.now().astimezone())
        failed = []

        def note(line):
            print(line)
            if "download failed" in line:
                failed.append(line)
        facts = fetch_facts(Edgar(), stocks, note)
        if len(failed) > 0.02 * len(stocks):  # failed downloads must not pass for a result on fewer stocks
            print(f"{len(failed)} stocks' SEC downloads failed; not reporting. Run it again.", file=sys.stderr)
            return 1
        first = date(args.start.year - HISTORY_YEARS - 1, 1, 1)
        prices = market_data.history(sorted(facts) + ["SPY"], first, end)
        forms = obt.formations(facts, prices.close, prices.adjusted, prices.splits,
                               {i.ticker: i.sector for i in stocks}, args.start, end)
        rep, primary = obt.report(forms, prices.adjusted)
        base = os.path.join(args.out, "short_overextended")
        with open(base + ".report.json", "w") as fh:
            json.dump(rep, fh, indent=2, default=str)
        primary.months.to_csv(base + ".months.csv")
        with open(base + ".report.md", "w") as fh:
            fh.write(obt.markdown(rep))
        print(obt.markdown(rep))
        return 0
    if args.command == "crypto-pump-backtest":
        import json
        import os

        import pandas as pd

        from src.service import crypto_data
        from src.service import crypto_pump_backtest as cpb
        data = crypto_data.load(progress=print)
        panel = cpb.build_panel(data, crypto_data.spot_btc())
        rep, primary, ctrl = cpb.report(panel, crypto_data.fingerprint(data))
        base = os.path.join(args.out, "short_crypto_pumps")
        with open(base + ".report.json", "w") as fh:
            json.dump(rep, fh, indent=2, default=str)
        trades = [{"symbol": t.symbol, "entry_day": t.entry_day.date(), "entry": t.entry,
                      "exit_day": t.exit_day.date(), "exit": t.exit, "reason": t.reason,
                      "net": t.pnl + t.funding - t.costs} for t in primary.trades]
        pd.DataFrame(trades).to_csv(base + ".trades.csv", index=False)
        with open(base + ".report.md", "w") as fh:
            fh.write(cpb.markdown(rep))
        print(cpb.markdown(rep))
        return 0
    if args.command == "create-user":
        return create_user(store, args)
    if args.command == "kill-switch":
        store.set_kill_switch(args.portfolio, args.state == "on", args.reason)
        print(f"{args.portfolio}: kill switch {args.state} ({args.reason})")
        if args.state == "on":
            from src.service.daily import withdraw_buys
            try:
                withdraw_buys(store, args.portfolio, alpaca)
            except RuntimeError as exc:
                print(exc, file=sys.stderr)
                return 1
    return 0


def create_user(store, args) -> int:
    import getpass

    from src.service import accounts

    password = getpass.getpass(f"Password for {args.username}: ")
    if password != getpass.getpass("Again: "):
        print("The passwords differ.", file=sys.stderr)
        return 1
    name = args.name or args.username
    try:
        accounts.validate(username=args.username, password=password, role=args.role, tz=args.timezone,
                          display_name=name)
        store.create_user(args.username, name, accounts.hash_password(password), args.role, args.timezone)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Created {args.role} account {args.username}. Sign in on Settings > Access.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
