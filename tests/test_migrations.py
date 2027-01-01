"""Schema migrations (Alembic) and backups: nothing lost, nothing changed without a backup, and every
backup restorable.

The migration tests also run against PostgreSQL when TRADING_TEST_DATABASE_URL names an empty test
database (CI does this); its contents are deleted.
"""

import os
import shutil
from datetime import datetime

import pandas as pd
import pytest
import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext

from src.service import backup, schema
from src.service.__main__ import main
from src.service.config import PortfolioConfig, Settings
from src.service.daily import run_daily, trade_portfolio_day
from src.service.store import SchemaMismatch, Store, metadata
from tests.test_service import TICKERS, FakeMarket, after_close, synthetic_prices

POSTGRES = os.environ.get("TRADING_TEST_DATABASE_URL")
# Tables added by revisions after 0001, which databases before Alembic never had.
AFTER_BASELINE = ("trades", "assessments", "baskets", "sessions", "users")


@pytest.fixture(params=["sqlite", "postgresql"])
def url(request, tmp_path):
    if request.param == "sqlite":
        return f"sqlite:///{tmp_path / 'trading.db'}"
    if not POSTGRES:
        pytest.skip("set TRADING_TEST_DATABASE_URL to an empty PostgreSQL test database")
    engine = sa.create_engine(POSTGRES)
    tables = sa.MetaData()
    tables.reflect(engine)
    tables.drop_all(engine)
    engine.dispose()
    return POSTGRES


def make_pre_alembic(url: str, version: int, drop=()):
    """Turn a database into what the code before Alembic left at `version`: no alembic_version, a
    schema_info table, and without the tables that version did not have yet."""
    drop = tuple(drop) + AFTER_BASELINE
    engine = sa.create_engine(url)
    with engine.begin() as conn:
        conn.execute(sa.text("DROP TABLE alembic_version"))
        conn.execute(sa.text("CREATE TABLE schema_info (version INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("INSERT INTO schema_info (version) VALUES (:v)"), {"v": version})
        for table in drop:
            conn.execute(sa.text(f"DROP TABLE {table}"))
    engine.dispose()


def row_counts(url: str) -> dict:
    engine = sa.create_engine(url)
    with engine.connect() as conn:
        counts = {t: conn.execute(sa.text(f'SELECT COUNT(*) FROM "{t}"')).scalar()
                  for t in sa.inspect(engine).get_table_names() if t not in ("alembic_version", "schema_info")}
    engine.dispose()
    return counts


def traded(url: str, days: int = 2) -> Store:
    store = Store(url)
    store.create_portfolio("ew", PortfolioConfig("equal_weight", tickers=TICKERS))
    history = synthetic_prices(60)
    for day in history.close.index[-days:]:
        trade_portfolio_day(store, "ew", history.up_to(day.date()))
    return store


def test_the_migrations_build_exactly_the_tables_the_code_uses(url):
    schema.upgrade(url)
    engine = sa.create_engine(url)
    with engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), metadata) == []
    assert schema.current(engine) == schema.head()
    engine.dispose()


def test_a_new_database_starts_at_the_latest_revision_and_one_behind_is_refused_unchanged(url):
    store = Store(url)
    assert schema.current(store.engine) == schema.head()
    make_pre_alembic(url, 9)
    with pytest.raises(SchemaMismatch, match="schema version 9.*migrate"):
        Store(url)
    assert schema.describe(sa.create_engine(url)) == "schema version 9 (before Alembic)"  # not changed


def test_a_pre_alembic_database_is_migrated_with_its_data(url):
    traded(url)
    before = row_counts(url)
    make_pre_alembic(url, 8, drop=("alerts",))
    schema.upgrade(url)
    store = Store(url)
    assert row_counts(url) == {**before, "alerts": 0}
    assert store.state("ew").date is not None
    assert "schema_info" not in sa.inspect(store.engine).get_table_names()


def test_an_unknown_database_is_not_touched(url):
    engine = sa.create_engine(url)
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE portfolios (portfolio_id TEXT)"))
    with pytest.raises(RuntimeError, match="Unknown database"):
        schema.upgrade(url)
    assert sa.inspect(engine).get_table_names() == ["portfolios"]


