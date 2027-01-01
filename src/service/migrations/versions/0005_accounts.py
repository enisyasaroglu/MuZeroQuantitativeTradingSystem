"""Accounts and archiving: `users` and `sessions` for signing in, and the `archived`
column on `code_strategies`.

Revision ID: 0005
Revises: 0004
Created: 2026-12-14
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    # A database rebuilt from the current tables before Alembic (see 0001) already has the column.
    if "archived" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("code_strategies")}:
        with op.batch_alter_table("code_strategies") as batch:
            batch.add_column(sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        "users",
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=80), nullable=False),
        sa.Column("password_hash", sa.String(length=256), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("username"),
    )
    op.create_table(
        "sessions",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["username"], ["users.username"]),
        sa.PrimaryKeyConstraint("token_hash"),
    )


def downgrade():
    op.drop_table("sessions")
    op.drop_table("users")
    with op.batch_alter_table("code_strategies") as batch:
        batch.drop_column("archived")
