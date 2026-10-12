"""Store generated answers (US-05-D)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "answers"
down_revision = "confirmed_intake_facts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "answers",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("query_id", sa.String(length=64), nullable=False),
        sa.Column("retrieval_id", sa.String(length=64), nullable=False),
        sa.Column("facts_revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("sentences", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("word_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "retrieval_id", "facts_revision", name="one_answer_per_retrieval_revision"
        ),
        schema="app",
    )


def downgrade() -> None:
    op.drop_table("answers", schema="app")