def test_the_migrate_command_backs_up_first_and_then_says_it_is_up_to_date(tmp_path, monkeypatch, capsys):
    url = f"sqlite:///{tmp_path / 'trading.db'}"
    traded(url)
    before = row_counts(url)
    make_pre_alembic(url, 9)
    monkeypatch.setenv("TRADING_DATABASE_URL", url)
    monkeypatch.setenv("TRADING_BACKUP_DIR", str(tmp_path / "backups"))
    assert main(["run-daily"]) == 2 and "Run `python -m src.service migrate`" in capsys.readouterr().err
    assert main(["migrate"]) == 0
    saved = os.listdir(tmp_path / "backups")
    assert len(saved) == 1 and saved[0].endswith("-before-migrate.db")
    assert backup.check(str(tmp_path / "backups" / saved[0])) == "schema version 9 (before Alembic)"
    assert row_counts(url) == before
    assert main(["migrate"]) == 0
    assert "already up to date" in capsys.readouterr().out
    assert len(os.listdir(tmp_path / "backups")) == 1  # nothing to do: no backup either


# ---------- backups ----------

def test_a_backup_taken_while_the_store_is_open_restores_every_row(tmp_path):
    url, folder = f"sqlite:///{tmp_path / 'trading.db'}", str(tmp_path / "backups")
    store = traded(url, days=2)
    saved = backup.backup(url, folder, "2026-11-25")
    assert backup.check(saved) == f"revision {schema.head()}"
    before, state = row_counts(url), store.state("ew")

    history = synthetic_prices(61)
    trade_portfolio_day(store, "ew", history)  # a later day, then a mistake
    with store.engine.begin() as conn:
        conn.execute(sa.text("DELETE FROM positions"))
    aside = backup.restore(url, saved, folder, now=datetime(2026, 11, 27, 9, 30))
    assert row_counts(url) == before and Store(url).state("ew") == state
    assert os.path.basename(aside) == "trading-2026-11-27T093000-before-restore.db"
    assert row_counts(f"sqlite:///{aside}")["positions"] == 0  # the replaced database is kept


def test_a_damaged_or_newer_backup_is_refused_and_nothing_is_replaced(tmp_path):
    url, folder = f"sqlite:///{tmp_path / 'trading.db'}", str(tmp_path / "backups")
    traded(url)
    before = row_counts(url)
    junk = tmp_path / "junk.db"
    junk.write_bytes(b"not a database" * 100)
    with pytest.raises(backup.BackupError, match="not a readable"):
        backup.restore(url, str(junk), folder)

    newer = backup.backup(url, folder, "2026-11-26")
    engine = sa.create_engine(f"sqlite:///{newer}")
    with engine.begin() as conn:
        conn.execute(sa.text("UPDATE alembic_version SET version_num = 'from_the_future'"))
    engine.dispose()
    with pytest.raises(backup.BackupError, match="newer version"):
        backup.restore(url, newer, folder)
    assert row_counts(url) == before
    assert not [n for n in os.listdir(folder) if "before-restore" in n]


def test_retention_keeps_two_weeks_of_days_then_one_per_month(tmp_path):
    days = [d.date().isoformat() for d in pd.bdate_range("2025-06-02", "2026-11-27")]
    for day in days:
        (tmp_path / f"trading-{day}.db").touch()
    for n in range(7):
        (tmp_path / f"trading-2026-11-0{n + 1}T120000-before-migrate.db").touch()
    (tmp_path / "trading-2025-01-01T120000-manual.db").touch()
    backup.prune(str(tmp_path))
    kept = sorted(os.listdir(tmp_path))
    daily = [n[8:18] for n in kept if backup.DAILY.match(n)]
    assert daily[-14:] == days[-14:]
    monthly = daily[:-14]
    assert len(monthly) == 12 and len({d[:7] for d in monthly}) == 12
    assert all(d == max(x for x in days[:-14] if x[:7] == d[:7]) for d in monthly)  # each month's last
    assert len([n for n in kept if "before-migrate" in n]) == 5
    assert "trading-2025-01-01T120000-manual.db" in kept


