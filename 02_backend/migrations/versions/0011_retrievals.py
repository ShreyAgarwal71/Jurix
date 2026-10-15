"""Store retrieval snapshots (US-04-D, T-24)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "retrievals"
down_revision = "answers_support_check"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "retrievals",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("query_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("facts_revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("jurisdiction", sa.String(length=16), nullable=False),
        sa.Column("issue_category", sa.String(length=32), nullable=False),
        sa.Column("search_text", sa.String(), nullable=False),
        sa.Column("hits", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["query_id"], ["app.research_queries.id"]),
        sa.PrimaryKeyConstraint("id"),
        schema="app",
    )
    op.create_index("ix_app_retrievals_query_id", "retrievals", ["query_id"], schema="app")
    op.create_index("ix_app_retrievals_user_id", "retrievals", ["user_id"], schema="app")


def downgrade() -> None:
    op.drop_index("ix_app_retrievals_user_id", table_name="retrievals", schema="app")
    op.drop_index("ix_app_retrievals_query_id", table_name="retrievals", schema="app")
    op.drop_table("retrievals", schema="app")
