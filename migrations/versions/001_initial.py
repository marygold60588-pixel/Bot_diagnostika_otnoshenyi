"""initial schema

Revision ID: 001
Revises:
Create Date: 2026-08-15
"""

from alembic import op
import sqlalchemy as sa

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(length=255)),
        sa.Column("first_name", sa.String(length=255)),
        sa.Column("source", sa.String(length=64)),
        sa.Column("funnel_status", sa.String(length=32), server_default="lead"),
        sa.Column("scenario_type", sa.String(length=32)),
        sa.Column("consent_at", sa.DateTime(timezone=True)),
        sa.Column("free_completed_at", sa.DateTime(timezone=True)),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        sa.Column("alumni_at", sa.DateTime(timezone=True)),
        sa.Column("current_module", sa.Integer(), server_default="0"),
        sa.Column("state", sa.String(length=64), server_default="F00_welcome"),
        sa.Column("state_meta", sa.JSON(), server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("telegram_id"),
    )
    op.create_index("ix_users_telegram_id", "users", ["telegram_id"])

    op.create_table(
        "test_answers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("question_id", sa.String(length=8), nullable=False),
        sa.Column("value", sa.String(length=8)),
        sa.Column("text_value", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "question_id", name="uq_user_question"),
    )

    op.create_table(
        "user_gamification",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("opory_balance", sa.Integer(), server_default="0"),
        sa.Column("opory_spent", sa.Integer(), server_default="0"),
        sa.Column("map_fragments", sa.JSON(), server_default="{}"),
        sa.Column("practices_count", sa.Integer(), server_default="0"),
        sa.Column("discoveries_count", sa.Integer(), server_default="0"),
        sa.Column("return_days", sa.Integer(), server_default="0"),
        sa.Column("last_return_date", sa.Date()),
        sa.Column("quest_status", sa.Integer(), server_default="0"),
        sa.Column("quest_started_at", sa.DateTime(timezone=True)),
        sa.Column("discount_eligible", sa.Boolean(), server_default=sa.text("0")),
        sa.Column("discount_applied", sa.Boolean(), server_default=sa.text("0")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=8), server_default="RUB"),
        sa.Column("provider", sa.String(length=32), server_default="prodamus"),
        sa.Column("external_id", sa.String(length=128)),
        sa.Column("order_id", sa.String(length=64), nullable=False),
        sa.Column("discount_amount", sa.Integer(), server_default="0"),
        sa.Column("status", sa.String(length=32), server_default="pending"),
        sa.Column("metadata", sa.JSON(), server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("order_id"),
    )
    op.create_index("ix_payments_external_id", "payments", ["external_id"])
    op.create_index("ix_payments_order_id", "payments", ["order_id"])

    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("event_name", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_events_user_id", "events", ["user_id"])
    op.create_index("ix_events_event_name", "events", ["event_name"])


def downgrade() -> None:
    op.drop_table("events")
    op.drop_table("payments")
    op.drop_table("user_gamification")
    op.drop_table("test_answers")
    op.drop_table("users")
