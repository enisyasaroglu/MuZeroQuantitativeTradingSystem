"""Baseline: the schema as it was at version 9, the last version before Alembic.

On an empty database this creates every table. On a database from before
Alembic (a `schema_info` table, versions 2 to 9), it adds what that version
lacks, the way the old start-up check did (new tables, and prices.dividend
from version 7), then drops `schema_info`: Alembic's own table records the
revision from now on.

Revision ID: 0001
Revises:
Created: 2026-11-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names()) - {"alembic_version"}
    if existing:
        version = None
        if "schema_info" in existing:
            version = bind.execute(sa.text("SELECT MAX(version) FROM schema_info")).scalar()
        if version not in range(2, 10):
            raise RuntimeError(f"Unknown database (schema version {version}): only versions 2 to 9 can be "
                               "migrated. Back it up and start a new database (paper trading data only).")
        if "prices" in existing and "dividend" not in {c["name"] for c in inspector.get_columns("prices")}:
            op.add_column("prices", sa.Column("dividend", sa.Float(), nullable=True))

    def create(name, *columns):
        if name not in existing:
            op.create_table(name, *columns)

    def index(table, name, columns):
        if name not in {i["name"] for i in (inspector.get_indexes(table) if table in existing else [])}:
            op.create_index(name, table, columns)

    create("alerts",
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("sent_at", sa.String(length=32), nullable=False),
    sa.Column("level", sa.String(length=16), nullable=False),
    sa.Column("key", sa.String(length=128), nullable=True),
    sa.Column("subject", sa.String(length=200), nullable=False),
    sa.Column("message", sa.Text(), nullable=False),
    sa.Column("delivered", sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint("id")
    )
    index("alerts", "ix_alerts_key", ["key"])
    create("app_settings",
    sa.Column("key", sa.String(length=32), nullable=False),
    sa.Column("value", sa.Text(), nullable=False),
    sa.Column("updated_at", sa.String(length=32), nullable=False),
    sa.PrimaryKeyConstraint("key")
    )
    create("backtests",
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("created_at", sa.String(length=32), nullable=False),
    sa.Column("name", sa.String(length=128), nullable=False),
    sa.Column("config", sa.Text(), nullable=False),
    sa.Column("start", sa.String(length=10), nullable=False),
    sa.Column("end", sa.String(length=10), nullable=False),
    sa.Column("summary", sa.Text(), nullable=False),
    sa.Column("result", sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint("id")
    )
    create("bars",
    sa.Column("symbol", sa.String(length=16), nullable=False),
    sa.Column("date", sa.String(length=10), nullable=False),
    sa.Column("open", sa.Float(), nullable=False),
    sa.Column("high", sa.Float(), nullable=False),
    sa.Column("low", sa.Float(), nullable=False),
    sa.Column("volume", sa.Float(), nullable=False),
    sa.PrimaryKeyConstraint("symbol", "date")
    )
    create("code_strategies",
    sa.Column("name", sa.String(length=64), nullable=False),
    sa.Column("description", sa.Text(), nullable=False),
    sa.Column("created_at", sa.String(length=32), nullable=False),
    sa.Column("latest_version", sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint("name")
    )
    create("evaluations",
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("created_at", sa.String(length=32), nullable=False),
    sa.Column("name", sa.String(length=128), nullable=False),
    sa.Column("spec", sa.Text(), nullable=False),
    sa.Column("status", sa.String(length=16), nullable=False),
    sa.Column("progress", sa.Float(), nullable=False),
    sa.Column("message", sa.Text(), nullable=False),
    sa.Column("report", sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint("id")
    )
    create("portfolios",
    sa.Column("portfolio_id", sa.String(length=64), nullable=False),
    sa.Column("strategy", sa.String(length=64), nullable=False),
    sa.Column("initial_cash", sa.Float(), nullable=False),
    sa.Column("config", sa.Text(), nullable=False),
    sa.Column("active", sa.Boolean(), nullable=False),
    sa.Column("created_at", sa.String(length=32), nullable=False),
    sa.Column("kill_switch", sa.Boolean(), nullable=False),
    sa.Column("kill_reason", sa.Text(), nullable=True),
    sa.Column("kill_updated_at", sa.String(length=32), nullable=True),
    sa.PrimaryKeyConstraint("portfolio_id")
    )
    create("prices",
    sa.Column("symbol", sa.String(length=16), nullable=False),
    sa.Column("date", sa.String(length=10), nullable=False),
    sa.Column("adj_close", sa.Float(), nullable=False),
    sa.Column("close", sa.Float(), nullable=False),
    sa.Column("dividend", sa.Float(), nullable=True),
    sa.PrimaryKeyConstraint("symbol", "date")
    )
    create("run_log",
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("portfolio_id", sa.String(length=64), nullable=False),
    sa.Column("date", sa.String(length=10), nullable=True),
    sa.Column("status", sa.String(length=16), nullable=False),
    sa.Column("message", sa.Text(), nullable=False),
    sa.Column("logged_at", sa.String(length=32), nullable=False),
    sa.PrimaryKeyConstraint("id")
    )
    create("strategy_presets",
    sa.Column("name", sa.String(length=64), nullable=False),
    sa.Column("strategy", sa.String(length=64), nullable=False),
    sa.Column("params", sa.Text(), nullable=False),
    sa.Column("description", sa.Text(), nullable=False),
    sa.Column("updated_at", sa.String(length=32), nullable=False),
    sa.PrimaryKeyConstraint("name")
    )
    create("equity",
    sa.Column("portfolio_id", sa.String(length=64), nullable=False),
    sa.Column("date", sa.String(length=10), nullable=False),
    sa.Column("cash", sa.Float(), nullable=False),
    sa.Column("equity", sa.Float(), nullable=False),
    sa.Column("peak_equity", sa.Float(), nullable=False),
    sa.Column("drawdown", sa.Float(), nullable=False),
    sa.Column("source", sa.String(length=16), nullable=False),
    sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.portfolio_id"], ),
    sa.PrimaryKeyConstraint("portfolio_id", "date")
    )
    create("income",
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("portfolio_id", sa.String(length=64), nullable=False),
    sa.Column("date", sa.String(length=10), nullable=False),
    sa.Column("kind", sa.String(length=16), nullable=False),
    sa.Column("symbol", sa.String(length=16), nullable=True),
    sa.Column("amount", sa.Float(), nullable=False),
    sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.portfolio_id"], ),
    sa.PrimaryKeyConstraint("id")
    )
    index("income", "ix_income_portfolio_id", ["portfolio_id"])
    create("orders",
    sa.Column("order_id", sa.String(length=128), nullable=False),
    sa.Column("portfolio_id", sa.String(length=64), nullable=False),
    sa.Column("date", sa.String(length=10), nullable=False),
    sa.Column("symbol", sa.String(length=16), nullable=False),
    sa.Column("side", sa.String(length=4), nullable=False),
    sa.Column("quantity", sa.Float(), nullable=False),
    sa.Column("order_type", sa.String(length=8), nullable=False),
    sa.Column("status", sa.String(length=16), nullable=False),
    sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.portfolio_id"], ),
    sa.PrimaryKeyConstraint("order_id")
    )
    create("portfolio_changes",
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("portfolio_id", sa.String(length=64), nullable=False),
    sa.Column("changed_at", sa.String(length=32), nullable=False),
    sa.Column("field", sa.String(length=64), nullable=False),
    sa.Column("old_value", sa.Text(), nullable=True),
    sa.Column("new_value", sa.Text(), nullable=True),
    sa.Column("reason", sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.portfolio_id"], ),
    sa.PrimaryKeyConstraint("id")
    )
    create("positions",
    sa.Column("portfolio_id", sa.String(length=64), nullable=False),
    sa.Column("date", sa.String(length=10), nullable=False),
    sa.Column("symbol", sa.String(length=16), nullable=False),
    sa.Column("quantity", sa.Float(), nullable=False),
    sa.Column("price", sa.Float(), nullable=False),
    sa.Column("value", sa.Float(), nullable=False),
    sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.portfolio_id"], ),
    sa.PrimaryKeyConstraint("portfolio_id", "date", "symbol")
    )
    create("risk_events",
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("portfolio_id", sa.String(length=64), nullable=False),
    sa.Column("date", sa.String(length=10), nullable=False),
    sa.Column("rule", sa.String(length=32), nullable=False),
    sa.Column("symbol", sa.String(length=16), nullable=True),
    sa.Column("detail", sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.portfolio_id"], ),
    sa.PrimaryKeyConstraint("id")
    )
    create("strategy_versions",
    sa.Column("name", sa.String(length=64), nullable=False),
    sa.Column("version", sa.Integer(), nullable=False),
    sa.Column("code", sa.Text(), nullable=False),
    sa.Column("lookback", sa.Integer(), nullable=False),
    sa.Column("saved_at", sa.String(length=32), nullable=False),
    sa.Column("note", sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(["name"], ["code_strategies.name"], ),
    sa.PrimaryKeyConstraint("name", "version")
    )
    create("targets",
    sa.Column("portfolio_id", sa.String(length=64), nullable=False),
    sa.Column("date", sa.String(length=10), nullable=False),
    sa.Column("symbol", sa.String(length=16), nullable=False),
    sa.Column("strategy_weight", sa.Float(), nullable=False),
    sa.Column("approved_weight", sa.Float(), nullable=True),
    sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.portfolio_id"], ),
    sa.PrimaryKeyConstraint("portfolio_id", "date", "symbol")
    )
    create("fills",
    sa.Column("order_id", sa.String(length=128), nullable=False),
    sa.Column("date", sa.String(length=10), nullable=False),
    sa.Column("symbol", sa.String(length=16), nullable=False),
    sa.Column("quantity", sa.Float(), nullable=False),
    sa.Column("price", sa.Float(), nullable=False),
    sa.Column("commission", sa.Float(), nullable=False),
    sa.Column("slippage_cost", sa.Float(), nullable=False),
    sa.ForeignKeyConstraint(["order_id"], ["orders.order_id"], ),
    sa.PrimaryKeyConstraint("order_id")
    )
    if "schema_info" in existing:
        op.drop_table("schema_info")


def downgrade():
    raise NotImplementedError("The baseline cannot be undone: restore a backup instead "
                              "(python -m src.service restore).")
