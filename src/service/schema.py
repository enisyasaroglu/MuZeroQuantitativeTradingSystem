"""
Which schema revision a database is at, and bringing it up to date.

The schema is managed by Alembic; the migrations are in
src/service/migrations/versions. A new, empty database is created at the
latest revision by Store. An existing database is changed only by
`python -m src.service migrate`, which backs it up first: the server and
the scheduler refuse to start on a database that is behind, instead of
changing it themselves.

Databases from before Alembic have a `schema_info` table (versions 2 to 9);
the first migration brings them to the baseline.

To change the schema: edit the tables in store.py, then write a migration
(`alembic revision --autogenerate -m "what changed"` drafts one; read it
before using it), and run tests/test_migrations.py.
"""

import os
from functools import lru_cache
from typing import Optional

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "migrations")


def config(connection=None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", FOLDER)
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


@lru_cache(maxsize=1)
def scripts() -> ScriptDirectory:
    return ScriptDirectory.from_config(config())


def head() -> str:
    return scripts().get_current_head()


def known(revision: str) -> bool:
    try:
        return scripts().get_revision(revision) is not None
    except Exception:  # alembic raises for an unknown revision
        return False


def current(engine) -> Optional[str]:
    with engine.connect() as conn:
        return MigrationContext.configure(conn).get_current_revision()


def describe(engine) -> str:
    """'revision X', 'schema version N (before Alembic)' or 'an empty database'."""
    revision = current(engine)
    if revision:
        return f"revision {revision}"
    tables = sa.inspect(engine).get_table_names()
    if not tables:
        return "an empty database"
    if "schema_info" in tables:
        with engine.connect() as conn:
            version = conn.execute(sa.text("SELECT MAX(version) FROM schema_info")).scalar()
        return f"schema version {version} (before Alembic)"
    return "an unknown schema"


def stamp_head(connection) -> None:
    """Record a database just created from store.metadata as being at the latest revision."""
    MigrationContext.configure(connection).stamp(scripts(), "head")


def upgrade(url: str, revision: str = "head") -> None:
    """Run the migrations in one transaction: a failure leaves the database as it was."""
    engine = sa.create_engine(url)
    if engine.dialect.name == "sqlite":
        # Python's sqlite3 commits schema changes as it goes; this makes it wrap them in a real
        # transaction, as PostgreSQL does (SQLAlchemy's documented recipe).
        sa.event.listen(engine, "connect", lambda dbapi, record: setattr(dbapi, "isolation_level", None))
        sa.event.listen(engine, "begin", lambda conn: conn.exec_driver_sql("BEGIN"))
    try:
        with engine.begin() as conn:
            command.upgrade(config(conn), revision)
    finally:
        engine.dispose()
