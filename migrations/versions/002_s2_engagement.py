"""S2 engagement: daily_log and opory_transactions.

Revision ID: 002
Revises: 001
Create Date: 2026-08-15
"""

from alembic import op
import sqlalchemy as sa

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "daily_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("log_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=32), server_default="observation"),
        sa.Column("text", sa.Text()),
        sa.Column("skipped", sa.Boolean(), server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "log_date", "kind", name="uq_daily_user_date_kind"),
    )
    op.create_index("ix_daily_log_user_id", "daily_log", ["user_id"])

    op.create_table(
        "opory_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=64), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_opory_transactions_user_id", "opory_transactions", ["user_id"])
    op.create_index("ix_opory_transactions_reason", "opory_transactions", ["reason"])


def downgrade() -> None:
    op.drop_table("opory_transactions")
    op.drop_table("daily_log")
