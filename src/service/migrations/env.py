"""Alembic environment for the trading service's database (tables in src/service/store.py).

schema.upgrade passes an open connection; the alembic command line uses
TRADING_DATABASE_URL (or the SQLite default in config.Settings).
"""

import sqlalchemy as sa
from alembic import context

from src.service.config import Settings
from src.service.store import metadata


def run(connection):
    # Batch mode lets later migrations alter columns on SQLite, which has little ALTER TABLE.
    context.configure(connection=connection, target_metadata=metadata, render_as_batch=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is not None:
    run(connection)
else:
    engine = sa.create_engine(Settings.from_env().database_url)
    with engine.connect() as conn:
        run(conn)
        conn.commit()