def test_the_daily_run_backs_up_once_it_has_traded_and_alerts_if_it_cannot(tmp_path):
    from src.service.alerts import Alerts
    from tests.test_alerts import FakeChannel

    folder = tmp_path / "backups"
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS, strategies=(),
                        backup_dir=str(folder))
    store = Store(settings.database_url)
    store.create_portfolio("ew", PortfolioConfig("equal_weight", tickers=TICKERS))
    market = FakeMarket(synthetic_prices(60))
    day = market.full.close.index[-1].date()
    run_daily(store, settings, market, now=after_close(day))
    assert os.listdir(folder) == [f"trading-{day.isoformat()}.db"]
    os.remove(folder / f"trading-{day.isoformat()}.db")
    run_daily(store, settings, market, now=after_close(day))  # nothing traded: no backup
    assert os.listdir(folder) == []

    (tmp_path / "a file").touch()
    broken = Settings(database_url=settings.database_url, tickers=TICKERS, strategies=(),
                      backup_dir=str(tmp_path / "a file"))
    telegram = FakeChannel()
    store.create_portfolio("late", PortfolioConfig("equal_weight", tickers=TICKERS))
    results = run_daily(store, broken, market, now=after_close(day), alerts=Alerts(store, {"telegram": telegram}))
    assert [r.status for r in results] == ["completed"]  # the trade stands
    assert any(subject == "Daily backup failed" for subject, _ in telegram.sent)


def test_an_unfinished_postgres_dump_is_checked_with_pg_restore(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(backup, "_run", lambda args, env=None: calls.append(args) or "")
    assert backup.check(str(tmp_path / "trading-2026-11-25.dump.partial")) == "a PostgreSQL dump"
    assert calls[0][0] == "pg_restore"


def test_backup_and_restore_commands(tmp_path, monkeypatch, capsys):
    url = f"sqlite:///{tmp_path / 'trading.db'}"
    traded(url)
    before = row_counts(url)
    monkeypatch.setenv("TRADING_DATABASE_URL", url)
    monkeypatch.setenv("TRADING_BACKUP_DIR", str(tmp_path / "backups"))
    assert main(["backup"]) == 0
    saved = capsys.readouterr().out.split("backed up to ")[1].split(" ")[0]
    assert saved.endswith("-manual.db")
    assert main(["restore", saved]) == 0
    assert row_counts(url) == before


def test_a_postgres_backup_restores_every_row(url, tmp_path):
    if not url.startswith("postgresql"):
        pytest.skip("the SQLite case is covered above")
    if not shutil.which("pg_dump"):
        pytest.skip("pg_dump is not installed")
    folder = str(tmp_path / "backups")
    store = traded(url)
    before = row_counts(url)
    saved = backup.backup(url, folder, "2026-11-25")
    assert backup.check(saved) == "a PostgreSQL dump"
    with store.engine.begin() as conn:
        conn.execute(sa.text("DELETE FROM positions"))
    backup.restore(url, saved, folder)
    assert row_counts(url) == before


# ---------- two databases on one machine ----------

def test_each_database_keeps_its_own_backups():
    def folder(**env):
        return Settings.from_env(env).backup_dir
    assert folder() == "data/service/backups"
    assert folder(TRADING_DATABASE_URL="sqlite:///data/service/preview/trading.db") == "data/service/preview/backups"
    assert folder(TRADING_DATABASE_URL="postgresql://db/trading") == "data/service/backups"
    assert folder(TRADING_BACKUP_DIR="/elsewhere") == "/elsewhere"
    assert folder(TRADING_BACKUP_DIR="") is None  # switched off


def test_restoring_another_databases_backup_is_refused_unless_accepted(tmp_path, monkeypatch, capsys):
    main_url, preview_url = (f"sqlite:///{tmp_path / name / 'trading.db'}" for name in ("main", "preview"))
    traded(main_url)
    traded(preview_url)
    Store(main_url).create_portfolio("only_in_main", PortfolioConfig("equal_weight", tickers=TICKERS))
    other = backup.backup(preview_url, str(tmp_path / "preview" / "backups"), "2026-12-30")
    before = row_counts(main_url)
    monkeypatch.setenv("TRADING_DATABASE_URL", main_url)
    monkeypatch.delenv("TRADING_BACKUP_DIR", raising=False)
    assert main(["restore", other]) == 2
    assert "only_in_main" in capsys.readouterr().err
    assert row_counts(main_url) == before and not (tmp_path / "main" / "backups").exists()
    assert main(["restore", other, "--accept-loss"]) == 0
    assert Store(main_url).portfolio("only_in_main") is None
    assert os.listdir(tmp_path / "main" / "backups")  # the replaced database was saved first
