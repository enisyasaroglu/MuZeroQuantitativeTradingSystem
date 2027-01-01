"""
Backups of the trading database, and restoring one.

    python -m src.service backup              a backup now
    python -m src.service restore <file>      put a backup back (stop the server first)

Taken automatically after every daily run that traded, and before every
migration and restore. The folder is TRADING_BACKUP_DIR
(by default `backups` beside the database file, so each database has its own).

SQLite: SQLite's online backup API, so the server can keep running while it
copies; the copy is checked with PRAGMA integrity_check and opened to read
its schema revision. PostgreSQL: pg_dump's custom format (pg_dump must be
installed and match the server's major version), checked with pg_restore
--list. A backup is written under a temporary name and renamed only once it
has passed its check, so a file named trading-*.db is always usable.

Kept: the newest DAILY_KEPT daily backups, the newest of each of the
MONTHLY_KEPT months before them, and the newest OTHER_KEPT backups taken
before a migration or restore. A backup on the same disk does not survive
losing the disk; copy the folder elsewhere as well.
"""

import os
import re
import shutil
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime
from typing import List, Optional

import sqlalchemy as sa

from src.service import schema

DAILY_KEPT, MONTHLY_KEPT, OTHER_KEPT = 14, 12, 5
DAILY = re.compile(r"^trading-(\d{4}-\d{2}-\d{2})\.(db|dump)$")
OTHER = re.compile(r"^trading-(\d{4}-\d{2}-\d{2}T\d{6})-before-\w+\.(db|dump)$")


class BackupError(RuntimeError):
    pass


class WouldLose(BackupError):
    """The backup lacks portfolios the current database has: it may belong to another database."""


def _sqlite_path(url: str) -> Optional[str]:
    if url.startswith("sqlite:///"):
        return url[len("sqlite:///"):]
    if url.startswith("sqlite:"):
        raise BackupError("an in-memory database cannot be backed up")
    return None


def _pg_env(url: str) -> dict:
    parsed = sa.engine.make_url(url)
    env = dict(os.environ, PGHOST=parsed.host or "localhost", PGPORT=str(parsed.port or 5432),
               PGUSER=parsed.username or "", PGDATABASE=parsed.database or "")
    if parsed.password:
        env["PGPASSWORD"] = parsed.password  # in the environment, not on the command line
    return env


def _run(args: List[str], env=None) -> str:
    if shutil.which(args[0]) is None:
        raise BackupError(f"{args[0]} is not installed; it is needed to back up or restore PostgreSQL")
    done = subprocess.run(args, env=env, capture_output=True, text=True)
    if done.returncode != 0:
        raise BackupError(f"{args[0]} failed: {done.stderr.strip()[-500:]}")
    return done.stdout


def _copy(source: str, target: str) -> None:
    """A consistent copy with SQLite's online backup API, safe while others write to the source."""
    with closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True)) as src, \
            closing(sqlite3.connect(target)) as dst:
        src.backup(dst)


def check(path: str) -> str:
    """Raise BackupError unless the file is a sound backup; return its schema, e.g. 'revision 0001'."""
    if path.removesuffix(".partial").endswith(".dump"):  # backup() checks the .partial file
        _run(["pg_restore", "--list", path])
        return "a PostgreSQL dump"
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
            result = db.execute("PRAGMA integrity_check").fetchone()[0]
    except sqlite3.DatabaseError as exc:
        raise BackupError(f"{path} is not a readable SQLite database: {exc}") from exc
    if result != "ok":
        raise BackupError(f"{path} failed SQLite's integrity check: {result}")
    engine = sa.create_engine(f"sqlite:///{path}")
    try:
        if "portfolios" not in sa.inspect(engine).get_table_names():
            raise BackupError(f"{path} is not a trading database (no portfolios table)")
        revision = schema.current(engine)
        if revision and not schema.known(revision):
            raise BackupError(f"{path} is at revision {revision}, which this code does not know: it was "
                              "written by a newer version")
        return schema.describe(engine)
    finally:
        engine.dispose()


def backup(url: str, folder: str, label: str) -> str:
    """Copy the database to <folder>/trading-<label>.db (or .dump), check it, and return its path."""
    os.makedirs(folder, exist_ok=True)
    source = _sqlite_path(url)
    path = os.path.join(folder, f"trading-{label}.{'db' if source is not None else 'dump'}")
    partial = path + ".partial"
    if os.path.exists(partial):
        os.remove(partial)
    try:
        if source is not None:
            if not os.path.exists(source):
                raise BackupError(f"there is no database at {source}")
            _copy(source, partial)
        else:
            _run(["pg_dump", "--format=custom", "--no-owner", f"--file={partial}"], env=_pg_env(url))
        check(partial)
    except Exception:
        if os.path.exists(partial):
            os.remove(partial)
        raise
    os.replace(partial, path)
    return path


def daily(url: str, folder: str, session: str) -> str:
    """The backup after a session's trading (replacing an earlier one of the same session), then pruning."""
    path = backup(url, folder, session)
    prune(folder)
    return path


def before(action: str, url: str, folder: str, now: Optional[datetime] = None) -> str:
    """The backup taken before a migration or a restore."""
    return backup(url, folder, f"{(now or datetime.now()):%Y-%m-%dT%H%M%S}-before-{action}")


def prune(folder: str) -> List[str]:
    """Delete the backups the retention policy no longer keeps; return their names."""
    names = sorted(os.listdir(folder), reverse=True)  # ISO dates in the names: newest first
    daily_names = [n for n in names if DAILY.match(n)]
    keep = set(daily_names[:DAILY_KEPT])
    months = []
    for name in daily_names[DAILY_KEPT:]:
        month = DAILY.match(name).group(1)[:7]
        if month not in months and len(months) < MONTHLY_KEPT:
            months.append(month)
            keep.add(name)
    keep |= set([n for n in names if OTHER.match(n)][:OTHER_KEPT])
    removed = [n for n in names if (DAILY.match(n) or OTHER.match(n)) and n not in keep]
    for name in removed:
        os.remove(os.path.join(folder, name))
    return removed


def _portfolios(path: str) -> set:
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
            return {row[0] for row in db.execute("SELECT portfolio_id FROM portfolios")}
    except sqlite3.DatabaseError:  # missing, empty or damaged: it has none to lose
        return set()


def restore(url: str, path: str, folder: str, now: Optional[datetime] = None,
            accept_loss: bool = False) -> Optional[str]:
    """Replace the database with a backup, after checking it and backing up the current one.
    Returns the path of that backup of the current database (None if there was none).
    A SQLite backup that lacks portfolios the database has now is refused, unless accept_loss."""
    check(path)
    target = _sqlite_path(url)
    if (target is None) != path.endswith(".dump"):
        raise BackupError("a SQLite backup restores into SQLite, a PostgreSQL dump into PostgreSQL")
    lost = sorted(_portfolios(target) - _portfolios(path)) if target is not None and not accept_loss else []
    if lost:
        raise WouldLose(f"Nothing was restored. {path} does not have these portfolios, which would be lost: "
                        f"{', '.join(lost)}. It may be older than they are, or from another database. "
                        "To restore it anyway, add --accept-loss.")
    saved = before("restore", url, folder, now) if target is None or os.path.exists(target) else None
    if target is not None:
        os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
        _copy(path, target)  # page by page into the existing file, which keeps its permissions
    else:
        _run(["pg_restore", "--clean", "--if-exists", "--no-owner", "--single-transaction",
              f"--dbname={_pg_env(url)['PGDATABASE']}", path], env=_pg_env(url))
    return saved
